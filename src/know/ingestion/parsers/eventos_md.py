"""Parser for `EVENTOS.md` — the RabbitMQ exchange catalog.

Convention: `# <title>`, an H2 summary
table ("Top eventos por alcance"), then `## Catálogo completo` containing one
`### <exchange>` block per event, each listing
publishers/consumers. One chunk per event is the natural retrieval unit —
"who consumes X" is exactly the kind of question this file answers, and a
whole-file chunk would drown a single event in 75 others.
"""

from __future__ import annotations

import re
from pathlib import Path

from know.core.models import Chunk
from know.ingestion.md_sections import extract_h1, split_by_level
from know.ingestion.parsers.base import Parser

_CATALOG_SECTION_TITLE = "catálogo completo"
_EXCHANGE_NAME_RE = re.compile(r"`([^`]+)`")


def _exchange_name(section_title: str) -> str:
    match = _EXCHANGE_NAME_RE.search(section_title)
    return match.group(1) if match else section_title


class EventosMdParser(Parser):
    doc_type = "evento"

    def can_parse(self, relative_path: Path) -> bool:
        return relative_path.name == "EVENTOS.md"

    def parse(
        self, text: str, *, relative_path: Path, dominio: str | None, max_tokens: int
    ) -> list[Chunk]:
        title, rest = extract_h1(text)
        doc_label = title or str(relative_path)
        top_sections = split_by_level(rest, level=2)

        chunks: list[Chunk] = []
        for section in top_sections:
            is_catalog = (section.title or "").strip().lower() == _CATALOG_SECTION_TITLE

            if not is_catalog:
                chunks.extend(
                    self._make_chunks(
                        relative_path=relative_path,
                        doc_label=doc_label,
                        section_title=section.title,
                        body=section.body,
                        dominio=dominio,
                        repo=None,
                        max_tokens=max_tokens,
                        extra_metadata={"is_event": False},
                    )
                )
                continue

            for event in split_by_level(section.body, level=3):
                if not event.title:
                    continue
                chunks.extend(
                    self._make_chunks(
                        relative_path=relative_path,
                        doc_label=doc_label,
                        section_title=event.title,
                        body=event.body,
                        dominio=dominio,
                        repo=None,
                        max_tokens=max_tokens,
                        extra_metadata={
                            "is_event": True,
                            "exchange": _exchange_name(event.title),
                        },
                    )
                )
        return chunks
