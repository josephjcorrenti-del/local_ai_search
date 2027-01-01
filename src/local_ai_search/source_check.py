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

CITED = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# "... in 1938. [2] It" and "... in 1938.[2] It": the number belongs to 1938.
# Not in "... States. [2] provides context": there it is the next sentence's subject.
CITED_AFTER_STOP = re.compile(r"([.!?])\s*((?:\[\d+(?:\s*,\s*\d+)*\]\s*)+)(?![a-z\s\[])")
# Not after an initial, a list number or a short title: "J. K.", "1. Pecan", "St. Louis".
SENTENCE_END = re.compile(
    r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\b\d\.)(?<!\b\d\d\.)(?<!\b(?:St|Dr|Mr|Ms|Jr|Sr|vs|No)\.)(?<!\bMrs\.)\s+"
)
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
# "2 1/4 cups", "2 and 1/4 cups", "2¼ cups", "11 to 13 minutes".
_FRACTIONS = {
    "\u00bc": "1/4", "\u00bd": "1/2", "\u00be": "3/4", "\u2153": "1/3", "\u2154": "2/3",
    "\u215b": "1/8", "\u215c": "3/8", "\u215d": "5/8", "\u215e": "7/8",
}
_UNITS = {
    "cup": "cup", "tablespoon": "tbsp", "tbsp": "tbsp", "teaspoon": "tsp", "tsp": "tsp",
    "ounce": "oz", "oz": "oz", "pound": "lb", "lb": "lb", "gram": "g", "g": "g", "kilogram": "kg",
    "kg": "kg", "ml": "ml", "milliliter": "ml", "millilitre": "ml", "liter": "l", "litre": "l",
    "stick": "stick", "clove": "clove", "egg": "egg", "minute": "min", "min": "min", "hour": "hour",
    "hr": "hour", "day": "day", "week": "week", "month": "month", "year": "year",
}
_VALUE = r"\d+(?:\s+(?:and\s+)?\d/\d|/\d+|\.\d+)?"
_AMOUNT = re.compile(
    rf"(?<![\w./])({_VALUE})(?:\s*(?:-|\u2013|to|or|and)\s*({_VALUE}))?[\s-]*(?:large\s+|medium\s+|small\s+|scant\s+|heaping\s+)?"
    rf"({'|'.join(sorted(_UNITS, key=len, reverse=True))})s?\b",
    re.IGNORECASE,
)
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


def _value(text: str) -> float:
    whole, _, part = re.sub(r"\band\b", " ", text).strip().rpartition(" ")
    top, _, bottom = part.partition("/")
    return round(float(whole or 0) + float(top) / float(bottom or 1), 3) if bottom != "0" else 0.0


def _amounts(text: str) -> dict[str, set[tuple[float, str]]]:
    """Each amount as written, with its values: {"11 to 13 minutes": {(11, "min"), (13, "min")}}."""
    for sign, fraction in _FRACTIONS.items():
        text = text.replace(sign, f" {fraction}")

    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.replace("\u2044", "/"))
    return {
        " ".join(match.group(0).split()): {
            (_value(value), _UNITS[match.group(3).lower()]) for value in match.group(1, 2) if value
        }
        for match in _AMOUNT.finditer(text)
    }


def claims_get(sentence: str) -> list[tuple[str, str]]:
    """(kind, text) of each quote, name, amount and number, without the citations."""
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
    # Before the numbers: "2 1/4 cups" says more than "2", which any text has.
    found.extend(("amount", amount) for amount in _amounts(rest))

    for sign, fraction in _FRACTIONS.items():
        rest = rest.replace(sign, f" {fraction}")

    rest = _AMOUNT.sub(" ; ", rest)
    # A single digit is found in nearly any text, and says little.
    found.extend(
        ("number", number) for number in sorted(_numbers(rest)) if len(number.replace(".", "")) > 1
    )
    return list(dict.fromkeys(found))


class SourceText:
    """One source, or the question, to look claims up in."""

    def __init__(self, text: str) -> None:
        self.plain = f" {_plain(text)} "
        self.words = set(self.plain.split())
        self.numbers = _numbers(text)
        self.text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
        self.ranges = {frozenset(values) for values in _amounts(text).values() if len(values) == 2}
        self.amounts = {value for values in _amounts(text).values() for value in values}

    def has(self, kind: str, claim: str, *, whole: bool = False) -> bool:
        """Whether it is there; ``whole``: "9-11 hours" not from "9-12" and "11-14"."""
        if kind == "number":
            return claim in self.numbers

        if kind == "amount":
            (values,) = _amounts(claim).values()

            if whole and len(values) == 2:
                low, high = (f"{value:g}" for value, _ in sorted(values))
                # Without its unit: "| 13-18 | 8-10 |".
                bare = rf"(?<![\d.]){re.escape(low)}\s*(?:-|\u2013|to|and|or)\s*{re.escape(high)}(?![\d.])"
                return frozenset(values) in self.ranges or bool(re.search(bare, self.text))

            return values <= self.amounts

        plain = _plain(claim)

        if kind == "quote":
            return f" {plain} " in self.plain

        # "Stephen Sambu" also as "SAMBU, Stephen", "Donald J. Trump" as "Donald Trump".
        return {
            word for word in plain.split() if len(word) > 1 and word not in _SMALL_WORDS
        } <= self.words


