"""Whether an answer's names, quotes and numbers are in its sources.

Asked for books of the 21st century, the model was given the introductions
of four lists of books and no list. It named seven titles from memory, two
with the wrong author, and gave a source for each (2026-12-30).

Limits: a name found in the sources can still be used wrongly ("INTP" for
"INTJ"), and general knowledge that no source mentions is reported too. A
clean check means "found in the sources", not "true".
"""

from __future__ import annotations

from datetime import date
import re
from typing import Any
import unicodedata

_CITED = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# "... in 1938. [2] It" and "... in 1938.[2] It": the number belongs to 1938.
_CITED_AFTER_STOP = re.compile(r"([.!?])\s*((?:\[\d+(?:\s*,\s*\d+)*\]\s*)+)")
# Not after an initial, a list number or a short title: "J. K.", "1. Pecan", "St. Louis".
_SENTENCE_END = re.compile(
    r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\b\d\.)(?<!\b\d\d\.)(?<!\b(?:St|Dr|Mr|Ms|Jr|Sr|vs|No)\.)(?<!\bMrs\.)\s+"
)
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_QUOTED = re.compile(r'"([^"]{3,300})"')
_NAME_WORD = r"(?:(?:St|Dr|Mr|Mrs|Ms)\.|(?:[A-Z]\.)+[A-Z]?\b|(?:[A-Z]\.)+|[A-Z][\w'-]+)"
_NAME = re.compile(rf"\b{_NAME_WORD}(?:\s+(?:(?:of|the|and|de|la|van|von|in)\s+){{0,2}}{_NAME_WORD})+")
_SMALL_WORDS = frozenset("of the and de la van von in a an".split())
# A sentence's first word is no part of the name after it: "While Joe Biden".
_OPENERS = frozenset(
    "The A An In On At By For From As If While When Although However Additionally Also According "
    "Both And But Or So Then Since After Before During With Some These Those This That Here His Her "
    "Their Its Yes No Not Only Other Another Author Authors President Source Sources".split()
)


def _plain(text: str) -> str:
    """Lower-case words with single spaces, without accents or thousands commas."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char)).lower()
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.replace("\u2019", "'").replace("'s", ""))
    return " ".join(re.findall(r"\d+\.\d+|[^\W_]+", text))


def _numbers(text: str) -> set[str]:
    """The numbers in it; "47th" and "1980s" count as 47 and 1980."""
    return {match.replace(",", "") for match in _NUMBER.findall(text)}


def _claims(sentence: str) -> list[tuple[str, str]]:
    """(kind, text) of each quote, name and number, without the citations."""
    found: list[tuple[str, str]] = []

    def quote_take(match: re.Match[str]) -> str:
        found.append(("quote", match.group(1).strip(" ,.")))
        return " ; "

    rest = _QUOTED.sub(quote_take, sentence)

    for match in _NAME.finditer(rest):
        words = match.group(0).split()

        while words and (words[0] in _OPENERS or words[0] in _SMALL_WORDS):
            words.pop(0)

        # "Washington D.C. The city ...": the next sentence.
        while words and (words[-1] in _OPENERS or words[-1] in _SMALL_WORDS):
            words.pop()

        if len(words) >= 2:
            found.append(("name", " ".join(words).removesuffix("'s")))

    rest = _NAME.sub(" ; ", rest)
    # A single digit is found in nearly any text, and says little.
    found.extend(
        ("number", number) for number in sorted(_numbers(rest)) if len(number.replace(".", "")) > 1
    )
    return list(dict.fromkeys(found))


class _Text:
    """One source, or the question, to look claims up in."""

    def __init__(self, text: str) -> None:
        self.plain = f" {_plain(text)} "
        self.words = set(self.plain.split())
        self.numbers = _numbers(text)

    def has(self, kind: str, claim: str) -> bool:
        if kind == "number":
            return claim in self.numbers

        plain = _plain(claim)

        if kind == "quote":
            return f" {plain} " in self.plain

        # "Stephen Sambu" also as "SAMBU, Stephen", "Donald J. Trump" as "Donald Trump".
        return {
            word for word in plain.split() if len(word) > 1 and word not in _SMALL_WORDS
        } <= self.words


def _source_text(result: dict[str, Any]) -> str:
    parts = [str(result.get("title") or ""), str(result.get("snippet") or "")]

    try:
        day = date.fromisoformat(str(result.get("published") or ""))
        parts.append(f"{day:%B} {day.day}, {day.year}")
    except ValueError:
        pass

    return "\n".join(parts)


def _is_heading(line: str) -> bool:
    text = line.strip()
    return text.startswith("#") or (
        not _CITED.search(text) and (text.rstrip("*").endswith(":") or bool(re.fullmatch(r"\*\*[^*]+\*\*", text)))
    )


def _sentences(answer: str) -> list[str]:
    found = []
    code = False
    answer = answer.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")

    for line in answer.split("\n"):
        if line.lstrip().startswith("```"):
            code = not code
            continue

        if code or not line.strip() or _is_heading(line):
            continue

        line = re.sub(r"^\s*(?:[-*\u2022]\s+|\d{1,3}[.)]\s+)", "", line).replace("**", "")
        line = re.sub(r"https?://\S+", " ", line)
        found.extend(_SENTENCE_END.split(_CITED_AFTER_STOP.sub(r" \2\1 ", line)))

    return [sentence for sentence in found if sentence.strip()]


def source_check(
    question: str, results: list[dict[str, Any]], answer: str, *, today: date | None = None
) -> dict[str, Any]:
    """What the answer says that its sources do not.

    ``claims`` counts the names, quotes and numbers that the question did not
    bring up. Of those, ``unsupported`` are in no source, ``wrong_source``
    are only in a source other than the cited one, ``uncited`` have no
    source number in their sentence.
    """
    today = today or date.today()
    # The prompt gives the model the date.
    given = _Text(f"{question}\n{today:%B} {today.day}, {today.year}")
    sources = {int(result["rank"]): _Text(_source_text(result)) for result in results}
    claims = uncited = 0
    unsupported: list[str] = []
    wrong_source: list[dict[str, Any]] = []

    for sentence in _sentences(answer):
        cited = [int(rank) for group in _CITED.findall(sentence) for rank in re.findall(r"\d+", group)]

        for kind, claim in _claims(_CITED.sub(" ", sentence)):
            if given.has(kind, claim):
                continue

            claims += 1
            uncited += not cited
            found_in = [rank for rank, text in sources.items() if text.has(kind, claim)]

            if not found_in:
                unsupported.append(claim)
            elif cited and not set(cited) & set(found_in):
                wrong_source.append({"claim": claim, "cited": cited, "found_in": found_in})

    return {
        "claims": claims,
        "unsupported": list(dict.fromkeys(unsupported)),
        "wrong_source": wrong_source,
        "uncited": uncited,
    }
