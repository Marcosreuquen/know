"""Fallback parser for any markdown file that doesn't match a known convention.

Splits on H1 (used only to label the doc, not as a chunk boundary) then H2
sections. If a file has no H2 headings at all, the whole body becomes one
chunk (further capped by `max_tokens` if it's long).
"""

from __future__ import annotations

from pathlib import Path

from know.core.models import Chunk
from know.ingestion.md_sections import extract_h1, split_by_level
from know.ingestion.parsers.base import Parser


class GenericMdParser(Parser):
    doc_type = "generic"

    def can_parse(self, relative_path: Path) -> bool:
        return relative_path.suffix.lower() == ".md"

    def parse(
        self, text: str, *, relative_path: Path, dominio: str | None, max_tokens: int
    ) -> list[Chunk]:
        title, rest = extract_h1(text)
        doc_label = title or str(relative_path)
        sections = split_by_level(rest, level=2)

        if not sections:
            return self._make_chunks(
                relative_path=relative_path,
                doc_label=doc_label,
                section_title=title,
                body=rest,
                dominio=dominio,
                repo=None,
                max_tokens=max_tokens,
            )

        chunks: list[Chunk] = []
        for section in sections:
            section_title = section.title or title
            chunks.extend(
                self._make_chunks(
                    relative_path=relative_path,
                    doc_label=doc_label,
                    section_title=section_title,
                    body=section.body,
                    dominio=dominio,
                    repo=None,
                    max_tokens=max_tokens,
                    extra_metadata={"doc_title": title} if title else {},
                )
            )
        return chunks
