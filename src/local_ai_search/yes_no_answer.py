"""A yes/no question: "Yes" or "No" first, and the sentence that shows it.

"Was there a president that was elected president and vice president?" got
paragraphs on one of them, and no yes (2027-01-01). Told to begin with yes or
no, the 3B model wrote "No" and then what shows the opposite. So it decides
from the closest sentences alone, twice (local_ai/yes_no.py), and code writes
the answer. Without a decision the question is answered as others are.
"""

from __future__ import annotations

import re
from typing import Any

from local_ai_search.adapters import local_ai
from local_ai_search.figure_answer import _clean, _has, _stems, _topic
from local_ai_search.logging import log_event
from local_ai_search.safety import is_hazard
from local_ai_search.source_conflicts import is_opinion
from local_ai_search.source_dates import asks_about_now
from local_ai_search.source_figures import source_pieces

_ASKS = re.compile(
    r"^\W*(?:(?:and|so|but|ok|okay|hey)[, ]+)?"
    r"(?:is|are|was|were|does|do|did|has|have|had|can|could|isn't|aren't|wasn't|weren't|doesn't|don't|didn't)\b",
    re.IGNORECASE,
)
# Not for a page to say ("World War I" is), a matter of judgement, a choice, or more than yes or no.
_OTHER = re.compile(
    r"\b(?:(?<!\bwar )i|me|my|we|our|you|your)\b|\bor\b|\b(?:and|but) (?:why|how|what|who|which|when|where)\b"
    r"|\b(?:good|bad|healthy|unhealthy|harmful|safe|dangerous|worth|should|ok|okay|right|wrong|today|tonight|tomorrow)\b",
    re.IGNORECASE,
)
_SENTENCES = 6
_MAX_MISSING = 0.25
_MIN_CHARS = 20
_MAX_CHARS = 320
_TITLE_CHARS = 80


def asks_yes_no(question: str, results: list[dict[str, Any]]) -> bool:
    return bool(
        _ASKS.search(question)
        and not _OTHER.search(question)
        and not is_hazard(question)
        and not asks_about_now(question)
        and not is_opinion(question, results)
    )


def closest_sentences(question: str, results: list[dict[str, Any]]) -> list[tuple[int, str, str]]:
    """(source number, page title, sentence), those with most words of the question first.

    With its page's title a sentence has nearly all of them, or it can be right and
    show nothing: "Roger Bannister thought otherwise", for whether he was British.
    """
    topic = _topic(question)
    found: list[tuple[float, int, str, str]] = []

    for result in results:
        title = " ".join(str(result.get("title") or "").split())[:_TITLE_CHARS]
        named = _stems(title)

        for piece in source_pieces(str(result.get("snippet") or "")):
            piece = _clean(piece)
            words = _stems(piece)
            here = sum(_has(word, words) for word in topic)

            by_title = sum(_has(word, named) and not _has(word, words) for word in topic)

            if (
                here
                and len(topic) - here - by_title <= _MAX_MISSING * len(topic)
                and _MIN_CHARS < len(piece) <= _MAX_CHARS
                and not piece.endswith("?")
                # A table, a menu or a scoreboard.
                and not re.search("[|\u2022\u25cf]", piece)
                and re.match(r"[\"\u201c(`]?[A-Z0-9`]", piece)
            ):
                found.append((here + 0.4 * by_title - len(piece) / 1000, int(result["rank"]), title, piece))

    found.sort(key=lambda item: -item[0])
    chosen: dict[frozenset[str], tuple[int, str, str]] = {}

    for _, rank, title, piece in found:
        chosen.setdefault(frozenset(_stems(piece)), (rank, title, piece))

        if len(chosen) == _SENTENCES:
            break

    return list(chosen.values())


def yes_no_answer(question: str, results: list[dict[str, Any]], model: str | None = None) -> str | None:
    """The answer, or None when this is no such question or the pages do not settle it."""
    if not asks_yes_no(question, results):
        return None

    sentences = closest_sentences(question, results)

    if not sentences:
        return None

    try:
        decided = local_ai.yes_no_decide(question, [(title, text) for _, title, text in sentences], model)
    except RuntimeError as exc:
        # The question can still be answered as others are.
        log_event("yes_no.decide", event_outcome="unavailable", details={"error": str(exc)})
        return None

    log_event(
        "yes_no.decide",
        event_outcome="success",
        details={"answer": decided[0] if decided else None, "sentences": len(sentences)},
    )

    if decided is None:
        return None

    answer, index = decided
    rank, _, text = sentences[index]
    quote = text.strip(' "\u201c\u201d')
    return f'**{answer.capitalize()}.** According to [{rank}]: "{quote}"'
