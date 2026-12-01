"""Markdown heading-based splitting shared by the parsers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Section:
    title: str | None
    body: str


def extract_h1(text: str) -> tuple[str | None, str]:
    """Pulls out the first H1 line (`# Title`) and returns (title, remaining_text)."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            title = line[2:].strip()
            rest = "\n".join(lines[:i] + lines[i + 1 :])
            return title, rest
    return None, text


def split_by_level(text: str, level: int) -> list[Section]:
    """Split `text` at headings of exactly `level` (e.g. level=2 -> lines starting with '## ').

    Content before the first matching heading becomes a `Section(title=None, ...)`
    (dropped by callers if empty/whitespace-only). Sub-headings of a *deeper*
    level stay inside the enclosing section's body.
    """
    marker = "#" * level + " "
    lines = text.splitlines()

    sections: list[Section] = []
    current_title: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        body = "\n".join(current_lines).strip()
        if body or current_title is not None:
            sections.append(Section(current_title, body))

    for line in lines:
        # "## " never matches a "### " (or deeper) line: the char right after
        # the marker's '#'-run differs ('#' vs the required space), so a plain
        # startswith is exact for markdown ATX headings — no extra check needed.
        if line.startswith(marker):
            flush()
            current_title = line[len(marker) :].strip()
            current_lines = []
        else:
            current_lines.append(line)
    flush()

    return sections
