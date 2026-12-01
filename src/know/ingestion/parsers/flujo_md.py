"""Parser for `flujos/flujo-*.md` — end-to-end business process docs.

Convention: `# Flujo: <name>` title,
then H2 sections ("Repos que participan", "Diagrama end-to-end" — often a
mermaid sequence diagram, "Puntos clave", "Flujos vecinos"). These are the
longest narrative docs in the corpus (up to ~100 lines per section), so
`max_tokens` capping in `_make_chunks` matters more here than for
`ARCHITECTURE.md`.

`flujos/FLUJOS.md` itself (the index of the 10 flows) is intentionally left
to `GenericMdParser` — it's a table of links, not a flow description.
"""

from __future__ import annotations

from pathlib import Path

from know.core.models import Chunk
from know.ingestion.md_sections import extract_h1, split_by_level
from know.ingestion.parsers.base import Parser


class FlujoMdParser(Parser):
    doc_type = "flujo"

    def can_parse(self, relative_path: Path) -> bool:
        return relative_path.parent.name == "flujos" and relative_path.name != "FLUJOS.md"

    def parse(
        self, text: str, *, relative_path: Path, dominio: str | None, max_tokens: int
    ) -> list[Chunk]:
        flow_name, rest = extract_h1(text)
        doc_label = flow_name or str(relative_path)
        sections = split_by_level(rest, level=2)

        chunks: list[Chunk] = []
        for section in sections:
            chunks.extend(
                self._make_chunks(
                    relative_path=relative_path,
                    doc_label=doc_label,
                    section_title=section.title,
                    body=section.body,
                    dominio=dominio,
                    repo=None,
                    max_tokens=max_tokens,
                    extra_metadata={"flow_name": flow_name} if flow_name else {},
                )
            )
        return chunks
