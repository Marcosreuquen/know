"""Walks `knowledge_root`, classifies each markdown file and dispatches it to
the right parser.

Parser selection is ordered — most specific convention first, `GenericMdParser`
last as a catch-all — so a corpus that doesn't follow a particular convention
still gets indexed, just with coarser section-only chunking.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from know.ingestion.parsers.architecture_md import ArchitectureMdParser
from know.ingestion.parsers.base import Parser
from know.ingestion.parsers.eventos_md import EventosMdParser
from know.ingestion.parsers.flujo_md import FlujoMdParser
from know.ingestion.parsers.generic_md import GenericMdParser

# Order matters: first match wins.
DEFAULT_PARSERS: list[Parser] = [
    ArchitectureMdParser(),
    EventosMdParser(),
    FlujoMdParser(),
    GenericMdParser(),  # catch-all, must stay last
]

_IGNORED_DIR_NAMES = {".git", "node_modules", ".venv", "__pycache__"}

# Convention-specific but harmless elsewhere: `integraciones/microservicio/<dominio>/<repo>`
# is the one place the corpus encodes a business domain in the path. Anything
# that doesn't match just falls back to the top-level directory as a coarse
# category (frontends, quickstarts, infrastructure, ...).
_DOMINIO_MARKER = "microservicio"


def infer_dominio(relative_path: Path) -> str | None:
    parts = relative_path.parts
    if _DOMINIO_MARKER in parts:
        idx = parts.index(_DOMINIO_MARKER)
        if idx + 1 < len(parts) - 1:  # need a segment after it and before the filename
            return parts[idx + 1]
    return parts[0] if len(parts) > 1 else None


@dataclass
class ScannedFile:
    absolute_path: Path
    relative_path: Path
    dominio: str | None
    parser: Parser


def scan(
    knowledge_root: Path,
    *,
    exclude_files: set[str] | None = None,
    parsers: list[Parser] | None = None,
) -> Iterator[ScannedFile]:
    exclude_files = exclude_files or set()
    parsers = parsers or DEFAULT_PARSERS

    for path in sorted(knowledge_root.rglob("*.md")):
        if path.name in exclude_files:
            continue
        if _IGNORED_DIR_NAMES & set(path.relative_to(knowledge_root).parts):
            continue

        relative_path = path.relative_to(knowledge_root)
        parser = next((p for p in parsers if p.can_parse(relative_path)), None)
        if parser is None:
            continue

        yield ScannedFile(
            absolute_path=path,
            relative_path=relative_path,
            dominio=infer_dominio(relative_path),
            parser=parser,
        )
