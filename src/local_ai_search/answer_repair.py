"""Corrections that follow from comparing an answer with its sources.

"How many engineers are in the US?" gave the right figures of source [5] and
cited [1] and [3]; "how much do they make?" added a range "to over $180,000"
that no source has (2026-12-30). For each sentence:

* a source number that has none of its names and numbers is replaced by the one
  source that has them
* a sentence with a number that is in no source is removed

Any doubt leaves the sentence as it is: claims in several other sources, a
number that is a source's figure rounded, tables and code. A question with
numbers of its own ("$5,000 at 24% and $3,500 at 18%") asks for a calculation,
and "how do i use an abacus?" for examples: 283 + 157 is not made up.
"""

from __future__ import annotations

from datetime import date, timedelta
import itertools
import re
from typing import Any

from local_ai_search.source_check import (
    CITED,
    CITED_AFTER_STOP,
    SENTENCE_END,
    SourceText,
    claims_get,
    is_heading,
    question_text,
    source_text,
)
from local_search.query_relevance import IGNORED_WORDS, text_words, word_normalize

_GROUP = r"\[\d+(?:\s*,\s*\d+)*\]"
_GROUPS = re.compile(rf"{_GROUP}(?:\s*(?:,|and|&)?\s*{_GROUP})*")
_ITEM = re.compile(r"^(\s*(?:[-*\u2022]\s+|\d{1,3}[.)]\s+)?)(.*)$", re.DOTALL)
_FIGURE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|m|million|bn|billion|trillion)?\b", re.IGNORECASE)
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9, "trillion": 1e12}
# "The 21st century" is worked out from a date, "100%" and "24/7" are ways of speaking.
_PART_END = re.compile(r",?\s+(?:and|but|while|which|with)\s+|[,;]\s+", re.IGNORECASE)
_HOW_TO = re.compile(r"\bhow (?:do|can|would|should|to)\b", re.IGNORECASE)
_MEASURED = r"\s*(?:%|percent|\u00b0|degrees|[FC]\b)"
_NO_FIGURE = re.compile(r"\b\d+(?:st|nd|rd|th)\b|\b100\s*(?:%|percent)|\b24/7\b|\b24 hours\b", re.IGNORECASE)


def _figures(text: str) -> set[float]:
    """Each number, and what it stands for with its scale: 1.8 and 1,800,000."""
    found = set()

    for number, scale in _FIGURE.findall(text):
        value = float(number.replace(",", ""))
        found.update({value, value * _SCALE.get(scale.lower(), 1)})

    return found


def _rounded_from(value: float, figures: set[float]) -> bool:
    """True when a figure, rounded as far as ``value`` is, gives it."""
    if value in figures:
        return True

    digits = len(f"{value:.6g}".replace(".", "").strip("0").split("e")[0]) if value else 0
    return digits >= 2 and any(
        # 184,300 is no "180,000".
        abs(figure - value) <= 0.02 * value and float(f"{figure:.{digits}g}") == value
        for figure in figures
        if figure
    )


def _ranks(text: str) -> list[int]:
    return [int(rank) for group in CITED.findall(text) for rank in re.findall(r"\d+", group)]


