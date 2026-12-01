"""Contract tests for TurbovecStore, using random vectors (this is purely a
mechanics test of the VectorStore interface — see the smoke test notes in
a separate evaluation for recall with real embeddings)."""

from pathlib import Path

import numpy as np

from know.index.vector_store.turbovec_store import TurbovecStore

DIM = 16


def _random_vectors(n: int, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.standard_normal((n, DIM)).astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return v


def test_add_and_search_roundtrip():
    store = TurbovecStore(dim=DIM, bit_width=4)
    vectors = _random_vectors(20)
    ids = np.arange(20, dtype=np.uint64)
    store.add(ids, vectors)

    assert store.size == 20
    scores, result_ids = store.search(vectors[:1], k=1)
    assert int(result_ids[0][0]) == 0  # nearest neighbor of vector 0 is itself


def test_upsert_replaces_vector_without_duplicating_id():
    store = TurbovecStore(dim=DIM, bit_width=4)
    vectors = _random_vectors(10)
    ids = np.arange(10, dtype=np.uint64)
    store.add(ids, vectors)

    new_vector = _random_vectors(1, seed=99)
    store.upsert(np.array([3], dtype=np.uint64), new_vector)

    assert store.size == 10  # no duplicate, still 10 vectors
    scores, result_ids = store.search(new_vector, k=1)
    assert int(result_ids[0][0]) == 3


def test_remove_then_search_excludes_id():
    store = TurbovecStore(dim=DIM, bit_width=4)
    vectors = _random_vectors(5)
    ids = np.arange(5, dtype=np.uint64)
    store.add(ids, vectors)

    store.remove(np.array([0], dtype=np.uint64))
    assert store.size == 4

    scores, result_ids = store.search(vectors[:1], k=4)
    assert 0 not in {int(i) for i in result_ids[0]}


def test_save_and_load_roundtrip(tmp_path: Path):
    store = TurbovecStore(dim=DIM, bit_width=4)
    vectors = _random_vectors(15)
    ids = np.arange(15, dtype=np.uint64)
    store.add(ids, vectors)

    path = tmp_path / "index.tvim"
    store.save(str(path))

    loaded = TurbovecStore(dim=DIM, bit_width=4)
    loaded.load(str(path))

    assert loaded.size == store.size
    _, before = store.search(vectors[:1], k=3)
    _, after = loaded.search(vectors[:1], k=3)
    assert set(int(i) for i in before[0]) == set(int(i) for i in after[0])


def test_allowed_ids_restricts_search():
    store = TurbovecStore(dim=DIM, bit_width=4)
    vectors = _random_vectors(10)
    ids = np.arange(10, dtype=np.uint64)
    store.add(ids, vectors)

    allowed = np.array([5, 6, 7], dtype=np.uint64)
    _, result_ids = store.search(vectors[:1], k=3, allowed_ids=allowed)
    assert set(int(i) for i in result_ids[0]) <= {5, 6, 7}
