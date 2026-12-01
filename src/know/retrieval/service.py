"""`SearchService` — the one entry point the API, CLI and MCP server all call.
Everything downstream of it is retrieval only: no LLM calls, no
summarization; it retrieves rather than reasoning.

Retrieval runs as three independent channels fused with RRF:

- **dense** — embedding similarity. Answers conceptual questions whose wording
  shares nothing with the target ("qué servicio guarda el catálogo de
  widgets" → `widget-catalog-ms`).
- **lexical** — BM25 over all content terms. Catches exact identifiers that
  embeddings blur together (repo names, exchange names, class names).
- **specific** — BM25 over *only* the terms rare enough in this corpus to
  discriminate (see `query_analysis`). This is the channel that separates the
  chunk that is *about* `widget-created` from other chunks that
  merely list it in a table; without it, common domain words like "consume"
  drown out the one term that actually identifies the answer.

RRF is used rather than score averaging because the three channels produce
incomparable scales (cosine similarity vs. two differently-weighted BM25
runs); rank position is the only thing they agree on.
"""

from __future__ import annotations

import numpy as np

from know.core.config import Config
from know.core.models import SearchResult
from know.embeddings.base import EmbeddingEngine
from know.index.metadata_store import ColumnWeights, MetadataStore
from know.index.vector_store.base import VectorStore
from know.retrieval.hybrid_search import reciprocal_rank_fusion
from know.retrieval.query_analysis import analyze_query

_FETCH_MULTIPLIER = 4
_MIN_FETCH = 20

CHANNELS = ("dense", "lexical", "specific", "fused")

# Best-effort reading order for `get_chunks`'s output — matches the section
# order `documentation generator` actually emits in ARCHITECTURE.md. Not load-bearing
# for correctness (any doc_type/parser not in this list just sorts
# alphabetically after it); it only affects the order chunks are presented in
# when there's no query to rank against.
_ARCHITECTURE_SECTION_ORDER = [
    None,  # the untitled description preamble
    "Posición en el sistema",
    "Stack",
    "Use Cases",
    "Use Cases / API",
    "HTTP API",
    "RabbitMQ (Publica)",
    "RabbitMQ (Consume)",
    "Setup local",
    "Notas especiales",
]


def _section_sort_key(section_title: str | None) -> tuple[int, str]:
    try:
        return (0, str(_ARCHITECTURE_SECTION_ORDER.index(section_title)))
    except ValueError:
        return (1, section_title or "")


