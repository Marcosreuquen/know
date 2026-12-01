"""turbovec-backed `VectorStore`.

API details confirmed by hand against turbovec 0.8.0 (not just the README):
- `search(queries, k, allowlist=None)` is batch-only — a single query still
  needs a `(1, dim)` array.
- `add_with_ids` raises `ValueError` if any id already exists — there's no
  update-in-place, hence `VectorStore.upsert`'s default remove-then-add.
- `remove(id)` takes a **single** id, not a batch, despite `add_with_ids`
  being batched — so our batch `remove` loops in Python. Fine at our scale
  (`remove` itself is documented O(1); we're removing thousands of ids per
  reindex run, not millions).
- `len(index)` works (not a documented method, found by introspection —
  worth re-checking on turbovec upgrades).

turbovec's Rust bindings don't document thread-safety, and a single instance
is shared across FastAPI's threadpool (concurrent `/search` calls) plus
whatever thread runs `/reindex`. We serialize access with a lock, same
rationale as `MetadataStore` — correctness over concurrency at this scale.
"""

from __future__ import annotations

import threading

import numpy as np
from turbovec import IdMapIndex

from know.index.vector_store.base import VectorStore


class TurbovecStore(VectorStore):
    def __init__(self, dim: int, bit_width: int = 4) -> None:
        self._dim = dim
        self._bit_width = bit_width
        self._index = IdMapIndex(dim=dim, bit_width=bit_width)
        self._lock = threading.Lock()

    def add(self, ids: np.ndarray, vectors: np.ndarray) -> None:
        if len(ids) == 0:
            return
        with self._lock:
            self._index.add_with_ids(vectors.astype(np.float32), ids.astype(np.uint64))

    def remove(self, ids: np.ndarray) -> None:
        with self._lock:
            for id_ in ids:
                self._index.remove(np.uint64(int(id_)))

    def search(
        self, query_vectors: np.ndarray, k: int, allowed_ids: np.ndarray | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        kwargs = {}
        if allowed_ids is not None:
            kwargs["allowlist"] = allowed_ids.astype(np.uint64)
        with self._lock:
            scores, ids = self._index.search(query_vectors.astype(np.float32), k, **kwargs)
        return scores, ids

    def save(self, path: str) -> None:
        with self._lock:
            self._index.write(path)

    def load(self, path: str) -> None:
        with self._lock:
            self._index = IdMapIndex.load(path)
            self._dim = self._index.dim
            self._bit_width = self._index.bit_width

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._index)
