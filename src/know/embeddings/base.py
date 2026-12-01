"""Embedding provider abstraction.

Same rationale as `know.index.vector_store.base.VectorStore`: nothing
outside this package should import `sentence_transformers` (or whatever
provider comes next — a local Ollama endpoint, a different HF model) directly.
Swapping models/providers is a new `EmbeddingEngine` implementation + one
config value, not a pipeline change.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class EmbeddingEngine(ABC):
    @property
    @abstractmethod
    def dim(self) -> int: ...

    @abstractmethod
    def encode(self, texts: list[str]) -> np.ndarray:
        """Returns float32 (len(texts), dim), L2-normalized (cosine via dot product)."""
