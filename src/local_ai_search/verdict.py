"""How the sources judge one thing, before the answer about it.

"How about chrome?", after good browsers for privacy, got a list of Chrome's
settings that began with "beneficial for privacy", while a source said that it
is the least private (2027-01-02). Asked for a verdict, the 3B model made up
warnings. So code quotes the sentence of a source that judges it.
"""

from __future__ import annotations

import re
from typing import Any

from local_ai_search.figure_answer import _clean, _has, _stems, _topic
from local_ai_search.source_figures import source_pieces

_ASKED = re.compile(
    r"^\W*(?:(?:and|so|but|ok|okay)[, ]+)*(?:how|what) about (?P<item>.+?)\W*\(about: good (?P<topic>[^)]+)\)$",
    re.IGNORECASE,
)
_JUDGES = (
    r"best|worst|least|most|safest|easiest|weakest|strongest|ideal|excellent|poor|recommend(?:ed|s)?|"
    r"avoid|(?:top|good|great|solid|bad|better|worse) (?:pick|choice|option|for|than)|not (?:suitable|good|great|ideal)"
)
# "Most of them", "at least", "most popular browser" judge nothing about it.
_NO_JUDGING = re.compile(
    r"\bat (?:least|most|best|worst)\b|\bmost (?:of|people|users|sites|popular|widely|other|common(?:ly)?)\b"
    r"|\bbest (?:practices?|known|selling)\b",
    re.IGNORECASE,
)
_MIN_CHARS = 25
_MAX_CHARS = 260
_NEAR_WORDS = 8


# "Unlike Chrome, Brave is the best", "for ditching Firefox's data collection".
_NOT_IT = re.compile(
    r"\b(?:from|than|unlike|over|instead of|like|versus|vs\.?|ditching|leaving|replac\w+|based on)\s+(?:the\s+|\w+\s+)?$",
    re.IGNORECASE,
)
_ANOTHER = re.compile(r"[,;:]\s+(?:(?:and|but|while|so)\s+)?(?:the\s+)?[A-Z]")
_ADVISED = re.compile(r"(?:recommend(?:ed|s)?|avoid)$", re.IGNORECASE)


def _words_between(text: str, item: str) -> int | None:
    """Words between the item and the word that judges it, or None when none does."""
    text = _NO_JUDGING.sub(lambda match: "_" * len(match.group(0)), text)
    judged = list(re.finditer(rf"\b(?:{_JUDGES})\b", text, re.IGNORECASE))
    gaps = []

    for place in re.finditer(rf"\b{re.escape(item)}(?!['\u2019]s)(?!\w)", text, re.IGNORECASE):
        if _NOT_IT.search(text[: place.start()]):
            continue

        for word in judged:
            if word.start() >= place.end():
                # "Chrome is the least private"
                between = text[place.end() : word.start()]
                about_it = not _ANOTHER.search(between)
            else:
                # "We recommend ... Chrome", "the best one is Chrome"
                between = text[word.end() : place.start()]
                about_it = bool(_ADVISED.search(word.group(0)) or re.search(r"\b(?:is|are|:)\s+(?:the\s+)?$", between))

            if about_it:
                gaps.append(len(re.findall(r"\w+", between)))

    return min(gaps, default=None)


def verdict_quote(question: str, results: list[dict[str, Any]]) -> tuple[int, str] | None:
    """(source number, sentence) of the source that judges it most directly."""
    asked = _ASKED.search(question.strip())

    if asked is None:
        return None

    item = re.sub(r"^(?:the|an?)\s+", "", asked["item"], flags=re.IGNORECASE)
    topic = _topic(asked["topic"])
    found: list[tuple[int, int, int, str]] = []

    for result in results:
        title = _stems(str(result.get("title") or ""))

        for piece in source_pieces(str(result.get("snippet") or "")):
            piece = _clean(piece)
            gap = _words_between(piece, item)

            if (
                gap is not None
                and gap <= _NEAR_WORDS
                and _MIN_CHARS <= len(piece) <= _MAX_CHARS
                and re.match(r"[\"\u201c(]?[A-Z0-9]", piece)
                and re.search(r"[.!][\"\u201d)]?$", piece)
                and not re.search("[|\u2022\u25cf]", piece)
                and any(_has(word, title | _stems(piece)) for word in topic)
            ):
                found.append((gap, int(result["rank"]), len(piece), piece))

    if not found:
        return None

    _, rank, _, text = min(found)
    return rank, text.strip(' "\u201c\u201d')


def verdict_first(question: str, results: list[dict[str, Any]], answer: str) -> str:
    """The answer, after the sentence of a source that judges what was asked about."""
    quote = verdict_quote(question, results)

    if quote is None or quote[1] in answer:
        return answer

    return f'According to [{quote[0]}]: "{quote[1]}"\n\n{answer}'
