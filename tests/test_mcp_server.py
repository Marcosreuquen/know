"""Tests the MCP tool functions directly (not over the stdio transport —
that's covered manually, see the smoke script referenced in docs/local-development.md)
against the same indexed fixtures as test_service.py, since these tools are
thin wrappers over SearchService/GraphLookup and should behave identically.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import know.mcp_server as mcp_server
from know.context import build_context
from know.core.config import Config
from know.index.sync import sync_index


@pytest.fixture(scope="module")
def mcp_context(fixtures_dir: Path, tmp_path_factory: pytest.TempPathFactory):
    index_dir = tmp_path_factory.mktemp("mcp_index")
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
    sync_index(config, ctx.metadata, ctx.vector_store, ctx.embedder)

    previous = mcp_server._ctx
    mcp_server._ctx = ctx
    yield ctx
    mcp_server._ctx = previous
    ctx.close()


def test_search_returns_plain_dicts(mcp_context):
    results = mcp_server.search("catálogo de widgets", top_k=3)
    assert isinstance(results, list)
    assert results
    assert set(results[0].keys()) == {
        "text", "source_path", "doc_type", "section_title", "repo", "dominio", "score",
    }
    assert any(r["repo"] == "widget-catalog-ms" for r in results)


def test_find_architecture_returns_all_sections_for_the_repo(mcp_context):
    results = mcp_server.find_architecture("widget-catalog-ms")
    assert results
    assert all(r["repo"] == "widget-catalog-ms" for r in results)
    section_titles = {r["section_title"] for r in results}
    assert "Stack" in section_titles
    assert "HTTP API" in section_titles


def test_find_architecture_unknown_repo_returns_empty(mcp_context):
    assert mcp_server.find_architecture("does-not-exist") == []


def test_find_related_services_happy_path(mcp_context):
    result = mcp_server.find_related_services("widget-catalog-ms")
    assert "error" not in result
    assert result["repo"] == "widget-catalog-ms"
    published = {e["exchange"] for e in result["publishes_events_consumed_by"]}
    assert "widget-created" in published


def test_find_related_services_unknown_repo_returns_error(mcp_context):
    result = mcp_server.find_related_services("does-not-exist-xyz")
    assert "error" in result


def test_find_event_consumers_happy_path(mcp_context):
    result = mcp_server.find_event_consumers("widget-created")
    assert "error" not in result
    assert result["publishers"] == ["widget-catalog-ms"]
    assert set(result["consumers"]) == {"widget-inventory-ms", "widget-search-indexer"}


def test_find_event_consumers_unknown_exchange_returns_error(mcp_context):
    result = mcp_server.find_event_consumers("does-not-exist-xyz")
    assert "error" in result


def test_tools_raise_clear_error_when_context_not_initialized():
    previous = mcp_server._ctx
    mcp_server._ctx = None
    try:
        with pytest.raises(RuntimeError, match="not initialized"):
            mcp_server.search("anything")
    finally:
        mcp_server._ctx = previous
