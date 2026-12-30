"""Questions whose sources rightly disagree, found by code.

The rule "if the sources disagree, say so" at the top of the prompt did not
reach the 3B chat model's answers: "how many presidents had pets?" got "all
46", which no source said, and "what is the best pie?" a consensus on pecan
from one article titled "Pecan Pie Is the Best Pie" (2026-12-28). A note
next to the question says what kind of disagreement there is:

* a matter of opinion (the best pie, tabs or spaces): give every main view
* sources that give different figures: their sentences are quoted, so each
  figure can be given with its source

A settled question (the sides of a square) gets no note.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

_OPINION = re.compile(
    r"\b(best|better|worst|greatest|nicest|favou?rites?|overrated|underrated|worth it)\b",
    re.IGNORECASE,
)
# "Best way to clean a pan" and "how do I sleep better" ask for instructions.
# With an aim or figures other than a year ("which card should I pay off
# first to pay the least"), one answer is right.
_NOT_OPINION = re.compile(
    r"\bbest (way|ways|practices?|method|time|friend)\b|\b(least|lowest|cheapest|fastest)\b"
    r"|\bbest[- ](selling|known)\b|^\W*how\b|\b(?!(?:19|20)\d\d\b)\d",
    re.IGNORECASE,
)
_OPINION_SAID = re.compile(
    r"\b(opinions?|subjective|personal (taste|preference)|matter of (taste|preference)|"
    r"no (single|one|definitive) (right|best|correct))\b",
    re.IGNORECASE,
)
OPINION_LINE = "This is a matter of opinion; there is no single right answer."
_YES_NO = re.compile(r"^\W*(is|are|was|were|does|do|did|should|can)\b", re.IGNORECASE)
_DEBATED = re.compile(
    r"\b(debate[ds]?|debating|controvers\w+|matter of (opinion|taste|preference)|"
    r"opinions? (differ|vary|are divided))\b",
    re.IGNORECASE,
)

# Counts only. For "how tall is Mount Everest?" the sentences with a figure
# gave its distance to the sea and the boiling point at its top (2026-12-28).
_FIGURE_QUESTION = re.compile(r"\bhow many\b|\bwhat number of\b", re.IGNORECASE)
# Not "one": "one of the most ..." is not a figure.
_NUMBER_WORDS = {
    word: str(number)
    for number, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve".split(), start=2
    )
}
_NUMBER = re.compile(
    r"(?<![\w.,])\d+(?:[.,]\d+)*(?!\w)|\b(?:" + "|".join(_NUMBER_WORDS) + r")\b", re.IGNORECASE
)
_YEAR = re.compile(r"(1[5-9]|20)\d\d")
_COMMON_WORDS = frozenset(
    "how many what number of the a an is are was were do does did has have had can could "
    "will would in on at to for from by and or there it its they you i my".split()
)
_SHARE = re.compile(r"\b\d+ (out )?of (the )?\d+\b", re.IGNORECASE)
_ONLY = re.compile(r"\bonly\b", re.IGNORECASE)
_NEGATION = re.compile(r"\b(not|never|without|no|none)\b|n't\b", re.IGNORECASE)
# Not after an initial: "Only James K. Polk".
_SENTENCE_END = r"(?<=[.!?])(?<!\b[A-Z]\.)\s+|\n+|\[\.\.\.\]"
_QUOTE_CHARS = 220


def _quote(sentence: str, limit: int = _QUOTE_CHARS) -> str:
    if len(sentence) <= limit:
        return sentence

    return sentence[:limit].rsplit(" ", 1)[0] + " ..."


def _site(result: dict[str, Any]) -> str:
    return (urlsplit(str(result.get("url") or "")).hostname or "").lower().removeprefix("www.")


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _words(text: str) -> set[str]:
    return {_stem(word) for word in re.findall(r"[a-z]+", text.lower())}


def _covers(sentence: str, topic: set[str]) -> bool:
    """True when every topic word is there, also as "presidential" for "president"."""
    words = _words(sentence)
    return all(
        any(word == own or (len(own) >= 5 and word.startswith(own)) for word in words)
        for own in topic
    )


def is_opinion(query: str, results: list[dict[str, Any]]) -> bool:
    """True for a question without one right answer.

    Either its words say so ("best"), or it is a yes/no question that two
    sites or more call debated ("is a hot dog a sandwich?").
    """
    if _OPINION.search(query):
        return not _NOT_OPINION.search(query)

    if not _YES_NO.search(query):
        return False

    debating = {
        _site(result)
        for result in results
        if _DEBATED.search(f"{result.get('title') or ''} {result.get('snippet') or ''}")
    }
    return len(debating) >= 2


def opinion_said(query: str, results: list[dict[str, Any]], answer: str) -> str:
    """The answer, opening with OPINION_LINE when it should say so and does not.

    Asked to say it first, the model left it out of 3 of 4 answers about
    the best pie, which then read as a verdict for pecan (2026-12-28).
    """
    opening = answer.strip()[:300]

    if not opening or not is_opinion(query, results) or _OPINION_SAID.search(opening):
        return answer

    return f"{OPINION_LINE}\n\n{answer}"


def _figures(sentence: str) -> set[str]:
    found = {
        _NUMBER_WORDS.get(match.lower(), match.replace(",", ""))
        for match in _NUMBER.findall(sentence)
    }
    return {figure for figure in found if not _YEAR.fullmatch(figure)}


def _claim_score(sentence: str) -> int:
    """How directly a sentence answers a count: "43 of 46", "only four ... without"."""
    return (
        2 * bool(_SHARE.search(sentence))
        + 2 * bool(_ONLY.search(sentence))
        + 2 * bool(_NEGATION.search(sentence))
        + bool(_figures(sentence))
    )


def different_figures(query: str, results: list[dict[str, Any]]) -> list[tuple[int, str]]:
    """(source number, its sentence) when the sources' figures differ.

    Each source's most direct sentence with every topic word of the
    question; one that names the exceptions ("Only Polk and Trump had no
    pets") needs no figure. Empty when fewer than two sites give a figure,
    or when all of those share one ("4 legs", "four legs").
    """
    if not _FIGURE_QUESTION.search(query):
        return []

    topic = _words(query) - {_stem(word) for word in _COMMON_WORDS}
    claims: list[tuple[int, str]] = []
    figures: dict[str, set[str]] = {}

    if not topic:
        return []

    for result in results:
        text = str(result.get("snippet") or "")
        sentences = [
            " ".join(sentence.split())
            for sentence in re.split(_SENTENCE_END, text)
        ]
        direct = [
            sentence
            for sentence in sentences
            if _covers(sentence, topic)
            and (_figures(sentence) or (_ONLY.search(sentence) and _NEGATION.search(sentence)))
        ]

        if not direct:
            continue

        sentence = max(direct, key=_claim_score)
        claims.append((int(result["rank"]), _quote(sentence)))

        if _figures(sentence):
            figures.setdefault(_site(result), set()).update(_figures(sentence))

    if len(figures) < 2 or set.intersection(*figures.values()):
        return []

    return claims


# Written by local_search/ranked_lists.py at the start of a source's text.
_PAGE_LIST = re.compile(r"^\[(Numbered list|List) on this page: ([^\]]+)\]")


def list_lines(results: list[dict[str, Any]], *, unnumbered: bool = False) -> list[str]:
    """Each source's numbered list, for next to the question.

    ``unnumbered`` adds the lists that do not rank their names.

    In the source's text alone it was passed over: a page calling sweet
    potato "the unarguable best pie" was cited for its number three.
    """
    lines = []

    for result in results:
        match = _PAGE_LIST.match(str(result.get("snippet") or ""))

        if match and (unnumbered or match.group(1) == "Numbered list"):
            # All ten names crowded out the views of the other sources.
            first = "; ".join(match.group(2).split("; ")[:3])
            lines.append(f"- [{result['rank']}] lists: {first}")

    return lines


_LISTED_NAMES = 10


def list_names(results: list[dict[str, Any]]) -> list[str]:
    """The first names of the sources' lists, as the lines of an answer.

    The model copies such a note: "[1] lists: 1. ..." came back as written.
    So this one reads as an answer: "- Wolf Hall, Hilary Mantel, 2009 [3]".
    """
    lists = [
        (int(result["rank"]), match.group(2).split("; "))
        for result in results
        if (match := _PAGE_LIST.match(str(result.get("snippet") or "")))
    ]
    named: dict[str, tuple[str, list[int]]] = {}

    for rank, names in lists:
        for name in names[: max(3, _LISTED_NAMES // len(lists))]:
            name = re.sub(r"^\d{1,3}\. ", "", name)
            key = " ".join(re.findall(r"\w+", name.lower()))
            named.setdefault(key, (name, []))[1].append(rank)

    return [
        f"- {name} {''.join(f'[{rank}]' for rank in dict.fromkeys(ranks))}"
        for name, ranks in named.values()
    ]


_RECORD_QUESTION = re.compile(r"\b(fastest|quickest|records?|highest|longest|farthest)\b", re.IGNORECASE)
_SEX = re.compile(r"\b(wom[ae]n|m[ae]n|male|female|ladies)('?s)?'?\b", re.IGNORECASE)
_WOMEN = re.compile(r"\b(wom[ae]n|female|ladies)('?s)?'?\b", re.IGNORECASE)
_MEN = re.compile(r"\b(m[ae]n|male)('?s)?'?\b", re.IGNORECASE)


def separate_records(query: str, results: list[dict[str, Any]]) -> list[int]:
    """Sources with both men's and women's records, when neither was asked for.

    "What is the fastest 8k ever run?" was answered with the women's record
    as the fastest ever, from a page that gave both (2026-12-28).
    """
    if not _RECORD_QUESTION.search(query) or _SEX.search(query):
        return []

    return [
        int(result["rank"])
        for result in results
        if re.search(r"\brecords?\b|\ball-time\b", _text(result), re.IGNORECASE)
        and _MEN.search(_text(result))
        and _WOMEN.search(_text(result))
    ]


def _text(result: dict[str, Any]) -> str:
    return f"{result.get('title') or ''}\n{result.get('snippet') or ''}"


# "Do I chill the dough before or after ...", "should I use butter or oil". Not
# "can dogs eat grapes or raisins", which offers no choice.
_EITHER_OR = re.compile(
    r"\b(before or after|after or before)\b"
    r"|^\W*(?:(?:so|ok|okay|and|but)[, ]+)*(?:do|should|shall|must)\s+(?:i|we|you)\b"
    r".*\b(\w+ or (?!not\b|so\b|more\b|less\b)\w+)\b",
    re.IGNORECASE | re.DOTALL,
)
_CHOICE_CHARS = 350
_CHOICE_QUOTES = 3


def choice_quotes(query: str, results: list[dict[str, Any]]) -> list[tuple[int, str]]:
    """(source number, its words) on the choice that a question offers.

    One sentence of each source, with nearly all that was asked about; the
    fullest first. Fewer than two say too little to go by.
    """
    match = _EITHER_OR.search(query)

    if match is None:
        return []

    words = set((match.group(1) or match.group(2)).lower().split()) - {"or"}
    # "(about: chocolate chip cookies)" was added to a follow-up.
    topic = {
        word
        for word in _words(query.split("(about:")[0])
        - {_stem(word) for word in _COMMON_WORDS | words | {"put", "should", "be"}}
        if len(word) > 2
    }
    quotes: list[tuple[tuple[int, int], int, str]] = []

    for result in results:
        text = str(result.get("snippet") or "")
        sentences = [
            " ".join(item.split()).lstrip("-#* ") for item in re.split(_SENTENCE_END, text)
        ]
        scores = [
            (
                # "chilling" is there for "chill".
                sum(any(word.startswith(own) for word in _words(item)) for own in topic),
                len(words & set(re.findall(r"\w+", item.lower()))),
            )
            for item in sentences
        ]
        best = max(range(len(sentences)), key=scores.__getitem__)

        # Others are about something near what was asked.
        if scores[best][0] < max(2, len(topic) - 1) or sentences[best].endswith("?"):
            continue

        sentence = sentences[best]

        # "Place them on a baking sheet ...": of what, the sentence before tells.
        if best and re.match(r"(?:\w+ )?(?:them|it|these|this|they)\b", sentence, re.IGNORECASE):
            sentence = f"{sentences[best - 1]} {sentence}"

        quotes.append((scores[best], int(result["rank"]), _quote(sentence, _CHOICE_CHARS)))

    quotes.sort(key=lambda item: item[0], reverse=True)
    return [(rank, sentence) for _, rank, sentence in quotes[:_CHOICE_QUOTES]] if len(quotes) > 1 else []


def choice_answered(query: str, results: list[dict[str, Any]], answer: str) -> str:
    """The answer's first sentence, with the sources' own words below it.

    "Do i chill the dough before or after put in on the baking sheet?" got a
    page on three kinds of cookies and no answer. Told to choose first, the
    model did, but then turned the advice around in one of four tries
    (2026-12-30).
    """
    quotes = choice_quotes(query, results)
    first = re.split(_SENTENCE_END, answer.strip())[0].strip()

    if not quotes or not first:
        return answer

    return "\n".join(
        [first, "", "What the sources say:", "", *(f'- "{sentence}" [{rank}]' for rank, sentence in quotes)]
    )


def conflict_notes(query: str, results: list[dict[str, Any]]) -> list[str]:
    """What the model must know about disagreement, placed next to the question."""
    if is_opinion(query, results):
        return [
            "This is a matter of opinion, with no single right answer: say that first. "
            "Then list each main view or choice in the sources, each starting with a dash (-), "
            "with who holds it and why, and its source number at the end. Do not pick a winner. Do not "
            "say that sources agree unless two of them state the same thing.",
            *(
                ["Include these choices, and the views of the other sources too:", *lists]
                if (lists := list_lines(results))
                else []
            ),
        ]

    quotes = choice_quotes(query, results)

    if quotes:
        return [
            "The question offers a choice. Answer in one sentence: choose, or say that both or neither "
            "will do, and give the reason. Go by these sentences of the sources:",
            *(f'- [{rank}] says: "{sentence}"' for rank, sentence in quotes),
        ]

    # "What are some popular Skyrim mods?": popularity is no matter of taste.
    # Asked for books, the model described the lists ("voted on by 503
    # novelists") and named two books (2026-12-30).
    names = list_names(results)

    if names:
        return [
            "Answer with a list of all the names below that fit the question, one per line "
            "starting with a dash (-), each with its source number. Do not describe the sources "
            "or how their lists were made. From the sources' pages:",
            *names,
        ]

    ranks = separate_records(query, results)

    if ranks:
        return [
            f"Men's and women's records are separate, and {''.join(f'[{rank}]' for rank in ranks)} "
            "has both. Give the men's record and the women's record, each on its own line with "
            "who, the time or mark, the year and the source number. If a source says that a record "
            "was broken later, say so."
        ]

    claims = different_figures(query, results)

    if claims:
        return [
            "The sources give different figures:",
            *(f'- [{rank}] says: "{sentence}"' for rank, sentence in claims),
            "Start by saying that the sources differ. Then give each of these figures as "
            "written, with its source. Do not settle on one number, do not calculate, and do "
            "not say which sources agree.",
        ]

    return []
