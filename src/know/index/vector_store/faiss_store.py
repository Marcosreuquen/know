"""Placeholder for a future FAISS-backed `VectorStore`.

Not implemented in the MVP — turbovec is the default and only working
backend. This file exists to make the swap point concrete: if turbovec turns
out to be a dead end ,
implementing `FaissStore(VectorStore)` here and adding one branch to
`factory.create_vector_store` is the entire migration. No other module
should need to change, since nothing outside `index/vector_store/` imports a
backend directly.

Sketch: `faiss.IndexIDMap(faiss.IndexFlatIP(dim))` gives the same
uint64-id-keyed batch add/search contract as turbovec's `IdMapIndex`. FAISS's
`remove_ids` *is* batched (unlike turbovec's per-id `remove`), so `upsert`
could likely be implemented more efficiently than the default
remove-then-add here.
"""

from __future__ import annotations

import numpy as np

from know.index.vector_store.base import VectorStore


class FaissStore(VectorStore):
    def __init__(self, dim: int) -> None:
        raise NotImplementedError("FaissStore is a planned swap target, not implemented yet.")

    def add(self, ids: np.ndarray, vectors: np.ndarray) -> None:
        raise NotImplementedError

    def remove(self, ids: np.ndarray) -> None:
        raise NotImplementedError

    def search(
        self, query_vectors: np.ndarray, k: int, allowed_ids: np.ndarray | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        raise NotImplementedError

    def save(self, path: str) -> None:
        raise NotImplementedError

    def load(self, path: str) -> None:
        raise NotImplementedError

    @property
    def size(self) -> int:
        raise NotImplementedError
