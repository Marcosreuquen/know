"""Reciprocal Rank Fusion of dense (turbovec) and lexical (FTS5/BM25) result
lists.

Why hybrid at all: the corpus is full of exact identifiers — repo names,
RabbitMQ exchange names, class/interactor names — that a semantic embedding
can miss or blur, but that BM25 nails. Dense search covers the inverse case
(conceptual questions with no keyword overlap). RRF combines two rankings
without needing their scores to be on a comparable scale, which dense cosine
similarity and BM25 are not.
"""

from __future__ import annotations


def reciprocal_rank_fusion(
    *ranked_id_lists: list[int],
    k: int = 60,
) -> dict[int, float]:
    """Each argument is a list of chunk ids in descending relevance order.
    Returns {chunk_id: fused_score}, not yet sorted or truncated.
    """
    scores: dict[int, float] = {}
    for ranked_ids in ranked_id_lists:
        for rank, chunk_id in enumerate(ranked_ids):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank + 1)
    return scores
