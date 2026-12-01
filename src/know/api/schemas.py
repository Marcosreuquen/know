from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from know.core.models import SearchResult


class SearchRequest(BaseModel):
    query: str
    top_k: int | None = None
    dominio: str | None = None
    doc_type: str | None = None
    repo: str | None = None
    verbose: bool = False
    """Include chunk_id/dense_score/lexical_score in the response — diagnostic
    fields useful for debugging retrieval quality, not for answering a
    question. Off by default: measured on a real agent (see README's
    "Real-agent case study"), a response padded with fields it doesn't need
    cost meaningfully more of the caller's own reasoning time to parse than a
    lean one — the same shape the MCP tools already returned, see
    docs/decisions.md."""


class SearchResultOut(BaseModel):
    """Default `/search` result shape — matches what the MCP tools return
    (`mcp_server._result_to_dict`), deliberately excluding fields that help
    debug ranking but don't help answer a question."""

    text: str
    source_path: str
    doc_type: str
    section_title: str | None = None
    repo: str | None = None
    dominio: str | None = None
    score: float

    @classmethod
    def from_result(cls, r: SearchResult) -> "SearchResultOut":
        return cls(
            text=r.text,
            source_path=r.source_path,
            doc_type=r.doc_type,
            section_title=r.section_title,
            repo=r.repo,
            dominio=r.dominio,
            score=r.score,
        )


class SearchResultVerboseOut(SearchResultOut):
    """`verbose=true` shape — adds the ranking-diagnostic fields back in."""

    chunk_id: int
    dense_score: float | None = None
    lexical_score: float | None = None

    @classmethod
    def from_result(cls, r: SearchResult) -> "SearchResultVerboseOut":
        return cls(
            chunk_id=r.chunk_id,
            text=r.text,
            source_path=r.source_path,
            doc_type=r.doc_type,
            section_title=r.section_title,
            repo=r.repo,
            dominio=r.dominio,
            score=r.score,
            dense_score=r.dense_score,
            lexical_score=r.lexical_score,
        )


class SearchResponse(BaseModel):
    # Not a fixed pydantic item type on purpose: the shape varies with
    # SearchRequest.verbose (SearchResultOut vs SearchResultVerboseOut), and
    # both `.from_result()` classmethods already guarantee a validated shape
    # before this wraps them.
    results: list[dict[str, Any]]


class StatsResponse(BaseModel):
    chunks: int
    files: int
    by_doc_type: dict[str, int]
    vector_store_size: int


class ReindexResponse(BaseModel):
    files_added: int
    files_unchanged: int
    files_updated: int
    files_removed: int
    chunks_indexed: int
    chunks_removed: int