class _Sources:
    def __init__(self, question: str, results: list[dict[str, Any]], today: date) -> None:
        # Tomorrow and yesterday follow from today.
        days = [today + timedelta(days=number) for number in (-1, 0, 1)]
        given = "\n".join(question_text(question, day) for day in days)
        self.given = SourceText(given)
        texts = {int(result["rank"]): source_text(result) for result in results}
        self.texts = {rank: SourceText(text) for rank, text in texts.items()}
        self.calculates = len(_FIGURE.findall(question)) > 1
        self.how_to = bool(_HOW_TO.search(question))
        self.labels = [_labels(text) for text in texts.values()]
        self.figures = _figures("\n".join([given, *texts.values()]))

    def found_in(self, sentence: str) -> list[set[int]]:
        """For each claim of the sentence that a source has: which ones."""
        found = []

        for kind, claim in claims_get(CITED.sub(" ", sentence)):
            if not self.given.has(kind, claim):
                ranks = {rank for rank, text in self.texts.items() if text.has(kind, claim, whole=True)}
                ranks = ranks or {rank for rank, text in self.texts.items() if text.has(kind, claim)}
                found.extend([ranks] if ranks else [])

        return found

    def swapped(self, sentence: str) -> bool:
        """True when it gives one thing the figure of another in the same table.

        "Engineers in general (excluding electrical or electronics) earn $125,040":
        that is the row of electrical and electronics engineers, and the row
        "Engineers" has $108,620.
        """
        text = CITED.sub(" ", sentence)
        numbers = {float(number.replace(",", "")) for number, _ in _FIGURE.findall(text)}
        about = _named(_LEFT_OUT.sub(" ", text))

        for labels in self.labels:
            for value in numbers:
                own = [words for words, number in labels if number == value]
                # The row of what the sentence is about, with another figure.
                right = [words for words, number in labels if number not in numbers and words <= about]

                if own and right and all(2 * len(words & about) < len(words) for words in own):
                    return True

        return False

    def made_up(self, sentence: str) -> bool:
        """True when the sentence has a number that is in no source."""
        if self.calculates:
            return False

        text = _NO_FIGURE.sub(" ", CITED.sub(" ", sentence))
        return any(
            (kind == "amount" or kind == "number" and (not self.how_to or _is_measured(text, claim)))
            and not self.given.has(kind, claim)
            and not any(source.has(kind, claim) for source in self.texts.values())
            and not all(
                _rounded_from(float(number.replace(",", "")) * _SCALE.get(scale.lower(), 1), self.figures)
                for number, scale in _FIGURE.findall(_claim_with_scale(text, claim))
            )
            for kind, claim in claims_get(text)
        )


# "Electrical engineers : $120,630", also in one line with others, and "| Teen | 8 |".
_LABELED = re.compile(
    r"(?<![A-Za-z])([A-Z][A-Za-z][A-Za-z ,&'\u2019/-]{1,70}?)\s*(?:\([^()]*\)\s*)?[:|]\s*[$\u00a3\u20ac]?"
    r"(\d[\d,]*(?:\.\d+)?)(?![\d%]|\s*(?:-|\u2013|to)\s*\d)"
)
_LEFT_OUT = re.compile(
    r"\((?:excluding|except|not|other than)\b[^)]*\)|\b(?:excluding|except(?: for)?|other than)\b[^,.;]*",
    re.IGNORECASE,
)
# What a figure is, not whose.
_NO_NAME = frozenset(
    word_normalize(word)
    for word in "median average mean total number annual yearly monthly hourly pay wage wages salary salaries cost "
    "price year month hour day rate amount published updated date time jobs rank page step note source".split()
)


def _named(text: str) -> set[str]:
    return {word for word in _content(text) if word not in _NO_NAME and not word[0].isdigit()}


def _labels(text: str) -> list[tuple[set[str], float]]:
    """Whose figure each one of a table or list is."""
    return [
        (words, float(number.replace(",", "")))
        for label, number in _LABELED.findall(text)
        if (words := _named(label))
    ]


def _is_measured(text: str, number: str) -> bool:
    plain = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return bool(re.search(rf"\$\s*{re.escape(number)}\b|(?<![\w.]){re.escape(number)}{_MEASURED}", plain))


def _claim_with_scale(text: str, claim: str) -> str:
    """The number with the word after it: "1.8 million"."""
    match = re.search(rf"(?<![\w.]){re.escape(claim)}\b(?:\s*\w+)?", re.sub(r"(?<=\d),(?=\d{3})", "", text))
    return match.group(0) if match else claim


def _without_made_up_end(sentence: str, sources: _Sources) -> str | None:
    """The sentence without a last part that has the made-up number, or None.

    "The price is $49,782, up 1.04% today and up 6.53% this week [1]." loses
    the week, and keeps the price.
    """
    match = re.fullmatch(rf"(.*?)((?:\s*{_GROUP})*)([.!?]?)", sentence.strip(), re.DOTALL)
    text, cited, stop = match.groups()  # type: ignore[union-attr]

    for cut in reversed(list(_PART_END.finditer(text))):
        left = text[: cut.start()]

        if not sources.made_up(left):
            figures = [claim for claim in claims_get(CITED.sub(" ", left)) if claim[0] in ("number", "amount")]
            # Not "(about 5" nor "**5".
            whole = left.count("(") == left.count(")") and left.count("**") % 2 == 0
            return f"{left}{cited}{stop or '.'}" if figures and whole else None

    return None


