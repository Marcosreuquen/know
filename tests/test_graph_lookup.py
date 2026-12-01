from know.graph.graph_lookup import GraphLookup


def _load(fixtures_dir):
    return GraphLookup.from_file(fixtures_dir / "grafo.json")


def test_find_repo_exact_and_fuzzy(fixtures_dir):
    g = _load(fixtures_dir)
    assert g.find_repo("widget-catalog-ms") == "widget-catalog-ms"
    assert g.find_repo("catalog") == "widget-catalog-ms"
    assert g.find_repo("widget") is None  # ambiguous: 2+ matches


def test_impacto_reports_http_callers_and_event_consumers(fixtures_dir):
    g = _load(fixtures_dir)
    result = g.impacto("widget-catalog-ms")
    assert result is not None
    assert result["dominio"] == "catalogo"
    assert result["http_callers"] == []  # nothing calls it in the fixture
    published = {e["exchange"]: e for e in result["published_events"]}
    assert set(published["widget-created"]["consumers"]) == {
        "widget-inventory-ms",
        "widget-search-indexer",
    }


def test_deps_reports_outbound_calls_and_consumed_events(fixtures_dir):
    g = _load(fixtures_dir)
    result = g.deps("widget-inventory-ms")
    assert result is not None
    assert result["http_calls"] == []
    consumed = {e["exchange"] for e in result["consumed_events"]}
    assert consumed == {"widget-created"}


def test_evento_lookup(fixtures_dir):
    g = _load(fixtures_dir)
    result = g.evento("widget-created")
    assert result is not None
    assert result["publishers"] == ["widget-catalog-ms"]
    assert set(result["consumers"]) == {"widget-inventory-ms", "widget-search-indexer"}
    assert result["flujo"] == "compra-widget"


def test_evento_not_found(fixtures_dir):
    g = _load(fixtures_dir)
    assert g.evento("does-not-exist") is None


def test_search_repos(fixtures_dir):
    g = _load(fixtures_dir)
    assert g.search_repos("widget") == [
        "widget-catalog-ms",
        "widget-inventory-ms",
        "widget-search-indexer",
    ]
