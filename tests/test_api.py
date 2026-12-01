"""REST API tests against the real FastAPI app (lifespan-managed context),
indexed over the same synthetic fixtures as test_service.py/test_mcp_server.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from know.api.main import create_app
from know.core.config import Config
from know.context import build_context
from know.index.sync import sync_index


@pytest.fixture(scope="module")
def client(fixtures_dir: Path, tmp_path_factory: pytest.TempPathFactory):
    index_dir = tmp_path_factory.mktemp("api_index")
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
    # Pre-populate the index once via a throwaway context, same as test_service.py —
    # the app's own lifespan then loads this already-built index from disk.
    warm_ctx = build_context(config)
    sync_index(config, warm_ctx.metadata, warm_ctx.vector_store, warm_ctx.embedder)
    warm_ctx.close()

    app = create_app(config)
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_search_default_response_omits_diagnostic_fields(client):
    """Regression: the default /search response used to include chunk_id/
    dense_score/lexical_score — fields a caller doesn't need to answer a
    question. Measured on a real agent (see README's "Real-agent case
    study") that the extra fields cost real reasoning time to parse; trimmed
    by default now, matching what the MCP tools already returned.
    """
    resp = client.post("/search", json={"query": "catálogo de widgets", "top_k": 3})
    assert resp.status_code == 200
    results = resp.json()["results"]
    assert results
    for r in results:
        assert set(r.keys()) == {"text", "source_path", "doc_type", "section_title", "repo", "dominio", "score"}
        assert "chunk_id" not in r
        assert "dense_score" not in r
        assert "lexical_score" not in r


def test_search_verbose_includes_diagnostic_fields(client):
    resp = client.post("/search", json={"query": "catálogo de widgets", "top_k": 3, "verbose": True})
    assert resp.status_code == 200
    results = resp.json()["results"]
    assert results
    for r in results:
        assert "chunk_id" in r
        assert "dense_score" in r
        assert "lexical_score" in r


def test_search_respects_filters(client):
    resp = client.post("/search", json={"query": "widget", "top_k": 10, "dominio": "does-not-exist"})
    assert resp.status_code == 200
    assert resp.json()["results"] == []


def test_stats(client):
    resp = client.get("/stats")
    assert resp.status_code == 200
    body = resp.json()
    assert body["chunks"] > 0
    assert body["files"] > 0
    assert set(body["by_doc_type"].keys()) >= {"architecture", "evento", "flujo"}


def test_graph_evento(client):
    resp = client.get("/graph/evento/widget-created")
    assert resp.status_code == 200
    body = resp.json()
    assert body["publishers"] == ["widget-catalog-ms"]


def test_graph_evento_not_found(client):
    resp = client.get("/graph/evento/does-not-exist-xyz")
    assert resp.status_code == 404


def test_graph_impacto(client):
    resp = client.get("/graph/impacto/widget-catalog-ms")
    assert resp.status_code == 200
    assert resp.json()["repo"] == "widget-catalog-ms"


def test_graph_impacto_not_found(client):
    resp = client.get("/graph/impacto/does-not-exist-xyz")
    assert resp.status_code == 404


def test_reindex_is_idempotent_when_nothing_changed(client):
    resp = client.post("/reindex")
    assert resp.status_code == 200
    body = resp.json()
    assert body["files_added"] == 0
    assert body["files_updated"] == 0
    assert body["chunks_indexed"] == 0
