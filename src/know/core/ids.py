"""Stable id derivation.

Chunk ids must survive re-indexing runs unchanged as long as the chunk's
logical location (source path + section) doesn't change — that's what lets
`sync.py` target a single vector with `VectorStore.upsert` instead of
rebuilding the whole index. We derive a uint64 from a blake2b digest of the
chunk's identity string rather than using an autoincrement counter, which
would shift on every partial re-scan.
"""

from __future__ import annotations

import hashlib


def stable_uint64(identity: str) -> int:
    """Deterministic uint64 hash of an arbitrary identity string."""
    digest = hashlib.blake2b(identity.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, byteorder="big", signed=False)


_UINT64_MODULUS = 1 << 64
_INT64_SIGN_BIT = 1 << 63


def to_sqlite_id(id_: int) -> int:
    """SQLite INTEGER is signed 64-bit; turbovec ids are full-range uint64.
    Wrap the top half into negative space (two's complement) so it fits.
    """
    return id_ - _UINT64_MODULUS if id_ >= _INT64_SIGN_BIT else id_


def from_sqlite_id(value: int) -> int:
    return value + _UINT64_MODULUS if value < 0 else value


def chunk_id(source_path: str, section_title: str | None, ordinal: int = 0) -> int:
    """Stable id for a chunk identified by its source file + section.

    `ordinal` disambiguates multiple chunks that share a section (e.g. when
    the chunker splits an oversized section into parts). Uses the raw
    `section_title` rather than a lowercased slug so headings that differ
    only by case produce different IDs.
    """
    identity = f"{source_path}#{section_title or ''}#{ordinal}"
    return stable_uint64(identity)
