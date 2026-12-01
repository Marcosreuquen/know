"""Query term analysis: deciding which words in a question actually
discriminate between chunks in *this* corpus.

Two filters are applied in order: first remove common question and function
words, then select terms whose document frequency in the configured corpus
is low enough to be discriminative. A rare question word is not necessarily
a useful search term, so stopwords are filtered independently of frequency.

The output feeds two separate lexical channels (see `SearchService`): all
content terms, and just the specific ones. The second channel is what lets a
chunk that is *about* a rare identifier outrank the many chunks that merely
mention it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

_TOKEN_RE = re.compile(r"[\w-]+", re.UNICODE)

# Words that carry no retrieval signal regardless of corpus. Deliberately
# small and conservative: anything domain-specific is frequency's job, not
# this list's. Spanish + English, since the corpus and its users mix both.
_STOPWORDS = frozenset(
    """
    el la los las un una unos unas lo al del
    de en por para con sin sobre entre desde hasta
    y o u que qué quien quién como cómo cual cuál cuando cuándo donde dónde
    es son ser esta este esto estas estos está están hay ha han
    se su sus mi mis me te le les nos
    the a an of to in on at for with without from by
    and or is are be was were does do did how what who which where when why
    it its this that these those
    """.split()
)


@dataclass(frozen=True)
class AnalyzedQuery:
    content_terms: list[str]
    """Query tokens minus stopwords — the general lexical channel."""

    specific_terms: list[str]
    """Content terms rare enough in this corpus to be discriminative."""

    def __bool__(self) -> bool:
        return bool(self.content_terms)


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text)


def analyze_query(
    text: str,
    *,
    document_frequency: Callable[[str], int],
    corpus_size: int,
    specific_max_df_ratio: float,
) -> AnalyzedQuery:
    """Split a raw question into its general and discriminative content terms.

    `document_frequency` is injected rather than imported so this stays pure
    policy — the storage layer owns how DF is actually counted.
    """
    tokens = tokenize(text)
    content = [t for t in tokens if t.lower() not in _STOPWORDS]

    # An all-stopword query ("cómo es esto") still deserves a lexical attempt;
    # fall back to the raw tokens rather than searching nothing.
    if not content:
        content = tokens

    if corpus_size <= 0:
        return AnalyzedQuery(content_terms=content, specific_terms=[])

    specific = [
        term
        for term in content
        if document_frequency(term) / corpus_size <= specific_max_df_ratio
    ]
    return AnalyzedQuery(content_terms=content, specific_terms=specific)
