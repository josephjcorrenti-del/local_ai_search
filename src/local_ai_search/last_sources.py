"""A follow-up that the last answer's sources already answer.

"How many of them are out there?", asked after how someone gets an Iron Cross,
was searched and found wall decor and pipe fittings: "no count exists". A source
of the answer before it said "approximately 5 million Iron Crosses of the lower
grade (2nd Class) were issued" (2026-12-30).

Only for questions with a figure or a date as answer, and only when a sentence
has one, of the right kind, for the thing asked about. Any doubt means a search.
"""

from __future__ import annotations

import re
from typing import Any

from local_ai_search.source_dates import asks_about_now
from local_ai_search.source_figures import source_pieces
from local_search.query_relevance import IGNORED_WORDS, text_words, word_normalize


def _same(word: str) -> str:
    """One form of a word: "crosses" is "cross" here, for the search it is "crosse"."""
    word = word_normalize(word)
    return word[:-1] if word.endswith(("sse", "xe", "che", "she")) else word


_SCALE = r"(?:\s+(?:hundred|thousand|million|billion|trillion|dozen))?"
_COUNT = rf"(?<![\w.,$\u00a3\u20ac])\d[\d,]*(?:\.\d+)?{_SCALE}(?![\d%]|\s*(?:percent|st|nd|rd|th)\b)"
# Not "the 4-minute mile".
_DURATION = (
    r"\b(?:\d[\d,]*(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)\s+"
    r"(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?|decades?|centur(?:y|ies))\b"
)
_LENGTH = r"\d[\d,]*(?:\.\d+)?[\s-]*(?:mm|cm|m|km|metres?|meters?|kilomet\w+|feet|foot|ft|inch(?:es)?|miles?)\b"
_DATE = r"\b(?:1\d{3}|20\d{2})\b"

# How the question starts, and what its answer looks like.
_KINDS = (
    (re.compile(r"\bhow long (?:did|does|do|was|were|is|are|has|have|will|can)\b", re.IGNORECASE), _DURATION),
    (re.compile(r"\bhow (?:tall|high|far|deep|wide)\b", re.IGNORECASE), _LENGTH),
    (re.compile(r"\b(?:when (?:did|was|were)|what year|what date)\b", re.IGNORECASE), _DATE),
)
_HOW_MANY = re.compile(
    r"\bhow many (?P<what>.+?)(?:\s+(?:is|are|was|were|do|does|did|has|have|had|can|could|will|would|in|on|"
    r"there|exist|got|get|won|made|came|went)\b|[?(]|$)",
    re.IGNORECASE,
)
# Said of a record, a war or a show that lasted: "stood", "held for", "reigned".
_LASTING = frozenset(
    _same(word)
    for word in "stand stood last lasted lasting hold held remain remained take took go went run ran reign".split()
)
_ASKING = frozenset("how long many much when what year date tall high far deep wide did does was were out there".split())
MAX_QUOTES = 3


def _words(text: str) -> set[str]:
    return {_same(word) for word in text_words(text) if word not in IGNORED_WORDS and word not in _ASKING}


def _near_count(piece: str, thing: str) -> bool:
    """True for "5 million Iron Crosses", not for "5 million men got Iron Crosses"."""
    names = [_same(word) for word in text_words(thing) if word not in IGNORED_WORDS]

    for match in re.finditer(_COUNT, piece):
        if re.fullmatch(_DATE, match.group(0)):
            continue

        after = [_same(word) for word in text_words(piece[match.end() :])[: len(names) + 2]]

        if names and all(name in after for name in names):
            return True

    return False


