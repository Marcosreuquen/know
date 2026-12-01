"""Project configuration.

Loaded from a TOML file so the same codebase can point at any knowledge
corpus — see `config/default.toml` for the shape.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, Field


class Config(BaseModel):
    knowledge_root: Path
    index_dir: Path

    # ingestion
    exclude_files: list[str] = Field(default_factory=lambda: ["INDICE.md"])
    chunk_max_tokens: int = 400

    # embeddings
    embedding_engine: str = "sentence_transformer"
    embedding_model: str = "paraphrase-multilingual-MiniLM-L12-v2"

    # vector store
    vector_engine: str = "turbovec"
    bit_width: int = 4

    # graph (structured, non-vector lookups — see know.graph)
    graph_file: str | None = "grafo.json"

    # retrieval
    default_top_k: int = 10
    rrf_k: int = 60  # reciprocal rank fusion constant

    # Ranking tuning — see retrieval/query_analysis.py and metadata_store.ColumnWeights
    # for an explanation of these defaults.
    title_boost: float = 8.0
    """bm25 weight for `section_title`: how strongly to prefer a chunk that is
    *about* a term over one that merely mentions it."""

    repo_boost: float = 3.0
    """bm25 weight for the `repo` column, so bare repo-name lookups land on
    that repo's own docs."""

    specific_max_df_ratio: float = 0.02
    """A content term appearing in at most this fraction of chunks is treated
    as discriminative and gets its own retrieval channel."""

    # api
    api_host: str = "127.0.0.1"
    api_port: int = 8420

    @property
    def vector_store_path(self) -> Path:
        return self.index_dir / f"vectors.{self.vector_engine}.bin"

    @property
    def metadata_db_path(self) -> Path:
        return self.index_dir / "metadata.db"


def load_config(path: str | Path) -> Config:
    path = Path(path)
    with path.open("rb") as f:
        raw = tomllib.load(f)

    base_dir = path.parent
    if "knowledge_root" in raw:
        raw["knowledge_root"] = (base_dir / raw["knowledge_root"]).resolve()
    if "index_dir" in raw:
        raw["index_dir"] = (base_dir / raw["index_dir"]).resolve()

    return Config(**raw)
