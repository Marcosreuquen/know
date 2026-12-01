"""Incremental reindexing — the piece that makes "docs change constantly, no
rebuilds" actually true.

For every scanned file: if its content hash matches the manifest, skip it
entirely (no parse, no embed, no vector-store call). Otherwise re-parse,
re-embed just that file's chunks, and `upsert` them.

Every chunk write goes through `VectorStore.upsert`, never `add`, even for
files that look brand new to the manifest. Why: chunk ids are deterministic
(`source_path` + section, see `core.ids.chunk_id`), so if a previous run
crashed after `vector_store.save()` but before `metadata.commit()` (the
ordering chosen deliberately below), this run's manifest won't know those
chunks were already indexed — but the vector store on disk already has them.
Calling `add` there would hit turbovec's "id already exists" error;
`upsert`'s remove-then-add is a no-op-safe retry.

Persistence ordering matters for the same reason: `vector_store.save()` runs
*before* `metadata.commit()`. If the process dies between the two, the next
run finds an uncommitted (rolled-back) manifest and simply redoes the
(idempotent) work — never the other way around, which would leave the
metadata DB claiming a file is indexed while its vectors never made it to
disk.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

from know.core.config import Config
from know.embeddings.base import EmbeddingEngine
from know.ingestion.scanner import scan
from know.index.metadata_store import MetadataStore
from know.index.vector_store.base import VectorStore


def _file_hash(text: str) -> str:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).hexdigest()


@dataclass
class SyncResult:
    files_added: int = 0
    files_unchanged: int = 0
    files_updated: int = 0
    files_removed: int = 0
    chunks_indexed: int = 0
    chunks_removed: int = 0


def sync_index(
    config: Config,
    metadata: MetadataStore,
    vector_store: VectorStore,
    embedder: EmbeddingEngine,
) -> SyncResult:
    result = SyncResult()
    seen_paths: set[str] = set()

    for scanned in scan(config.knowledge_root, exclude_files=set(config.exclude_files)):
        rel = str(scanned.relative_path)
        seen_paths.add(rel)

        text = scanned.absolute_path.read_text(encoding="utf-8", errors="replace")
        fhash = _file_hash(text)
        existing = metadata.get_manifest_entry(rel)

        if existing and existing.content_hash == fhash:
            result.files_unchanged += 1
            continue

        chunks = scanned.parser.parse(
            text,
            relative_path=scanned.relative_path,
            dominio=scanned.dominio,
            max_tokens=config.chunk_max_tokens,
        )

        old_ids = existing.chunk_ids if existing else []
        new_ids = [c.id for c in chunks]

        if old_ids:
            vector_store.remove(np.array(old_ids, dtype=np.uint64))
            metadata.delete_chunks(old_ids)
            result.chunks_removed += len(old_ids)

        if chunks:
            vectors = embedder.encode([c.text for c in chunks])
            vector_store.upsert(np.array(new_ids, dtype=np.uint64), vectors)
            metadata.upsert_chunks(chunks)
            result.chunks_indexed += len(chunks)

        metadata.upsert_manifest_entry(rel, fhash, new_ids)
        if existing:
            result.files_updated += 1
        else:
            result.files_added += 1

    for path in metadata.all_manifest_paths():
        if path in seen_paths:
            continue
        entry = metadata.get_manifest_entry(path)
        if entry and entry.chunk_ids:
            vector_store.remove(np.array(entry.chunk_ids, dtype=np.uint64))
            metadata.delete_chunks(entry.chunk_ids)
            result.chunks_removed += len(entry.chunk_ids)
        metadata.delete_manifest_entry(path)
        result.files_removed += 1

    vector_store.save(str(config.vector_store_path))
    metadata.commit()

    return result
