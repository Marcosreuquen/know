"""Caps oversized sections into multiple chunks.

Token counting here is a word-count approximation (no tokenizer dependency) —
good enough to bound chunk size for retrieval quality; it doesn't need to
match the embedding model's actual tokenizer exactly.
"""

from __future__ import annotations


def approx_token_count(text: str) -> int:
    return len(text.split())


def cap_text(text: str, max_tokens: int) -> list[str]:
    """Split `text` into parts of at most `max_tokens` words each.

    Prefers splitting on paragraph boundaries (blank lines); only hard-splits
    mid-paragraph if a single paragraph alone exceeds `max_tokens`.
    """
    if approx_token_count(text) <= max_tokens:
        return [text]

    paragraphs = text.split("\n\n")
    parts: list[str] = []
    current: list[str] = []
    current_len = 0

    def flush_current() -> None:
        if current:
            parts.append("\n\n".join(current))

    for paragraph in paragraphs:
        p_len = approx_token_count(paragraph)

        if p_len > max_tokens:
            flush_current()
            current.clear()
            current_len = 0
            words = paragraph.split()
            for i in range(0, len(words), max_tokens):
                parts.append(" ".join(words[i : i + max_tokens]))
            continue

        if current and current_len + p_len > max_tokens:
            flush_current()
            current = []
            current_len = 0

        current.append(paragraph)
        current_len += p_len

    flush_current()
    return parts or [text]