class SearchService:
    def __init__(
        self,
        config: Config,
        metadata: MetadataStore,
        vector_store: VectorStore,
        embedder: EmbeddingEngine,
    ) -> None:
        self._config = config
        self._metadata = metadata
        self._vector_store = vector_store
        self._embedder = embedder
        self._column_weights = ColumnWeights(
            section_title=config.title_boost,
            repo=config.repo_boost,
        )

    def search(
        self,
        query: str,
        top_k: int | None = None,
        *,
        dominio: str | None = None,
        doc_type: str | None = None,
        repo: str | None = None,
        channel: str = "fused",
    ) -> list[SearchResult]:
        """`channel` selects a single retrieval channel instead of the fused
        ranking. Only "fused" is meant for production callers; the others exist
        so `scripts/eval_retrieval.py` can attribute a ranking change to the
        channel that caused it.
        """
        if channel not in CHANNELS:
            raise ValueError(f"Unknown channel {channel!r}; expected one of {CHANNELS}")

        top_k = top_k or self._config.default_top_k
        fetch_k = max(top_k * _FETCH_MULTIPLIER, _MIN_FETCH)
        filters = {"dominio": dominio, "doc_type": doc_type, "repo": repo}
        has_filters = any(v is not None for v in filters.values())

        allowed_ids: np.ndarray | None = None
        if has_filters:
            matching = self._metadata.chunk_ids_matching(**filters)
            if not matching:
                return []
            allowed_ids = np.array(matching, dtype=np.uint64)

        analyzed = analyze_query(
            query,
            document_frequency=self._metadata.document_frequency,
            corpus_size=self._metadata.chunk_count(),
            specific_max_df_ratio=self._config.specific_max_df_ratio,
        )

        dense_ranked, dense_scores = self._dense_search(query, fetch_k, allowed_ids)
        lexical_hits = self._metadata.lexical_search(
            analyzed.content_terms, fetch_k, column_weights=self._column_weights, **filters
        )
        specific_hits = (
            self._metadata.lexical_search(
                analyzed.specific_terms, fetch_k, column_weights=self._column_weights, **filters
            )
            if analyzed.specific_terms
            else []
        )

        lexical_ranked = [cid for cid, _ in lexical_hits]
        specific_ranked = [cid for cid, _ in specific_hits]
        lexical_scores = dict(lexical_hits)

        if channel == "dense":
            ordered, scores = dense_ranked[:top_k], {cid: 1.0 for cid in dense_ranked}
        elif channel == "lexical":
            ordered, scores = lexical_ranked[:top_k], dict(lexical_hits)
        elif channel == "specific":
            ordered, scores = specific_ranked[:top_k], dict(specific_hits)
        else:
            fused = reciprocal_rank_fusion(
                dense_ranked, lexical_ranked, specific_ranked, k=self._config.rrf_k
            )
            ordered = sorted(fused, key=lambda cid: fused[cid], reverse=True)[:top_k]
            scores = fused

        chunks_by_id = {c.id: c for c in self._metadata.get_chunks_by_ids(ordered)}
        results: list[SearchResult] = []
        for chunk_id in ordered:
            chunk = chunks_by_id.get(chunk_id)
            if chunk is None:
                continue  # vector index momentarily ahead of metadata commit
            results.append(
                SearchResult(
                    chunk_id=chunk_id,
                    text=chunk.text,
                    source_path=chunk.source_path,
                    doc_type=chunk.doc_type,
                    section_title=chunk.section_title,
                    repo=chunk.repo,
                    dominio=chunk.dominio,
                    score=scores.get(chunk_id, 0.0),
                    dense_score=dense_scores.get(chunk_id),
                    lexical_score=lexical_scores.get(chunk_id),
                )
            )
        return results

    def get_chunks(
        self,
        *,
        repo: str | None = None,
        doc_type: str | None = None,
        dominio: str | None = None,
    ) -> list[SearchResult]:
        """Direct metadata fetch, not a ranked search: every chunk matching the
        given filters, in reading order. For "give me everything about repo X"
        (`find_architecture` in the MCP server) rather than "what's relevant to
        this question" — at least one filter should be given, or this returns
        the whole corpus.
        """
        ids = self._metadata.chunk_ids_matching(repo=repo, doc_type=doc_type, dominio=dominio)
        if not ids:
            return []

        chunks = self._metadata.get_chunks_by_ids(ids)
        chunks.sort(key=lambda c: _section_sort_key(c.section_title))
        return [
            SearchResult(
                chunk_id=c.id,
                text=c.text,
                source_path=c.source_path,
                doc_type=c.doc_type,
                section_title=c.section_title,
                repo=c.repo,
                dominio=c.dominio,
                score=1.0,
            )
            for c in chunks
        ]

    def _dense_search(
        self, query: str, fetch_k: int, allowed_ids: np.ndarray | None
    ) -> tuple[list[int], dict[int, float]]:
        if self._vector_store.size == 0:
            return [], {}

        pool_size = len(allowed_ids) if allowed_ids is not None else self._vector_store.size
        k = min(fetch_k, pool_size)
        if k <= 0:
            return [], {}

        query_vec = self._embedder.encode([query])
        try:
            scores, ids = self._vector_store.search(query_vec, k, allowed_ids=allowed_ids)
        except (KeyError, ValueError):
            # Allowlist referenced an id turbovec doesn't have, or some other
            # index/metadata drift (see sync.py's persistence-ordering note).
            # Degrade to lexical-only rather than failing the whole request.
            return [], {}

        ranked = [int(i) for i in ids[0]]
        score_by_id = {int(i): float(s) for i, s in zip(ids[0], scores[0], strict=True)}
        return ranked, score_by_id
