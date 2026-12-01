"""SQLite-backed metadata store: chunk text/metadata, an FTS5 lexical index,
and the file manifest `sync.py` diffs against.

This is the source of truth for everything the vector store doesn't know
about (see `VectorStore` docstring) — text, `repo`/`dominio`/`doc_type`
filters, and which files are already indexed at which content hash. The
turbovec index is derived from this and is safe to delete/rebuild from it.

Chunk ids are full-range uint64 (from `core.ids.chunk_id`) but SQLite INTEGER
is signed 64-bit, so ids are stored two's-complement-wrapped via
`to_sqlite_id`/`from_sqlite_id` and converted back on every read.

FastAPI dispatches sync `def` path operations to a worker threadpool, so a
single `MetadataStore` shared across requests (built once at app startup, see
`know.context`) gets used from different threads. `sqlite3.Connection`
objects aren't safe for that by default (`check_same_thread=True` raises).
We open with `check_same_thread=False` and serialize access with a lock —
SQLite only supports one writer at a time regardless, so this doesn't give up
real concurrency, just makes the already-serial access explicit and safe.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from know.core.ids import from_sqlite_id, to_sqlite_id
from know.core.models import Chunk, ManifestEntry

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    source_path TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    section_title TEXT,
    repo TEXT,
    dominio TEXT,
    content_hash TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_chunks_source_path ON chunks(source_path);
CREATE INDEX IF NOT EXISTS idx_chunks_dominio ON chunks(dominio);
CREATE INDEX IF NOT EXISTS idx_chunks_doc_type ON chunks(doc_type);
CREATE INDEX IF NOT EXISTS idx_chunks_repo ON chunks(repo);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text, source_path, repo, section_title,
    content='chunks', content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text, source_path, repo, section_title)
    VALUES (new.id, new.text, new.source_path, new.repo, new.section_title);
END;

CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text, source_path, repo, section_title)
    VALUES ('delete', old.id, old.text, old.source_path, old.repo, old.section_title);
END;

CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text, source_path, repo, section_title)
    VALUES ('delete', old.id, old.text, old.source_path, old.repo, old.section_title);
    INSERT INTO chunks_fts(rowid, text, source_path, repo, section_title)
    VALUES (new.id, new.text, new.source_path, new.repo, new.section_title);
END;

CREATE TABLE IF NOT EXISTS manifest (
    source_path TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    chunk_ids_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

@dataclass(frozen=True)
class ColumnWeights:
    """Per-column bm25 weights, in the column order of the `chunks_fts` table.

    Without weighting, a chunk whose *section title* is `widget-created`
    scores no better than the 40-odd chunks that list that exchange in a
    RabbitMQ table — the title is just a few more tokens in a bag of words.
    Boosting the short, high-signal columns encodes "what is this chunk
    about?" instead of "what words appear in it?".

    `source_path` is downweighted rather than zeroed: paths repeat the repo
    name (which `repo` already covers) and would otherwise let a long path
    outvote real content, but zeroing it loses the only signal for chunks with
    no `repo` set (EVENTOS.md, flujos).
    """

    text: float = 1.0
    source_path: float = 0.3
    repo: float = 3.0
    section_title: float = 8.0

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.text, self.source_path, self.repo, self.section_title)


def _synchronized(method):
    """Serializes access to `self._conn` across threads — see module docstring."""

    def wrapper(self: "MetadataStore", *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


def build_fts_match_query(terms: list[str]) -> str | None:
    """Joins already-selected terms into a safe FTS5 MATCH expression.

    Each term is quoted so that hyphens and other punctuation inside it can't
    be parsed as FTS5 operators — `widget-created` unquoted is a syntax
    error ("no such column: order"), while quoted it becomes a phrase query
    for the three tokens in sequence, which is exactly the match we want.

    Terms are OR'd, so partial keyword overlap still ranks rather than
    requiring every term to be present. *Which* terms get here is a retrieval
    policy decision made upstream in `retrieval.query_analysis` — this
    function only handles FTS5 syntax.
    """
    if not terms:
        return None
    return " OR ".join(f'"{t}"' for t in terms)


class MetadataStore:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.executescript(_SCHEMA)
        # Corpus statistics used by query analysis on every search. Invalidated
        # by any write, since reindexing changes what's rare.
        self._df_cache: dict[str, int] = {}
        self._chunk_count_cache: int | None = None

    def _invalidate_corpus_stats(self) -> None:
        self._df_cache.clear()
        self._chunk_count_cache = None

    @_synchronized
    def close(self) -> None:
        self._conn.close()

    @_synchronized
    def commit(self) -> None:
        self._conn.commit()

    @_synchronized
    def rollback(self) -> None:
        self._conn.rollback()

    # -- chunks ---------------------------------------------------------

    @_synchronized
    def upsert_chunks(self, chunks: list[Chunk]) -> None:
        rows = [
            (
                to_sqlite_id(c.id),
                c.text,
                c.source_path,
                c.doc_type,
                c.section_title,
                c.repo,
                c.dominio,
                c.content_hash,
                json.dumps(c.metadata, ensure_ascii=False),
            )
            for c in chunks
        ]
        self._conn.executemany(
            """
            INSERT OR REPLACE INTO chunks
                (id, text, source_path, doc_type, section_title, repo, dominio, content_hash, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self._invalidate_corpus_stats()

    @_synchronized
    def delete_chunks(self, ids: list[int]) -> None:
        self._conn.executemany(
            "DELETE FROM chunks WHERE id = ?", [(to_sqlite_id(i),) for i in ids]
        )
        self._invalidate_corpus_stats()

    @_synchronized
    def get_chunks_by_ids(self, ids: list[int]) -> list[Chunk]:
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        rows = self._conn.execute(
            f"""
            SELECT id, text, source_path, doc_type, section_title, repo, dominio, content_hash, metadata_json
            FROM chunks WHERE id IN ({placeholders})
            """,
            [to_sqlite_id(i) for i in ids],
        ).fetchall()
        return [self._row_to_chunk(row) for row in rows]

    @staticmethod
    def _row_to_chunk(row: tuple) -> Chunk:
        (id_, text, source_path, doc_type, section_title, repo, dominio, content_hash, metadata_json) = row
        return Chunk(
            id=from_sqlite_id(id_),
            text=text,
            source_path=source_path,
            doc_type=doc_type,
            section_title=section_title,
            repo=repo,
            dominio=dominio,
            content_hash=content_hash,
            metadata=json.loads(metadata_json),
        )

    # -- lexical search ---------------------------------------------------

    @_synchronized
    def lexical_search(
        self,
        terms: list[str],
        k: int,
        *,
        column_weights: ColumnWeights | None = None,
        dominio: str | None = None,
        doc_type: str | None = None,
        repo: str | None = None,
    ) -> list[tuple[int, float]]:
        """Returns [(chunk_id, score)], higher score = more relevant (bm25 negated).

        `column_weights` boosts matches in the short, high-signal columns
        (`section_title`, `repo`) over the body text — the difference between a
        chunk that *is about* something and one that merely mentions it. See
        `ColumnWeights` for why that distinction needs weighting at all.
        """
        match = build_fts_match_query(terms)
        if match is None:
            return []

        weights = column_weights or ColumnWeights()

        clauses = ["chunks_fts MATCH ?"]
        params: list[object] = [match]
        if dominio is not None:
            clauses.append("chunks.dominio = ?")
            params.append(dominio)
        if doc_type is not None:
            clauses.append("chunks.doc_type = ?")
            params.append(doc_type)
        if repo is not None:
            clauses.append("chunks.repo = ?")
            params.append(repo)
        params.append(k)

        # Weights are interpolated, not bound: FTS5 requires bm25()'s weight
        # arguments to be literals. They're floats from a dataclass, never
        # user input, so there's nothing injectable here.
        bm25_args = ", ".join(f"{w:g}" for w in weights.as_tuple())
        sql = f"""
            SELECT chunks.id, bm25(chunks_fts, {bm25_args}) AS raw_score
            FROM chunks_fts
            JOIN chunks ON chunks.id = chunks_fts.rowid
            WHERE {' AND '.join(clauses)}
            ORDER BY raw_score
            LIMIT ?
        """
        try:
            rows = self._conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            # Malformed FTS5 query despite quoting (e.g. an empty-after-strip token) — no lexical hits.
            return []
        # bm25() in FTS5: lower (more negative) = better match. Flip sign so
        # "higher is better", consistent with dense cosine scores.
        return [(from_sqlite_id(id_), -raw_score) for id_, raw_score in rows]

    @_synchronized
    def document_frequency(self, term: str) -> int:
        """How many chunks contain `term`. Cached — query analysis calls this
        per term on every search, and the answer only changes on reindex."""
        if term in self._df_cache:
            return self._df_cache[term]

        match = build_fts_match_query([term])
        if match is None:
            return 0
        try:
            (count,) = self._conn.execute(
                "SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH ?", (match,)
            ).fetchone()
        except sqlite3.OperationalError:
            count = 0

        self._df_cache[term] = count
        return count

    @_synchronized
    def chunk_count(self) -> int:
        if self._chunk_count_cache is None:
            (self._chunk_count_cache,) = self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()
        return self._chunk_count_cache

    @_synchronized
    def chunk_ids_matching(
        self, *, dominio: str | None = None, doc_type: str | None = None, repo: str | None = None
    ) -> list[int]:
        """Chunk ids passing the metadata filters, with no text query — used to build
        turbovec's `allowlist` for filtered dense search."""
        clauses = []
        params: list[object] = []
        if dominio is not None:
            clauses.append("dominio = ?")
            params.append(dominio)
        if doc_type is not None:
            clauses.append("doc_type = ?")
            params.append(doc_type)
        if repo is not None:
            clauses.append("repo = ?")
            params.append(repo)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(f"SELECT id FROM chunks {where}", params).fetchall()
        return [from_sqlite_id(r[0]) for r in rows]

    # -- manifest ---------------------------------------------------------

    @_synchronized
    def get_manifest_entry(self, source_path: str) -> ManifestEntry | None:
        row = self._conn.execute(
            "SELECT source_path, content_hash, chunk_ids_json, updated_at FROM manifest WHERE source_path = ?",
            (source_path,),
        ).fetchone()
        if row is None:
            return None
        source_path, content_hash, chunk_ids_json, updated_at = row
        return ManifestEntry(
            source_path=source_path,
            content_hash=content_hash,
            chunk_ids=json.loads(chunk_ids_json),
            updated_at=updated_at,
        )

    @_synchronized
    def upsert_manifest_entry(self, source_path: str, content_hash: str, chunk_ids: list[int]) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO manifest (source_path, content_hash, chunk_ids_json, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (source_path, content_hash, json.dumps(chunk_ids), datetime.now(UTC).isoformat()),
        )

    @_synchronized
    def delete_manifest_entry(self, source_path: str) -> None:
        self._conn.execute("DELETE FROM manifest WHERE source_path = ?", (source_path,))

    @_synchronized
    def all_manifest_paths(self) -> list[str]:
        rows = self._conn.execute("SELECT source_path FROM manifest").fetchall()
        return [r[0] for r in rows]

    # -- stats --------------------------------------------------------------

    @_synchronized
    def stats(self) -> dict:
        (chunk_count,) = self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()
        (file_count,) = self._conn.execute("SELECT COUNT(*) FROM manifest").fetchone()
        by_doc_type = dict(
            self._conn.execute("SELECT doc_type, COUNT(*) FROM chunks GROUP BY doc_type").fetchall()
        )
        return {"chunks": chunk_count, "files": file_count, "by_doc_type": by_doc_type}
