"""Parser interface. One parser per doc-type convention.

`scanner.py` picks the first parser (in registration order) whose `can_parse`
returns True for a given relative path, falling back to `GenericMdParser`
which handles any markdown file that doesn't match a known convention.
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from know.core.ids import chunk_id
from know.core.models import Chunk
from know.ingestion.chunker import cap_text


def content_hash(text: str) -> str:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).hexdigest()


class Parser(ABC):
    doc_type: str

    @abstractmethod
    def can_parse(self, relative_path: Path) -> bool: ...

    @abstractmethod
    def parse(
        self, text: str, *, relative_path: Path, dominio: str | None, max_tokens: int
    ) -> list[Chunk]: ...

    def _make_chunks(
        self,
        *,
        relative_path: Path,
        doc_label: str,
        section_title: str | None,
        body: str,
        dominio: str | None,
        repo: str | None,
        max_tokens: int,
        extra_metadata: dict[str, Any] | None = None,
    ) -> list[Chunk]:
        """Shared helper: cap an oversized section body and emit 1..N chunks for it.

        `doc_label` — the repo/flow/document name — is prepended to every
        chunk's `text`, not just stored in metadata. Without this, sections
        that repeat near-verbatim across the corpus (every NestJS
        microservice's "Setup local" is `npm install && npm run start:dev`)
        are text-identical and unrankable against each other: nothing
        distinguishes *which* repo's setup instructions a chunk holds, for
        either the dense embedding or the lexical index, because `repo` lives
        only in a metadata column that isn't part of what gets embedded.
        """
        body = body.strip()
        if not body:
            return []

        parts = cap_text(body, max_tokens)
        chunks: list[Chunk] = []
        for ordinal, part in enumerate(parts):
            header = f"# {doc_label}\n" + (f"## {section_title}\n\n" if section_title else "\n")
            text = f"{header}{part}"
            chunks.append(
                Chunk(
                    id=chunk_id(str(relative_path), section_title, ordinal),
                    text=text,
                    source_path=str(relative_path),
                    doc_type=self.doc_type,
                    section_title=section_title,
                    repo=repo,
                    dominio=dominio,
                    content_hash=content_hash(text),
                    metadata=extra_metadata or {},
                )
            )
        return chunks
