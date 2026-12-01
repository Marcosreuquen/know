"""Wires config -> embedder -> vector store -> metadata store -> search
service -> graph lookup. Both the API (`api/main.py`, via lifespan) and the
CLI (`cli.py`) build an `AppContext` through this single function so the two
entry points can't drift.
"""

from __future__ import annotations

from dataclasses import dataclass

from know.core.config import Config
from know.embeddings.base import EmbeddingEngine
from know.embeddings.factory import create_embedding_engine
from know.graph.graph_lookup import GraphLookup, load_graph_lookup
from know.index.metadata_store import MetadataStore
from know.index.vector_store.base import VectorStore
from know.index.vector_store.factory import create_vector_store
from know.retrieval.service import SearchService


@dataclass
class AppContext:
    config: Config
    embedder: EmbeddingEngine
    vector_store: VectorStore
    metadata: MetadataStore
    search_service: SearchService
    graph: GraphLookup | None

    def close(self) -> None:
        self.metadata.close()


def build_context(config: Config) -> AppContext:
    embedder = create_embedding_engine(config)
    vector_store = create_vector_store(config, dim=embedder.dim)
    if config.vector_store_path.exists():
        vector_store.load(str(config.vector_store_path))

    metadata = MetadataStore(config.metadata_db_path)
    search_service = SearchService(config, metadata, vector_store, embedder)
    graph = load_graph_lookup(config)

    return AppContext(
        config=config,
        embedder=embedder,
        vector_store=vector_store,
        metadata=metadata,
        search_service=search_service,
        graph=graph,
    )
