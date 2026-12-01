from __future__ import annotations

import numpy as np
from sentence_transformers import SentenceTransformer

from know.embeddings.base import EmbeddingEngine


class SentenceTransformerEngine(EmbeddingEngine):
    def __init__(self, model_name: str, *, batch_size: int = 64) -> None:
        self._model = SentenceTransformer(model_name)
        self._batch_size = batch_size
        try:
            self._dim = self._model.get_embedding_dimension()
        except AttributeError:
            # older sentence-transformers versions only have the (now deprecated) name
            self._dim = self._model.get_sentence_embedding_dimension()

    @property
    def dim(self) -> int:
        return self._dim

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self._dim), dtype=np.float32)
        vectors = self._model.encode(
            texts,
            batch_size=self._batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return vectors.astype(np.float32)
