from __future__ import annotations

from know.core.config import Config
from know.index.vector_store.base import VectorStore


def create_vector_store(config: Config, dim: int) -> VectorStore:
    if config.vector_engine == "turbovec":
        from know.index.vector_store.turbovec_store import TurbovecStore

        return TurbovecStore(dim=dim, bit_width=config.bit_width)

    raise ValueError(f"Unknown vector_engine: {config.vector_engine!r}")
