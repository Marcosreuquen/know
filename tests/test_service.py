"""End-to-end integration test: real embedding model + turbovec + SQLite,
indexing the synthetic fixtures and searching them. Downloads
`paraphrase-multilingual-MiniLM-L12-v2` on first run (network required),
same model used in the turbovec smoke test.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from know.context import build_context
from know.core.config import Config
from know.index.sync import sync_index


@pytest.fixture(scope="module")
def indexed_context(fixtures_dir: Path, tmp_path_factory: pytest.TempPathFactory):
    index_dir = tmp_path_factory.mktemp("index")
    config = Config(
        knowledge_root=fixtures_dir,
        index_dir=index_dir,
        exclude_files=["INDICE.md"],
        chunk_max_tokens=400,
        embedding_engine="sentence_transformer",
        embedding_model="paraphrase-multilingual-MiniLM-L12-v2",
        vector_engine="turbovec",
        bit_width=4,
        graph_file="grafo.json",
    )
    ctx = build_context(config)
    result = sync_index(config, ctx.metadata, ctx.vector_store, ctx.embedder)
    yield ctx, result
    ctx.close()


def test_sync_indexes_all_fixture_files(indexed_context):
    _ctx, result = indexed_context
    assert result.files_added == 4  # ARCHITECTURE.md, EVENTOS.md, flujo, generic
    assert result.chunks_indexed > 0


def test_search_finds_relevant_chunk_for_architecture_question(indexed_context):
    ctx, _ = indexed_context
    results = ctx.search_service.search("qué hace el microservicio de catálogo de widgets", top_k=5)
    assert results
    assert any(r.repo == "widget-catalog-ms" for r in results)


def test_search_finds_event_consumers(indexed_context):
    ctx, _ = indexed_context
    results = ctx.search_service.search("quién consume el evento widget-created", top_k=5)
    assert results
    assert any("widget-inventory-ms" in r.text or "widget-created" in (r.section_title or "") for r in results)


def test_search_respects_dominio_filter(indexed_context):
    ctx, _ = indexed_context
    # `infer_dominio` (scanner.py) tags files under a top-level dir with that
    # dir's name — only `flujos/flujo-compra-widget.md` gets one in this
    # fixture layout (the others sit directly under knowledge_root).
    results = ctx.search_service.search("widget", top_k=10, dominio="flujos")
    assert results
    assert all(r.dominio == "flujos" for r in results)


def test_search_empty_when_filter_matches_nothing(indexed_context):
    ctx, _ = indexed_context
    results = ctx.search_service.search("widget", top_k=10, dominio="does-not-exist")
    assert results == []


def test_reindex_is_idempotent_when_nothing_changed(indexed_context):
    ctx, _first_result = indexed_context
    second = sync_index(ctx.config, ctx.metadata, ctx.vector_store, ctx.embedder)
    assert second.files_added == 0
    assert second.files_updated == 0
    assert second.files_unchanged == 4
    assert second.chunks_indexed == 0
