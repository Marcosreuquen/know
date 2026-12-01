"""MCP adapter exposing retrieval and optional graph lookups over stdio."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from know.context import AppContext, build_context
from know.core.config import load_config
from know.core.models import SearchResult

mcp = FastMCP(
    "know",
    instructions=(
        "Local-first retrieval over a configured Markdown corpus "
        "(service architecture docs, the RabbitMQ event catalog, and "
        "end-to-end business-flow docs). Prefer this over reading raw files "
        "when you need to find *which* doc is relevant before reading it.\n\n"
        "Tool choice matters here: `search` is approximate (semantic + "
        "keyword ranking) — use it for open questions where you don't already "
        "know an exact name. `find_architecture`, `find_related_services` and "
        "`find_event_consumers` are exact lookups over structured data — "
        "prefer them whenever the question names a specific repo or event, "
        "since search can rank the right answer below several plausible ones."
    ),
)

_ctx: AppContext | None = None


def _context() -> AppContext:
    if _ctx is None:
        raise RuntimeError(
            "know MCP server not initialized. Run via `main()` / the "
            "`know-mcp` entry point, not by importing this module directly."
        )
    return _ctx


def _result_to_dict(r: SearchResult) -> dict[str, Any]:
    return {
        "text": r.text,
        "source_path": r.source_path,
        "doc_type": r.doc_type,
        "section_title": r.section_title,
        "repo": r.repo,
        "dominio": r.dominio,
        "score": r.score,
    }


@mcp.tool()
def search(
    query: str,
    top_k: int = 10,
    dominio: str | None = None,
    doc_type: str | None = None,
    repo: str | None = None,
) -> list[dict[str, Any]]:
    """Hybrid semantic + keyword search over the indexed documentation corpus.

    Use this for open, conceptual questions ("how does X work", "which
    service owns Y") or whenever you don't already know an exact repo or
    exchange name. Returns ranked chunks with their source file, section and
    score — never a synthesized answer; you still have to read the chunks.

    Args:
        query: A natural-language question, in Spanish or English.
        top_k: Max results to return.
        dominio: Optional filter — business domain (e.g. "ventas", "pago").
        doc_type: Optional filter — "architecture", "evento", "flujo" or "generic".
        repo: Optional filter — exact repo name.
    """
    results = _context().search_service.search(
        query, top_k, dominio=dominio, doc_type=doc_type, repo=repo
    )
    return [_result_to_dict(r) for r in results]


@mcp.tool()
def find_architecture(repo: str) -> list[dict[str, Any]]:
    """Full architecture documentation for one repo, looked up by exact name.

    Returns every indexed section of that repo's ARCHITECTURE.md (position in
    the system, stack, HTTP/event API, local setup, notes) in reading order —
    not ranked by relevance to any query. Use this once you already know
    which repo you care about; use `search` first if you only know roughly
    what it does.

    Args:
        repo: Exact repo name (as it appears in the corpus, e.g. "widget-catalog-ms").
    """
    results = _context().search_service.get_chunks(repo=repo, doc_type="architecture")
    return [_result_to_dict(r) for r in results]


@mcp.tool()
def find_related_services(repo: str) -> dict[str, Any]:
    """Exact dependency graph for one repo: what would break if you change it,
    and what it itself depends on.

    This is a deterministic lookup over the corpus's dependency graph (HTTP
    calls + RabbitMQ pub/sub, derived from the docs), not a search — prefer it
    over `search` for "what calls X" / "what does X depend on" questions,
    which ranked search tends to answer poorly or incompletely.

    Args:
        repo: Exact or unambiguous partial repo name.

    Returns a dict with `called_by_http` / `publishes_events_consumed_by`
    (impact of changing this repo) and `calls_by_http` /
    `consumes_events_published_by` (what it depends on). Returns
    `{"error": ...}` if no graph is configured for this corpus, or the repo
    isn't found / is ambiguous.
    """
    graph = _context().graph
    if graph is None:
        return {"error": "No dependency graph configured for this corpus."}

    impacto = graph.impacto(repo)
    deps = graph.deps(repo)
    if impacto is None or deps is None:
        return {"error": f"Repo not found or ambiguous: {repo!r}. Try `search` to find the exact name."}

    return {
        "repo": impacto["repo"],
        "dominio": impacto["dominio"],
        "called_by_http": impacto["http_callers"],
        "publishes_events_consumed_by": impacto["published_events"],
        "calls_by_http": deps["http_calls"],
        "consumes_events_published_by": deps["consumed_events"],
    }


@mcp.tool()
def find_event_consumers(exchange: str) -> dict[str, Any]:
    """Publishers and consumers of one RabbitMQ exchange, by exact or
    unambiguous partial name.

    Deterministic graph lookup — prefer this over `search` for "who
    publishes/consumes X" questions; search over EVENTOS.md can rank a chunk
    that merely *mentions* the exchange above the one that's actually about it.

    Args:
        exchange: Exchange name, e.g. "widget-created".

    Returns `{"error": ...}` if no graph is configured, or the exchange isn't
    found / is ambiguous.
    """
    graph = _context().graph
    if graph is None:
        return {"error": "No dependency graph configured for this corpus."}

    result = graph.evento(exchange)
    if result is None:
        return {"error": f"Exchange not found or ambiguous: {exchange!r}."}
    return result


def main() -> None:
    global _ctx
    parser = argparse.ArgumentParser(description="know MCP server (stdio transport).")
    parser.add_argument(
        "--config",
        default=os.environ.get("KNOW_CONFIG", "config/default.toml"),
        help="Path to a know TOML config. Also settable via the KNOW_CONFIG env var "
        "(useful for MCP host configs that can't easily pass CLI args).",
    )
    args = parser.parse_args()

    config = load_config(Path(args.config))
    _ctx = build_context(config)
    try:
        mcp.run(transport="stdio")
    finally:
        _ctx.close()


if __name__ == "__main__":
    main()
