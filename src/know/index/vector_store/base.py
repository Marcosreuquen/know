"""Vector store abstraction.

turbovec is the current backend, but it's a young, single-maintainer library
(see the project's smoke-test notes) and its API has quirks — `search` is
batch-only, `add` raises if an id already exists, no update-in-place. None of
that should leak past `turbovec_store.py`: everything else in this codebase
(`sync.py`, `hybrid_search.py`, the API layer) programs against this
interface, so switching to FAISS or anything else later is a new
`VectorStore` implementation + one config value, not a pipeline rewrite.

Every method is batch-first — even a single query is a `(1, dim)` array —
because that's the lowest common denominator across ANN libraries (and
matches turbovec's actual API).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class VectorStore(ABC):
    @abstractmethod
    def add(self, ids: np.ndarray, vectors: np.ndarray) -> None:
        """ids: uint64 (n,). vectors: float32 (n, dim). Raises if any id already exists."""

    @abstractmethod
    def remove(self, ids: np.ndarray) -> None:
        """ids: uint64 (n,). Does not raise if an id is absent."""

    def upsert(self, ids: np.ndarray, vectors: np.ndarray) -> None:
        """Default: remove then add. Backends may override with something cheaper."""
        if len(ids):
            self.remove(ids)
            self.add(ids, vectors)

    @abstractmethod
    def search(
        self, query_vectors: np.ndarray, k: int, allowed_ids: np.ndarray | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        """query_vectors: float32 (n_queries, dim).

        Returns (scores, ids), both shaped (n_queries, effective_k) — ids uint64,
        `effective_k` may be < k for a small/filtered index.
        """

    @abstractmethod
    def save(self, path: str) -> None: ...

    @abstractmethod
    def load(self, path: str) -> None: ...

    @property
    @abstractmethod
    def size(self) -> int: ...