def _recited(part: str, sources: _Sources) -> str:
    """One statement and its source numbers, with the right ones."""
    cited = _ranks(part)
    found = sources.found_in(part)
    wrong = [ranks for ranks in found if not ranks & set(cited)]

    if not cited or not wrong:
        return part

    all_of_it = set.intersection(*found)

    # One source has the whole statement.
    if len(all_of_it) == 1:
        return _GROUPS.sub(f"[{all_of_it.pop()}]", part, count=1)

    kept = [rank for rank in cited if any(rank in ranks for ranks in found)]
    only = sorted({rank for ranks in wrong if len(ranks) == 1 for rank in ranks})
    right = sorted({*kept, *only})

    if not only or not all(ranks & set(right) for ranks in wrong):
        return part

    return _GROUPS.sub("".join(f"[{rank}]" for rank in right), part, count=1)


def _sentence_recited(sentence: str, sources: _Sources) -> str:
    groups = list(_GROUPS.finditer(sentence))

    if not groups:
        return sentence

    # "[1] According to ...": the number is for what follows.
    leading = not re.search(r"\w", sentence[: groups[0].start()])
    cuts = [group.start() for group in groups[1:]] if leading else [group.end() for group in groups[:-1]]
    edges = [0, *cuts, len(sentence)]
    return "".join(_recited(sentence[start:end], sources) for start, end in zip(edges, edges[1:]))


def answer_repaired(
    question: str, results: list[dict[str, Any]], answer: str, *, today: date | None = None
) -> str:
    """The answer with right source numbers and without made-up figures.

    Unchanged when nothing would be left.
    """
    sources = _Sources(question, results, today or date.today())
    lines = answer.split("\n")
    # None where a line was removed.
    kept: list[str | None] = []
    code = False
    removed = False

    for index, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            code = not code

        if code or not line.strip() or line.lstrip().startswith(("|", "```", ">")) or is_heading(line):
            kept.append(line)
            continue

        start, body = _ITEM.match(line).groups()  # type: ignore[union-attr]
        following = next((item for item in lines[index + 1 :] if item.strip()), "")
        # What is indented under an item needs it.
        has_children = len(following) - len(following.lstrip()) > len(line) - len(line.lstrip())
        sentences = SENTENCE_END.split(CITED_AFTER_STOP.sub(r" \2\1 ", body).replace("  ", " "))
        sentences = [item.replace("] .", "].").strip() for item in sentences]
        left = [
            part
            for item in sentences
            if item
            and (
                part := item
                if has_children or not (sources.made_up(item) or sources.swapped(item))
                else _without_made_up_end(item, sources)
            )
        ]
        new = [_sentence_recited(item, sources) for item in left]

        if new == [item for item in sentences if item]:
            kept.append(line)
        elif new and re.search(r"\w", CITED.sub("", " ".join(new))):
            kept.append(start + " ".join(new))
            removed = removed or len(left) < len(sentences)
        else:
            kept.append(None)
            removed = True

    if not removed:
        return "\n".join(line for line in kept if line is not None)

    text = _without_empty_parts(kept)
    return text if any(not is_heading(line) for line in text.split("\n") if line.strip()) else answer


def _without_empty_parts(lines: list[str | None]) -> str:
    """The lines without headings that have lost all that was under them."""
    kept: list[str] = []

    for index, line in enumerate(lines):
        if line is None:
            continue

        if line.strip() and is_heading(line):
            # The lines right under it, up to an empty one.
            under = itertools.dropwhile(lambda item: item == "", lines[index + 1 :])
            block = list(itertools.takewhile(lambda item: item is None or item.strip(), under))

            if block and not any(block):
                continue

        kept.append(line)

    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