def answering_passages(question: str, results: list[dict[str, Any]]) -> list[tuple[int, str]]:
    """(source number, sentence) for each sentence that answers the question."""
    if asks_about_now(question):
        return []

    about = question.split("(about:")
    many = _HOW_MANY.search(about[0])
    pattern = next((answer for asked, answer in _KINDS if asked.search(about[0])), None)

    if many is None and pattern is None:
        return []

    words = _words(about[0]) - _LASTING
    topic = _words(about[1]) if len(about) > 1 else set()
    found: list[tuple[int, str]] = []

    for result in results:
        title = _words(str(result.get("title") or ""))

        for piece in source_pieces(str(result.get("snippet") or "")):
            said = _words(piece)

            if many is not None:
                fits = _near_count(piece, many["what"])
            else:
                fits = bool(
                    words
                    and words <= said
                    and re.search(str(pattern), piece, re.IGNORECASE)
                    # The topic may be named by the page, not in each sentence.
                    and len(topic & (said | title)) * 2 >= len(topic)
                )

            if fits:
                # Cut off by the excerpt: "Crosses were", "as well as around [...]".
                shown = re.sub(r"\s*\[?\.\.\.\]?\s*$", "", piece).lstrip("# ")
                found.append((int(result["rank"]), shown if re.search(r"[.!?|]$", shown) else f"{shown} ..."))

    # The first of each source, then the others.
    firsts = {rank: index for index, (rank, _) in reversed(list(enumerate(found)))}
    found = [item for _, item in sorted(enumerate(found), key=lambda entry: entry[0] != firsts[entry[1][0]])]
    return found[:MAX_QUOTES]


def last_answer_evidence(question: str, last: dict[str, Any] | None) -> dict[str, Any] | None:
    """The sources of the last answer that also answer this question."""
    results = (last or {}).get("results") or []
    passages = answering_passages(question, results)

    if not passages:
        return None

    used = {rank for rank, _ in passages}
    before = (last or {}).get("web_retrieval") or {}
    return {
        "artifact_type": "web_search_results",
        "query": question,
        "results": [result for result in results if int(result["rank"]) in used],
        "passages": passages,
        # For the next follow-up, which may be about another of them.
        "last_results": results,
        "web_retrieval": {
            "status": "cached",
            "source": "last_answer",
            "provider": before.get("provider"),
            "coverage": before.get("coverage"),
            "fetched_at": before.get("fetched_at"),
            "warnings": [],
        },
    }


def passage_notes(evidence: dict[str, Any]) -> list[str]:
    """What the model must use, beside the question."""
    passages = evidence.get("passages") or []

    if not passages:
        return []

    return [
        "These sentences of the sources answer the question:",
        *(f'- [{rank}] says: "{sentence}"' for rank, sentence in passages),
        "Give each of these figures, with what it counts or measures as the sentence says it and its "
        "source number. Then say what they leave open. Do not add figures up.",
    ]


_PICTURES = re.compile(r"\b(?:pictures?|photos?|images?|pics?)\b", re.IGNORECASE)
_WHAT_IT_IS = re.compile(
    r"^(?:The |An? )?(?P<name>.+?) (?:is|was|are|were) (?:an?|the) (?P<kind>(?:[a-z]+ ){0,2}[a-z]+?)"
    r"(?= (?:in|of|for|by|that|which|who|from|at|on|with|and|established|awarded|made)\b|[,.;])"
)


def kind_added(question: str, last: dict[str, Any] | None) -> str:
    """The question with what its subject is, as the last sources tell.

    "Iron Cross" alone finds crosses made of iron; "(about: military
    decoration)" does not. Only for a name of two words or more that an
    encyclopedia page of the last answer is about.
    """
    if "(about:" in question or _PICTURES.search(question):
        return question

    asked = {_same(word) for word in text_words(question)}

    for result in (last or {}).get("results") or []:
        name = [_same(word) for word in text_words(re.sub(r"\(.*?\)", "", str(result.get("title") or "")))]

        if "wikipedia.org/" not in str(result.get("url")) or len(name) < 2 or not set(name) <= asked:
            continue

        text = re.sub(r"\s*\([^()]*\)", "", str(result.get("snippet") or "")[:600])
        match = _WHAT_IT_IS.match(text)

        # Not a person: "(23 March 1929 - 3 March 2018) was an English neurologist".
        if match and not re.search(r"^[^(]{0,80}\([^)]*(?:born|\d{4})", str(result["snippet"])):
            kind = match["kind"].strip()

            if not {_same(word) for word in kind.split()} <= asked:
                return f"{question.rstrip()} (about: {kind})"

    return question
