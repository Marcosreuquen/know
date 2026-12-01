from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from know.api.schemas import (
    ReindexResponse,
    SearchRequest,
    SearchResponse,
    SearchResultOut,
    SearchResultVerboseOut,
    StatsResponse,
)
from know.context import AppContext
from know.index.sync import sync_index

router = APIRouter()


def _ctx(request: Request) -> AppContext:
    return request.app.state.context


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, request: Request) -> SearchResponse:
    ctx = _ctx(request)
    results = ctx.search_service.search(
        body.query,
        body.top_k,
        dominio=body.dominio,
        doc_type=body.doc_type,
        repo=body.repo,
    )
    out_cls = SearchResultVerboseOut if body.verbose else SearchResultOut
    return SearchResponse(results=[out_cls.from_result(r).model_dump() for r in results])


@router.get("/stats", response_model=StatsResponse)
def stats(request: Request) -> StatsResponse:
    ctx = _ctx(request)
    s = ctx.metadata.stats()
    return StatsResponse(
        chunks=s["chunks"],
        files=s["files"],
        by_doc_type=s["by_doc_type"],
        vector_store_size=ctx.vector_store.size,
    )


@router.post("/reindex", response_model=ReindexResponse)
def reindex(request: Request) -> ReindexResponse:
    """Synchronize the index in the request process; this can block."""
    ctx = _ctx(request)
    result = sync_index(ctx.config, ctx.metadata, ctx.vector_store, ctx.embedder)
    return ReindexResponse(
        files_added=result.files_added,
        files_unchanged=result.files_unchanged,
        files_updated=result.files_updated,
        files_removed=result.files_removed,
        chunks_indexed=result.chunks_indexed,
        chunks_removed=result.chunks_removed,
    )


def _require_graph(ctx: AppContext):
    if ctx.graph is None:
        raise HTTPException(
            status_code=404,
            detail="No graph file configured or found for this corpus (config.graph_file).",
        )
    return ctx.graph


@router.get("/graph/impacto/{repo}")
def graph_impacto(repo: str, request: Request) -> dict[str, Any]:
    graph = _require_graph(_ctx(request))
    result = graph.impacto(repo)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Repo not found or ambiguous: {repo!r}")
    return result


@router.get("/graph/deps/{repo}")
def graph_deps(repo: str, request: Request) -> dict[str, Any]:
    graph = _require_graph(_ctx(request))
    result = graph.deps(repo)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Repo not found or ambiguous: {repo!r}")
    return result


@router.get("/graph/evento/{exchange}")
def graph_evento(exchange: str, request: Request) -> dict[str, Any]:
    graph = _require_graph(_ctx(request))
    result = graph.evento(exchange)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Exchange not found or ambiguous: {exchange!r}")
    return result


@router.get("/graph/buscar/{text}")
def graph_buscar(text: str, request: Request) -> dict[str, Any]:
    graph = _require_graph(_ctx(request))
    return {"query": text, "repos": graph.search_repos(text)}