# Not "it cites none", which the reader of a chat may not follow.
UNCITED_NOTE = (
    "None of the pages I found backs this up directly, so take it as the model's own knowledge:"
)
MOSTLY_OWN_NOTE = "Little of this is in the pages I found, so take it as the model's own knowledge:"
_SAYS_SO = re.compile(
    r"\b(?:sources?|pages?|results?|evidence)\b[^.]{0,60}\b(?:not|n't|no|none|unrelated|irrelevant)\b"
    r"|\b(?:not|none|no)\b[^.]{0,40}\b(?:sources?|pages?)\b",
    re.IGNORECASE,
)
_MIN_SHARED = 3
# Measured on 149 saved answers of four statements or more: none of them falls
# below a quarter, and an invented one had 1 of 15.
_MIN_STATEMENTS = 4
_BACKED_WORDS = 0.4
_BACKED_SHARE = 0.25


def _content(text: str) -> set[str]:
    return {word_normalize(word) for word in text_words(text) if len(word) > 2 and word not in IGNORED_WORDS}


def _source_of(sentence: str, question: str, sources: _Sources, said: dict[int, list[set[str]]]) -> int | None:
    """The first source with a sentence that says nearly the same."""
    words = _content(sentence)
    # Something new must be shared, not only the question's words.
    new = words - _content(question)

    if len(words) < _MIN_SHARED or not new:
        return None

    claims = sources.found_in(sentence)
    quotes = [claim for claim in claims_get(sentence) if claim[0] == "quote" and len(claim[1].split()) > 4]

    for rank, text in sources.texts.items():
        if any(text.has(*quote) for quote in quotes):
            return rank

    for rank, sentences in said.items():
        if all(rank in ranks for ranks in claims) and any(
            len(words & other) >= max(_MIN_SHARED, 0.75 * len(words)) and new & other for other in sentences
        ):
            return rank

    return None


def mostly_own(question: str, results: list[dict[str, Any]], answer: str, today: date) -> bool:
    """True when few of the answer's statements have their words in any one source.

    Citations do not count: "running hands, as described in [1]" was the only
    one in nine sentences on how to run on your hands.
    """
    sources = _Sources(question, results, today)
    words_of = [_content(source_text(result)) for result in results]
    asked = _content(question)
    statements = backed = 0
    code = False

    for line in answer.split("\n"):
        if line.lstrip().startswith("```"):
            code = not code

        if code or not line.strip() or line.lstrip().startswith(("|", "```")) or is_heading(line):
            continue

        if line.rstrip("* ").endswith(":"):
            continue

        for sentence in SENTENCE_END.split(line):
            words = _content(CITED.sub(" ", sentence)) - asked

            if len(words) < _MIN_STATEMENTS:
                continue

            statements += 1
            backed += bool(sources.found_in(sentence)) or any(
                len(words & said) >= _BACKED_WORDS * len(words) for said in words_of
            )

    return statements >= _MIN_STATEMENTS and backed < _BACKED_SHARE * statements


def uncited_answer_marked(
    question: str, results: list[dict[str, Any]], answer: str, *, today: date | None = None
) -> str:
    """An answer that cites nothing, with its sources added or a word that it has none.

    "What if i would like to run on my hands?" found a rock band and a slang
    word; the model wrote a training plan of its own, and nothing told the
    reader (2026-12-30).
    """
    if not results or not answer.strip():
        return answer

    if CITED.search(answer):
        own = not _SAYS_SO.search(answer) and mostly_own(question, results, answer, today or date.today())
        return f"{MOSTLY_OWN_NOTE}\n\n{answer}" if own else answer

    sources = _Sources(question, results, today or date.today())
    said = {
        int(result["rank"]): [
            _content(sentence) for sentence in re.split(r"(?<=[.!?])\s+|\n+", source_text(result))
        ]
        for result in results
    }
    lines = []
    code = False

    for line in answer.split("\n"):
        if line.lstrip().startswith("```"):
            code = not code

        if not code and line.strip() and not is_heading(line) and not line.lstrip().startswith(("|", "```")):
            parts = SENTENCE_END.split(line)

            for index, part in enumerate(parts):
                rank = _source_of(part, question, sources, said)

                if rank is not None:
                    match = re.fullmatch(r"(.*?)([.!?]?)(\s*)", part, re.DOTALL)
                    parts[index] = "{0} [{3}]{1}{2}".format(*match.groups(), rank)  # type: ignore[union-attr]

            line = " ".join(parts)

        lines.append(line)

    marked = "\n".join(lines)

    if CITED.search(marked) or _SAYS_SO.search(answer):
        return marked

    return f"{UNCITED_NOTE}\n\n{answer}"
