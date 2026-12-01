from __future__ import annotations

from know.core.config import Config
from know.embeddings.base import EmbeddingEngine


def create_embedding_engine(config: Config) -> EmbeddingEngine:
    if config.embedding_engine == "sentence_transformer":
        from know.embeddings.sentence_transformer_engine import SentenceTransformerEngine

        return SentenceTransformerEngine(config.embedding_model)

    raise ValueError(f"Unknown embedding_engine: {config.embedding_engine!r}")
