from pathlib import Path

from know.core.models import Chunk
from know.index.metadata_store import ColumnWeights, MetadataStore, build_fts_match_query


def _chunk(id_: int, text: str, **kwargs) -> Chunk:
    return Chunk(
        id=id_,
        text=text,
        source_path=kwargs.get("source_path", "ARCHITECTURE.md"),
        doc_type=kwargs.get("doc_type", "architecture"),
        section_title=kwargs.get("section_title"),
        repo=kwargs.get("repo"),
        dominio=kwargs.get("dominio"),
        content_hash="deadbeef",
        metadata=kwargs.get("metadata", {}),
    )


def test_upsert_and_get_chunks_by_ids_roundtrip(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    # id above 2**63 exercises the SQLite signed-int wraparound
    big_id = 2**64 - 42
    c = _chunk(big_id, "El servicio X hace cosas.", repo="widget-catalog-ms", dominio="catalogo")
    store.upsert_chunks([c])

    fetched = store.get_chunks_by_ids([big_id])
    assert len(fetched) == 1
    assert fetched[0].id == big_id
    assert fetched[0].text == c.text
    assert fetched[0].repo == "widget-catalog-ms"


def test_delete_chunks_removes_from_fts_too(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    c = _chunk(1, "texto único mencionando widgetazo")
    store.upsert_chunks([c])
    assert store.lexical_search(["widgetazo"], 10)

    store.delete_chunks([1])
    assert store.get_chunks_by_ids([1]) == []
    assert store.lexical_search(["widgetazo"], 10) == []


def test_lexical_search_ranks_and_respects_filters(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    store.upsert_chunks(
        [
            _chunk(1, "widget-created es el evento de pago aprobado", dominio="pago"),
            _chunk(2, "otro texto sin relación alguna", dominio="marketing"),
        ]
    )

    hits = store.lexical_search(["widget-created"], 10)
    assert hits and hits[0][0] == 1

    filtered = store.lexical_search(["widget-created"], 10, dominio="marketing")
    assert filtered == []


def test_chunk_ids_matching_filters(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    store.upsert_chunks(
        [
            _chunk(1, "a", dominio="ventas", doc_type="architecture"),
            _chunk(2, "b", dominio="pago", doc_type="architecture"),
            _chunk(3, "c", dominio="ventas", doc_type="evento"),
        ]
    )
    assert set(store.chunk_ids_matching(dominio="ventas")) == {1, 3}
    assert set(store.chunk_ids_matching(dominio="ventas", doc_type="evento")) == {3}
    assert set(store.chunk_ids_matching()) == {1, 2, 3}


def test_build_fts_match_query_quotes_terms_and_ors_them():
    query = build_fts_match_query(["consume", "widget-created"])
    assert query == '"consume" OR "widget-created"'


def test_build_fts_match_query_empty_terms_returns_none():
    assert build_fts_match_query([]) is None


def test_title_boost_alone_is_not_enough_when_a_common_term_is_also_in_noise_titles(tmp_path: Path):
    # Documents this explicitly so nobody "fixes" title-weighting later by
    # cranking it up: real `ARCHITECTURE.md` sections are titled things like
    # "RabbitMQ (Consume)", so "consume" gets the *same* title boost in the
    # 15 noise chunks as "widget-created" gets in the one real target —
    # weighting a column higher doesn't discriminate between two terms that
    # both live in that column. The one thing that reliably works, tested
    # next, is querying with *only* the specific term.
    store = MetadataStore(tmp_path / "meta.db")
    noise = [
        _chunk(
            i,
            f"RabbitMQ (Consume): widget-created, otro-evento-{i}",
            section_title="RabbitMQ (Consume)",
        )
        for i in range(1, 16)
    ]
    target = _chunk(
        100,
        "widget-created: detalle del exchange y sus consumidores",
        section_title="widget-created",
    )
    store.upsert_chunks([*noise, target])

    hits = store.lexical_search(["consume", "widget-created"], 5)
    assert hits[0][0] != 100  # confirms the mixed-term query alone can't be trusted


def test_specific_term_alone_reliably_surfaces_the_chunk_about_it(tmp_path: Path):
    # This is the channel that actually fixes the regression (combined with
    # SearchService.search's RRF fusion, see test_service.py): querying with
    # *only* the rare, discriminative term — no common word riding along to
    # dilute it — the target wins outright, even against 15 chunks that also
    # contain that term in a table.
    store = MetadataStore(tmp_path / "meta.db")
    noise = [
        _chunk(
            i,
            f"RabbitMQ (Consume): widget-created, otro-evento-{i}",
            section_title="RabbitMQ (Consume)",
        )
        for i in range(1, 16)
    ]
    target = _chunk(
        100,
        "widget-created: detalle del exchange y sus consumidores",
        section_title="widget-created",
    )
    store.upsert_chunks([*noise, target])

    hits = store.lexical_search(["widget-created"], 5)
    assert hits[0][0] == 100
    assert hits[0][1] > hits[1][1] * 1.5  # not a coin flip


def test_lexical_search_without_column_weights_is_a_flat_bag_of_words(tmp_path: Path):
    # Confirms the boost above actually comes from ColumnWeights, not some
    # other effect — with weights flattened to 1.0 the longer body-text match
    # (more term occurrences) can win instead.
    store = MetadataStore(tmp_path / "meta.db")
    store.upsert_chunks(
        [
            _chunk(
                1,
                "widget-created widget-created widget-created consume consume",
                section_title="RabbitMQ (Consume)",
            ),
            _chunk(2, "widget-created", section_title="widget-created"),
        ]
    )
    flat = ColumnWeights(text=1.0, source_path=1.0, repo=1.0, section_title=1.0)
    hits = store.lexical_search(["consume", "widget-created"], 5, column_weights=flat)
    assert hits[0][0] == 1


def test_document_frequency(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    store.upsert_chunks(
        [
            _chunk(1, "consume el evento X"),
            _chunk(2, "consume el evento Y"),
            _chunk(3, "widget-created es raro"),
        ]
    )
    assert store.document_frequency("consume") == 2
    assert store.document_frequency("widget-created") == 1
    assert store.document_frequency("no-existe-esto") == 0
    assert store.chunk_count() == 3


def test_document_frequency_cache_invalidated_on_write(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    store.upsert_chunks([_chunk(1, "consume algo")])
    assert store.document_frequency("consume") == 1
    assert store.chunk_count() == 1

    store.upsert_chunks([_chunk(2, "consume algo más")])
    assert store.document_frequency("consume") == 2
    assert store.chunk_count() == 2


def test_manifest_roundtrip(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    assert store.get_manifest_entry("foo.md") is None

    store.upsert_manifest_entry("foo.md", "hash1", [1, 2, 3])
    entry = store.get_manifest_entry("foo.md")
    assert entry is not None
    assert entry.content_hash == "hash1"
    assert entry.chunk_ids == [1, 2, 3]
    assert "foo.md" in store.all_manifest_paths()

    store.delete_manifest_entry("foo.md")
    assert store.get_manifest_entry("foo.md") is None


def test_upsert_chunks_replaces_existing_row(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta.db")
    store.upsert_chunks([_chunk(1, "texto original")])
    store.upsert_chunks([_chunk(1, "texto actualizado")])

    fetched = store.get_chunks_by_ids([1])
    assert len(fetched) == 1
    assert fetched[0].text == "texto actualizado"
