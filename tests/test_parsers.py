from know.ingestion.scanner import infer_dominio, scan
from pathlib import Path


def test_scan_classifies_every_fixture_with_a_parser(fixtures_dir):
    scanned = list(scan(fixtures_dir, exclude_files=set()))
    by_path = {str(s.relative_path): s for s in scanned}

    assert by_path["ARCHITECTURE.md"].parser.doc_type == "architecture"
    assert by_path["EVENTOS.md"].parser.doc_type == "evento"
    assert by_path["flujos/flujo-compra-widget.md"].parser.doc_type == "flujo"
    assert by_path["README-example.md"].parser.doc_type == "generic"


def test_scan_respects_exclude_files(fixtures_dir):
    scanned = list(scan(fixtures_dir, exclude_files={"README-example.md"}))
    paths = {str(s.relative_path) for s in scanned}
    assert "README-example.md" not in paths
    assert "ARCHITECTURE.md" in paths


def test_architecture_parser_extracts_repo_and_skips_boilerplate(fixtures_dir):
    scanned = next(
        s for s in scan(fixtures_dir, exclude_files=set()) if str(s.relative_path) == "ARCHITECTURE.md"
    )
    text = scanned.absolute_path.read_text(encoding="utf-8")
    chunks = scanned.parser.parse(
        text, relative_path=scanned.relative_path, dominio=scanned.dominio, max_tokens=400
    )

    assert all(c.repo == "widget-catalog-ms" for c in chunks)
    section_titles = {c.section_title for c in chunks}
    assert "Trazabilidad del documento" not in section_titles
    assert "Stack" in section_titles
    assert "HTTP API" in section_titles

    description_chunk = next(c for c in chunks if c.section_title is None)
    assert "catálogo de widgets" in description_chunk.text


def test_eventos_parser_splits_one_chunk_per_event(fixtures_dir):
    scanned = next(
        s for s in scan(fixtures_dir, exclude_files=set()) if str(s.relative_path) == "EVENTOS.md"
    )
    text = scanned.absolute_path.read_text(encoding="utf-8")
    chunks = scanned.parser.parse(
        text, relative_path=scanned.relative_path, dominio=scanned.dominio, max_tokens=400
    )

    events = [c for c in chunks if c.metadata.get("is_event")]
    assert {c.metadata["exchange"] for c in events} == {"widget-created", "widget-deleted"}

    created = next(c for c in events if c.metadata["exchange"] == "widget-created")
    assert "widget-inventory-ms" in created.text
    assert "widget-search-indexer" in created.text

    # the summary table section is kept too, but tagged as not an event entry
    non_events = [c for c in chunks if not c.metadata.get("is_event", False)]
    assert any("Top eventos" in (c.section_title or "") for c in non_events)


def test_flujo_parser_splits_by_h2_and_tags_flow_name(fixtures_dir):
    scanned = next(
        s
        for s in scan(fixtures_dir, exclude_files=set())
        if str(s.relative_path) == "flujos/flujo-compra-widget.md"
    )
    text = scanned.absolute_path.read_text(encoding="utf-8")
    chunks = scanned.parser.parse(
        text, relative_path=scanned.relative_path, dominio=scanned.dominio, max_tokens=400
    )

    section_titles = {c.section_title for c in chunks}
    # None = the preamble blockquote before the first H2, kept as its own chunk
    # (same rationale as ARCHITECTURE.md's description paragraph).
    assert section_titles == {None, "Repos que participan", "Puntos clave"}
    assert all(c.metadata.get("flow_name") == "Flujo: Compra de Widget (fixture)" for c in chunks)


def test_generic_parser_splits_h2_and_keeps_preamble(fixtures_dir):
    scanned = next(
        s for s in scan(fixtures_dir, exclude_files=set()) if str(s.relative_path) == "README-example.md"
    )
    text = scanned.absolute_path.read_text(encoding="utf-8")
    chunks = scanned.parser.parse(
        text, relative_path=scanned.relative_path, dominio=scanned.dominio, max_tokens=400
    )
    section_titles = [c.section_title for c in chunks]
    # unlike ARCHITECTURE.md/flujo parsers, the generic fallback labels an
    # untitled preamble with the doc's H1 (no known convention to lean on)
    assert "Some Generic Doc" in section_titles
    assert "Notes" in section_titles


def test_infer_dominio_from_microservicio_convention():
    assert infer_dominio(Path("integraciones/microservicio/ventas/widget-catalog-ms/ARCHITECTURE.md")) == "ventas"
    assert infer_dominio(Path("flujos/flujo-compra.md")) == "flujos"
    assert infer_dominio(Path("ARCHITECTURE.md")) is None
