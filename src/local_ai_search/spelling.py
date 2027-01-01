"""Correct misspelled words in a question before it is searched.

Every topic word must appear on a relevant page, so one typo ("what
frantise is concerned about winter coming") rejects every result. A word
one letter away from another word of the question is that word. Other words
not in the system dictionary are offered to the chat model with the
dictionary's closest words; a change is kept only when the model picks
one of those suggestions, so it cannot rewrite the question.
"""

from __future__ import annotations

import difflib
import re
from functools import lru_cache
from pathlib import Path

from local_ai_search.adapters import local_ai
from local_ai_search.logging import log_event

DICTIONARY_PATHS = (
    Path("/usr/share/dict/words"),
    Path("/usr/share/dict/american-english"),
    Path("/usr/share/dict/british-english"),
)

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9'.+_:#/-]*")
_SUGGESTION_LIMIT = 3
_SUGGESTION_CUTOFF = 0.75
# In shorter words one letter often makes another word.
_SLIP_MIN_LENGTH = 6


class Dictionary:
    """Known words (any case), and lowercase words to suggest."""

    def __init__(self, words: list[str]) -> None:
        self.known = frozenset(word.lower() for word in words)
        # Names (Francoise) are known but never suggested: "frantise" was
        # turned into "francoise" when names were suggestions.
        self.suggestions = sorted(
            {word for word in words if word.isalpha() and word.islower()}
        )


@lru_cache(maxsize=1)
def dictionary_load() -> Dictionary | None:
    """The first system word list found, or None when there is none."""
    for path in DICTIONARY_PATHS:
        try:
            words = path.read_text(encoding="utf-8", errors="ignore").split()
        except OSError:
            continue

        if words:
            return Dictionary(words)

    return None


def spelling_candidates(
    question: str,
    dictionary: Dictionary,
) -> list[tuple[str, list[str]]]:
    """Words of ``question`` that may be misspelled, with suggestions.

    Skipped: dictionary words, words with digits or symbols (qwen2.5:3b,
    llama.cpp), words shorter than three letters, words capitalized after
    the first (Linux, Minecraft: names), and words with no close
    dictionary word (qwen, ollama: nothing to choose).
    """
    candidates: list[tuple[str, list[str]]] = []
    seen: set[str] = set()

    for index, match in enumerate(_TOKEN_PATTERN.finditer(question)):
        word = match.group().rstrip(".:/-'")
        lower = word.lower()

        if (
            len(word) < 3
            or not word.isalpha()
            or lower in dictionary.known
            or lower in seen
            or (index > 0 and word[0].isupper())
        ):
            continue

        seen.add(lower)
        suggestions = difflib.get_close_matches(
            lower,
            dictionary.suggestions,
            n=_SUGGESTION_LIMIT,
            cutoff=_SUGGESTION_CUTOFF,
        )

        if suggestions:
            candidates.append((word, suggestions))

    return candidates


def _one_slip(word: str, other: str) -> bool:
    """True when one letter is wrong, missing, extra, or two are swapped."""
    if abs(len(word) - len(other)) > 1 or word == other:
        return False

    start = 0

    while start < min(len(word), len(other)) and word[start] == other[start]:
        start += 1

    rest, other_rest = word[start:], other[start:]
    return (
        rest[1:] == other_rest[1:]
        or rest[1:] == other_rest
        or rest == other_rest[1:]
        or (rest[:2] == other_rest[:2][::-1] and rest[2:] == other_rest[2:])
    )


def spelled_elsewhere(question: str, word: str, dictionary: Dictionary) -> str | None:
    """The word of the question that ``word`` is a slip of.

    "was there a president that was elected president and vice presidemt?": the
    model kept "presidemt", and the search found nothing (2026-12-31). A word
    with another ending ("boomers", "boomer") is no slip.
    """
    lower = word.lower()

    if len(lower) < _SLIP_MIN_LENGTH:
        return None

    meant = {
        other
        for match in _TOKEN_PATTERN.findall(question)
        if (other := match.rstrip(".:/-'").lower()) in dictionary.known
        and len(other) >= _SLIP_MIN_LENGTH
        and not other.startswith(lower)
        and not lower.startswith(other)
        and _one_slip(lower, other)
    }
    return meant.pop() if len(meant) == 1 else None


def corrections_apply(
    question: str,
    candidates: list[tuple[str, list[str]]],
    chosen: list[str],
) -> str:
    """Replace each word whose chosen spelling is one of its suggestions."""
    if len(chosen) != len(candidates):
        return question

    corrected = question

    for (word, suggestions), choice in zip(candidates, chosen):
        choice = choice.strip().lower()

        if choice not in suggestions:
            continue

        if word[0].isupper():
            choice = choice[0].upper() + choice[1:]

        corrected = re.sub(
            rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])",
            choice,
            corrected,
        )

    return corrected


def spelling_correct(question: str, *, typed: str | None = None) -> str:
    """Return ``question`` with misspelled words corrected.

    ``typed`` is what the user wrote when ``question`` was completed from the
    conversation: only its words are checked. The others were searched before,
    and "ska", from the question before it, became "skate" (2026-12-29).

    Returns the question unchanged when there is no system dictionary,
    nothing to check, or the model is unavailable: a search with a typo
    is better than no search.
    """
    dictionary = dictionary_load()

    if dictionary is None:
        return question

    candidates = spelling_candidates(question, dictionary)

    if typed is not None:
        own = {word.rstrip(".:/-'").lower() for word in _TOKEN_PATTERN.findall(typed)}
        candidates = [item for item in candidates if item[0].lower() in own]

    typed_question = question

    for word, _ in candidates:
        meant = spelled_elsewhere(question, word, dictionary)

        if meant is not None:
            question = corrections_apply(question, [(word, [meant])], [meant])

    if question != typed_question:
        log_event(
            "spelling.correct",
            event_outcome="corrected",
            details={
                "question": typed_question,
                "corrected": question,
                "reason": "spelled right elsewhere in the question",
            },
        )
        left = {word for word, _ in spelling_candidates(question, dictionary)}
        candidates = [item for item in candidates if item[0] in left]

    if not candidates:
        return question

    try:
        chosen = local_ai.spelling_choose(question, candidates)
    except RuntimeError as exc:
        log_event(
            "spelling.correct",
            event_outcome="unavailable",
            details={"question": question, "error": str(exc)},
        )
        return question

    corrected = corrections_apply(question, candidates, chosen)

    log_event(
        "spelling.correct",
        event_outcome="corrected" if corrected != question else "unchanged",
        details={
            "question": question,
            "corrected": corrected,
            "candidates": [[word, suggestions] for word, suggestions in candidates],
            "chosen": chosen,
        },
    )
    return corrected
