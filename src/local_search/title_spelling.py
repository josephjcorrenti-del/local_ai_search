"""Correct a misspelled name from the titles of the pages it found.

"what is the oddesey about?" found five pages on the Odyssey, and the
relevance rule dropped them all: none contains "oddesey" (2026-12-29). The
spelling fix before the search (local_ai_search/spelling.py) suggests no
names, since a dictionary cannot know which one was meant. The search engine
does, and its pages say how the name is written.

Used only when every result was dropped. A word is replaced only when it is
in no dictionary and on none of the pages, and the titles of pages from two
sites share one close spelling.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
import difflib
from functools import lru_cache
from pathlib import Path
import re

from local_search.provider_contract import SearchProviderResult
from local_search.query_relevance import ASKING_WORDS, IGNORED_WORDS
from local_search.result_filter import site_key

DICTIONARY_PATHS = (
    Path("/usr/share/dict/words"),
    Path("/usr/share/dict/american-english"),
)
# "oddesey" and "odyssey" are 0.71 alike.
MIN_LIKENESS = 0.7
MIN_LETTERS = 5
MIN_SITES = 2

_WORD = re.compile(r"[^\W\d_]+")


@lru_cache(maxsize=1)
def _dictionary() -> frozenset[str]:
    for path in DICTIONARY_PATHS:
        try:
            return frozenset(path.read_text(encoding="utf-8", errors="ignore").lower().split())
        except OSError:
            continue

    return frozenset()


def _close(word: str, other: str) -> bool:
    return (
        word[0] == other[0]
        and abs(len(word) - len(other)) <= 2
        and difflib.SequenceMatcher(None, word, other).ratio() >= MIN_LIKENESS
    )


def _spelling_in_titles(word: str, results: Sequence[SearchProviderResult]) -> str | None:
    """The one spelling close to ``word`` that the titles of two sites share."""
    sites: dict[str, set[str]] = {}
    written: dict[str, Counter[str]] = {}

    for result in results:
        for other in _WORD.findall(result.title):
            lower = other.lower()

            if _close(word, lower):
                sites.setdefault(lower, set()).add(site_key(result.url))
                written.setdefault(lower, Counter())[other] += 1

    shared = sorted(
        (other for other in sites if len(sites[other]) >= MIN_SITES),
        key=lambda other: len(sites[other]),
        reverse=True,
    )

    if not shared:
        return None

    # Two spellings as common as each other: no telling which was meant.
    if len(shared) > 1 and len(sites[shared[0]]) == len(sites[shared[1]]):
        return None

    return written[shared[0]].most_common(1)[0][0]


def query_corrected(query: str, results: Sequence[SearchProviderResult]) -> str | None:
    """The question with its misspelled names as the pages write them, or None."""
    on_pages = {
        word.lower()
        for result in results
        for word in _WORD.findall(f"{result.title} {result.snippet}")
    }
    corrected = query

    for word in dict.fromkeys(_WORD.findall(query)):
        lower = word.lower()

        if (
            len(lower) < MIN_LETTERS
            or lower in on_pages
            # "jacksons" is no misspelling of "Jackson".
            or lower.removesuffix("s") in on_pages
            or lower in _dictionary()
            or lower in IGNORED_WORDS
            or lower in ASKING_WORDS
        ):
            continue

        spelling = _spelling_in_titles(lower, results)

        if spelling is not None:
            corrected = re.sub(rf"\b{re.escape(word)}\b", spelling, corrected)

    return corrected if corrected != query else None