def source_text(result: dict[str, Any]) -> str:
    parts = [str(result.get("title") or ""), str(result.get("snippet") or "")]

    try:
        day = date.fromisoformat(str(result.get("published") or ""))
        parts.append(f"{day:%B} {day.day}, {day.year}")
    except ValueError:
        pass

    return "\n".join(parts)


def question_text(question: str, today: date) -> str:
    """What the model was told besides the sources: its prompt has the date."""
    return f"{question}\n{today:%B} {today.day}, {today.year}"


def is_heading(line: str) -> bool:
    text = line.strip()
    return text.startswith("#") or (
        not CITED.search(text) and (text.rstrip("*").endswith(":") or bool(re.fullmatch(r"\*\*[^*]+\*\*", text)))
    )


def _sentences(answer: str) -> list[str]:
    found = []
    code = False
    answer = answer.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")

    for line in answer.split("\n"):
        if line.lstrip().startswith("```"):
            code = not code
            continue

        if code or not line.strip() or is_heading(line):
            continue

        line = re.sub(r"^\s*(?:[-*\u2022]\s+|\d{1,3}[.)]\s+)", "", line).replace("**", "")
        line = re.sub(r"https?://\S+", " ", line)
        found.extend(SENTENCE_END.split(CITED_AFTER_STOP.sub(r" \2\1 ", line)))

    return [sentence for sentence in found if sentence.strip()]


_INGREDIENTS_HEAD = re.compile(r"^\W*(?:the\s+)?ingredients\b|\byou(?:'ll| will) need\b.*:$", re.IGNORECASE)
_STEPS_HEAD = re.compile(r"^\W*(?:the\s+)?(?:instructions|directions|steps|method|preparation)\b", re.IGNORECASE)
# What recipes are mostly made of, and what the model left out of one.
_FOODS = re.compile(
    r"\b(butter|sugar|salt|flour|eggs?|milk|cream|oil|vanilla|yeast|baking (?:soda|powder)|honey|cheese|"
    r"garlic|onions?|broth|stock|wine|vinegar|cornstarch|cinnamon|chocolate|rice|pasta|tomato(?:es)?|"
    r"chicken|beef|pork|fish|lemon)\b",
    re.IGNORECASE,
)


def missing_ingredients(answer: str) -> list[str]:
    """Foods in the steps of a recipe that its list of ingredients lacks."""
    listed: list[str] = []
    steps: list[str] = []
    part: list[str] | None = None

    for line in answer.split("\n"):
        if _INGREDIENTS_HEAD.search(line.strip()):
            part = listed
        elif part is not None and _STEPS_HEAD.search(line):
            part = steps
        elif part is not None:
            part.append(line)

    def foods(lines: list[str]) -> list[str]:
        names = (match.lower() for match in _FOODS.findall("\n".join(lines)))
        return list(dict.fromkeys(re.sub(r"(?<=egg|ion)s$|(?<=tomato)es$", "", name) for name in names))

    have = set(foods(listed))
    return [food for food in foods(steps) if food not in have] if have else []


def source_check(
    question: str, results: list[dict[str, Any]], answer: str, *, today: date | None = None
) -> dict[str, Any]:
    """What the answer says that its sources do not.

    ``claims`` counts the names, quotes and numbers that the question did not
    bring up. Of those, ``unsupported`` are in no source, ``wrong_source``
    are only in a source other than the cited one, ``uncited`` have no
    source number in their sentence. ``cites_nothing`` is true for an answer
    that was given sources and names none, ``missing`` lists what a recipe's
    steps use and its ingredients lack.
    """
    today = today or date.today()
    given = SourceText(question_text(question, today))
    sources = {int(result["rank"]): SourceText(source_text(result)) for result in results}
    claims = uncited = 0
    unsupported: list[str] = []
    wrong_source: list[dict[str, Any]] = []

    for sentence in _sentences(answer):
        cited = [int(rank) for group in CITED.findall(sentence) for rank in re.findall(r"\d+", group)]

        for kind, claim in claims_get(CITED.sub(" ", sentence)):
            if given.has(kind, claim):
                continue

            claims += 1
            uncited += not cited
            found_in = [rank for rank, text in sources.items() if text.has(kind, claim)]

            whole = [rank for rank in found_in if sources[rank].has(kind, claim, whole=True)]
            found_in = whole or found_in

            if not found_in:
                unsupported.append(claim)
            elif cited and not set(cited) & set(found_in):
                wrong_source.append({"claim": claim, "cited": cited, "found_in": found_in})

    return {
        "claims": claims,
        "unsupported": list(dict.fromkeys(unsupported)),
        "wrong_source": wrong_source,
        "uncited": uncited,
        "cites_nothing": bool(results) and not CITED.search(answer),
        "missing": missing_ingredients(answer),
    }
