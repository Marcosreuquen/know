"""Core data models shared across the ingestion, index and retrieval layers."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Chunk(BaseModel):
    """A single retrievable unit produced by a parser.

    `id` is a stable uint64 derived from (source_path, section_slug) — see
    `know.core.ids.chunk_id`. It must stay identical across re-indexing runs
    as long as the chunk's logical location doesn't change, so that the vector
    store `upsert` can target the right vector without a full rebuild.
    """

    id: int
    text: str
    source_path: str
    doc_type: str
    section_title: str | None = None
    repo: str | None = None
    dominio: str | None = None
    content_hash: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ManifestEntry(BaseModel):
    """Tracks what's currently indexed for one source file, so `sync.py` can
    diff the filesystem against it instead of re-embedding everything."""

    source_path: str
    content_hash: str
    chunk_ids: list[int]
    updated_at: str


class SearchResult(BaseModel):
    chunk_id: int
    text: str
    source_path: str
    doc_type: str
    section_title: str | None = None
    repo: str | None = None
    dominio: str | None = None
    score: float
    dense_score: float | None = None
    lexical_score: float | None = None
