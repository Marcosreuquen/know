"""Parser for `ARCHITECTURE.md`.

Convention: `# <repo>` title, then `## <section>` blocks such as
"Posición en el sistema", "Stack", "HTTP API"/"Use Cases", "Setup local",
"Notas especiales", separated by `---` rules (markdown ignores these, no
special handling needed). The text between the title and the first `##` is
the repo's one-paragraph description — arguably the single most useful chunk
per repo, so it's kept as its own chunk with `section_title=None` rather than
being dropped.
"""

from __future__ import annotations

from pathlib import Path

from know.core.models import Chunk
from know.ingestion.md_sections import extract_h1, split_by_level
from know.ingestion.parsers.base import Parser


# Boilerplate section emitted by the generator on every single file
# ("Generado con documentation generator · Skill version: ... · LLM: ..."), often
# identical across documents — indexing it just adds noise that competes
# with real content in dense search, so it's dropped rather than chunked.
_SKIP_SECTIONS = {"trazabilidad del documento"}


class ArchitectureMdParser(Parser):
    doc_type = "architecture"

    def can_parse(self, relative_path: Path) -> bool:
        return relative_path.name == "ARCHITECTURE.md"

    def parse(
        self, text: str, *, relative_path: Path, dominio: str | None, max_tokens: int
    ) -> list[Chunk]:
        repo, rest = extract_h1(text)
        doc_label = repo or str(relative_path)
        sections = split_by_level(rest, level=2)

        chunks: list[Chunk] = []
        for section in sections:
            if section.title and section.title.strip().lower() in _SKIP_SECTIONS:
                continue
            chunks.extend(
                self._make_chunks(
                    relative_path=relative_path,
                    doc_label=doc_label,
                    section_title=section.title,
                    body=section.body,
                    dominio=dominio,
                    repo=repo,
                    max_tokens=max_tokens,
                )
            )
        return chunks
