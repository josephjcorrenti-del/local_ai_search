"""A question whose answer is a figure: one sentence, and the sources' own words.

"How much do engineers make in the US?" got figures that were in the sources,
said of the wrong thing: a median of engineers that "includes all occupations"
(2026-12-30). Code can find a number in a source, not what the model says
about it. So the model writes one sentence and the sources say the rest.

Any doubt about what is asked for, or no sentence of a source that has it, and
the question is answered as others are.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from local_ai_search.last_sources import answering_passages
from local_ai_search.safety import is_hazard
from local_ai_search.source_check import CITED, SENTENCE_END, SourceText, claims_get
from local_ai_search.source_figures import source_pieces, temperature_text
from local_search.query_relevance import IGNORED_WORDS, text_words, word_normalize

_WORDS = "two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_DIGITS = {word: str(number) for number, word in enumerate(_WORDS.split("|"), start=2)}
_SCALE = r"(?:\s+(?:hundred|thousand|million|billion|trillion))?"
_NUMBER = r"(?<![\w.,/$\u00a3\u20ac])\d[\d,]*(?:\.\d+)?"
_COUNT = rf"(?:{_NUMBER}{_SCALE}(?![\w%/]|[.,:]\d|\s*(?:percent|%))|\b(?:{_WORDS})\b)"
_MONEY = r"[$\u00a3\u20ac]\s?\d[\d,]*(?:\.\d+)?(?:\s?[KMkm]\b)?(?:\s+(?:million|billion|trillion))?"
_TIME = r"(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?|decades?|centur(?:y|ies))"
_DURATION = rf"\b(?:\d[\d,]*(?:\.\d+)?|{_WORDS}|one)[\s-]+{_TIME}\b"
_LENGTH = (
    rf"\b(?:\d[\d,]*(?:\.\d+)?|{_WORDS})[\s-]*"
    r"(?:mm|cm|m|km|metres?|meters?|kilomet\w+|feet|foot|ft|inch(?:es)?|miles?)\b(?!\s*(?:per\b|an hour|/))"
)
# Not "the 4-minute mile", nor how long the record stood.
_SPEED = (
    r"\b\d{1,2}:\d\d(?:\.\d+)?\b|\d\s*(?:mph|km/h|kph|miles per hour|knots)\b"
    r"|\b\d+ minutes?(?:,| and)?(?: and)? \d+(?:\.\d+)? seconds\b"
)
# Not "8 \u00b0C less than the brew temperature".
_DEGREES = (
    r"\d\s*(?:\u00b0|\u00ba|degrees?\b)(?!\s*(?:[FC]\b)?\s*(?:less|more|lower|higher|cooler|warmer|colder|hotter)\b)"
    r"\s*(?:[FC]\b|fahrenheit|celsius)?"
)
_WEIGHT = r"\d\s*(?:g|grams?|kg|kilograms?|lbs?|pounds?|oz|ounces?|tons?|tonnes?)\b"


class Kind(NamedTuple):
    figure: re.Pattern[str]
    about: re.Pattern[str] | None = None  # what the sentence must say it is
    rows: bool = True  # a table of them is worth quoting
    share: bool = False  # of whom, and of what, must be in the sentence itself

    @property
    def changes(self) -> bool:
        """Shares, prices, pay and populations: the newest figure is the one to give."""
        return self.share or bool(self.about and re.search(self.about, "price salary population"))


_SHARE = re.compile(
    r"\bwhat(?:'s| is| was| are)?(?: the)? (?:approximate |average |total )?(?:percent(?:age)?|share|proportion) of\b",
    re.IGNORECASE,
)
# "Half" and "one in five" are left out: they are also said of other things.
_PERCENT = re.compile(r"(?<![\d.,])\d[\d,]*(?:\.\d+)?\s*(?:%|percent\b|per cent\b)", re.IGNORECASE)
_SHARE_KIND = Kind(_PERCENT, rows=False, share=True)

# How the question asks, and what its answer looks like. "Almost 700 km away"
# is in a sentence on Mount Everest, and no answer to how tall it is.
_KINDS = tuple(
    (re.compile(asked, re.IGNORECASE), Kind(
        re.compile(answer, re.IGNORECASE), re.compile(about, re.IGNORECASE) if about else None, rows
    ))
    for asked, answer, about, rows in (
        (r"\bhow many (?:hours|minutes|days|weeks|months|years)\b", _DURATION, None, True),
        (r"\bhow many\b", _COUNT, None, True),
        (r"\bhow much (?:sleep|time|rest)\b", _DURATION, None, True),
        (r"\bhow much (?:do|does|did|is|are|would|will|can)\b.*\bweigh\b|\bhow heavy\b", _WEIGHT,
         r"\bweigh|\bheav", True),
        (r"\bhow much (?:do|does|did|is|are|would|will|can)\b.*\b(?:make|earn|paid)\b"
         r"|\bwhat(?:'s| is| are)\b.*\b(?:salary|salaries)\b", _MONEY,
         r"\b(?:salar|wage|earn|paid\b|pay\b|make)", True),
        (r"\bhow much (?:do|does|did|is|are|would|will|can)\b.*\b(?:cost|worth)\b"
         r"|\bwhat(?:'s| is| are)\b.*\b(?:price|cost)\b", _MONEY, r"\b(?:pric|cost|worth|trad)", True),
        (r"\bhow (?:tall|high)\b", _LENGTH,
         r"\b(?:tall(?:est)?|high(?:er|est)?|height|elevation|vertical(?:ly)?|straight up)\b", True),
        (r"\bhow far\b", _LENGTH, r"\b(?:distance|far|away|apart)\b|\bfrom\b.*\bto\b", False),
        (r"\bhow long (?:is|are|was) the\b", _LENGTH, r"\b(?:long|length|stretch\w*|span\w*)\b", False),
        (r"\bhow (?:deep|wide)\b", _LENGTH, r"\b(?:deep(?:est)?|depth|wide(?:st)?|width|across)\b", False),
        (r"\bhow long (?:did|does|do|will|has|can)\b", _DURATION, None, True),
        (r"\bhow fast\b", _SPEED, None, False),
        (r"\bhow (?:hot|cold)\b|\bwhat(?:'s| is)\b.*\b(?:temperature|(?:boiling|melting|freezing) point)\b",
         _DEGREES, r"\b(?:temperature|boil|melt|freez)", True),
        (r"\bwhat(?:'s| is)\b.*\bpopulation\b", r"\b\d{1,3}(?:,\d{3})+\b|\d\s+(?:million|billion)\b",
         r"\bpopulation\b", False),
    )
)
# More than a figure is asked for, or whose figure it is.
_MORE = re.compile(r"\b(?:and|or) (?:why|how|what|who|which|when|where)\b|\bwhy\b", re.IGNORECASE)
# "How many hours did I sleep": no page can tell. "How much sleep do I need" one can.
_OWN = re.compile(r"\bmy\b|\b(?:did|have|had|am|was) i\b", re.IGNORECASE)
_ASKING = frozenset(
    "how much many long tall high far deep wide fast heavy hot cold what does did was were are will would can has "
    "there out have get make earn cost take need someone people somebody person us today now ever the run "
    "optimal ideal best right percent percentage share proportion approximate average total".split()
)
_USUAL = re.compile(
    r"\b(?:average|median|mean|most|typical(?:ly)?|usual(?:ly)?|generally|approximately|about|around|"
    r"total|exactly|recommend\w*|estimated?|officially|there (?:are|were|is))\b",
    re.IGNORECASE,
)
_STARTS = re.compile(r"[\"\u201c(]?[A-Z0-9$\u00a3\u20ac]")
_PIECE_CHARS = 320
MAX_QUOTES = 4
_MAX_ROWS = 10
_NAME_CHARS = 60
_FAR_WORSE = 1.5
_MANY = 4
# A sentence as direct goes before a table.
_ROWS_SCORE = 1.9


class Quote(NamedTuple):
    rank: int
    text: str
    rows: tuple[str, ...] = ()  # of a table, instead of a sentence


def answer_kind(question: str) -> Kind | None:
    """What the answer must have in it, or None when no figure is asked for."""
    # One with a temperature asks what it does; safety has its own rules.
    if _MORE.search(question) or _OWN.search(question) or is_hazard(question) or temperature_text(question):
        return None

    if _SHARE.search(question):
        return _SHARE_KIND

    return next((kind for asked, kind in _KINDS if asked.search(question)), None)


def _stems(text: str) -> set[str]:
    return {word_normalize(word) for word in text_words(text)}


def _has(word: str, words: set[str]) -> bool:
    return word in words or (len(word) > 4 and any(other.startswith(word) for other in words))


_HOW_MANY = re.compile(
    r"\bhow many (?P<what>.+?)(?:\s+(?:is|are|was|were|do|does|did|has|have|had|can|could|will|would|in|on|of|"
    r"there|exist|get|got|won|made|came|went)\b|[?(]|$)",
    re.IGNORECASE,
)
_HOW_LONG = re.compile(r"\bhow long (?:did|does|do|will|has|can)\b", re.IGNORECASE)
# A wider area than the one asked about.
_WIDER = re.compile(r"\b(?:metro(?:politan)?|combined|statistical area|county|region)\b", re.IGNORECASE)


def _counts(piece: str, thing: str) -> bool:
    """True for "5 million Iron Crosses", not for "5 million men got Iron Crosses"."""
    names = [word_normalize(word) for word in text_words(thing) if word not in IGNORED_WORDS]

    return bool(names) and any(
        not re.fullmatch(r"1\d{3}|20\d\d", match.group(0))
        and set(names) <= _stems(" ".join(piece[match.end() :].split()[: len(names) + 2]))
        for match in re.finditer(_COUNT, piece, re.IGNORECASE)
    )


_SHARE_OF = re.compile(
    r"\bof (?P<whole>.+?)(?:\s+(?P<verb>is|are|was|were|do|does|did|have|has|had|can|will)\s+(?P<rest>.+?))?\W*$",
    re.IGNORECASE,
)
_CLAUSE_END = re.compile(r"(?<!\d),|[,;:()\u2013\u2014](?=\s)")


def _topic(text: str) -> set[str]:
    return {
        word_normalize(word)
        for word in text_words(_initials(text))
        if len(word) > 1 and word not in IGNORED_WORDS and word not in _ASKING
    }


def _has_form(word: str, words: set[str]) -> bool:
    """Like ``_has``, for a verb in any form: owned, own, owning."""
    base = re.sub(r"(?:ed|ing)$", "", word)
    base = base if len(base) >= 3 else word[:3]
    return any(other.startswith(base) for other in words)


def _share_said(piece: str, question: str) -> bool:
    """True when a percentage in it is of the whole asked about, and of whose part.

    Asked what percent of property boomers own: not "51.7% of the nation's
    wealth", nor for millennials "boomers own 41% of property, double that of
    millennials".
    """
    asked = _SHARE_OF.search(question[_SHARE.search(question).end() - 3 :])

    if asked is None:
        return False

    whole, rest = _topic(asked["whole"]), asked["rest"] or ""

    if asked["verb"] and asked["verb"].lower() in ("do", "does", "did"):
        part = _topic(" ".join(rest.split()[:-1]))  # without "own"
    elif re.search(r"\bby\b", rest):
        part = _topic(rest.rsplit("by", 1)[1])
    elif rest:
        part = _topic(rest)
    else:
        # "of americans own a home": no word tells where the whole ends.
        first = next((word for word in asked["whole"].split() if _topic(word)), "")
        part, whole = whole - _topic(first), _topic(first)

    if not whole or not part:
        return False

    subject = _stems(" ".join(re.split(r"\s[\u2013\u2014-]\s", piece)[-1].split()[:4]))

    for clause in _CLAUSE_END.split(piece):
        for match in _PERCENT.finditer(clause):
            of = re.match(r"\s+of\s+((?:\S+\s*){1,7})", clause[match.end() :])
            words = _stems(_initials(of[1])) if of else set()

            if all(_has(word, words) for word in whole) and (
                all(_has(word, _stems(_initials(clause))) for word in part)
                or all(_has(word, subject) for word in part)
            ):
                return True

    return False


def _said_together(piece: str, question: str, many: re.Match[str]) -> bool:
    """True for "43 of 46 presidents have had pets", for how many "had pets".

    Not for "how many legs does a cat have", nor in "two presidents had pet alligators".
    """
    rest = re.match(r"\s+(?:had|have|has|got|won|made)\s+(.+?)\W*$", question[many.end("what") :], re.IGNORECASE)

    if rest is None:
        return False

    thing = r"\W+".join(re.escape(word) for word in text_words(many["what"]))
    return bool(re.search(rf"\b{thing}(?:\W+\w+){{1,3}}?\W+{re.escape(rest[1])}\b", piece, re.IGNORECASE))


def _clean(piece: str) -> str:
    piece = re.sub(r"\\?\[\\?\[?\d*\\?\]?\\?\]\(\)|\[(?:citation needed|\d+)\]|\*\*", "", piece)
    # Where a news report was written: "WASHINGTON \u2014 Baby boomers ...".
    piece = re.sub(r"^[A-Z]{4,}(?: [A-Z]{3,})*(?:, [A-Z][\w.]*)? (?:\u2014|\u2013|--?) (?=[A-Z])", "", piece)
    # Headings run into the text: "Pay The median annual wage", "... make? $93K".
    piece = re.split(r"\[\.\.\.\]\s*(?=\S)|#+ |(?<=[a-z]) (?=The [a-z])|\?\s+", piece)[-1]
    return re.sub(r"\s*\[?\.\.\.\]?\s*$", "", piece).strip(" ,").lstrip("-#*\u2022 ").strip()


def _figures(text: str, kind: re.Pattern[str]) -> frozenset[str]:
    """Each as one word, so "four" is "4" and "3 minutes and 59 seconds" the same without "and"."""
    return frozenset(
        re.sub(
            r"[\s,]|\band\b",
            "",
            re.sub(rf"\b(?:{_WORDS})\b", lambda word: _DIGITS[word.group(0)], match.group(0).lower()),
        )
        for match in kind.finditer(text)
    )


def _rows(text: str, kind: re.Pattern[str], counted: str) -> tuple[str, ...]:
    """The rows of the first table with such a figure in each.

    For a count, only of a table with the thing counted as a column's name.
    """
    rows: list[str] = []
    header: set[str] = set()

    for part in re.split(r"\n+|\|\s+(?=\|)", text):
        cells = [cell.strip(" *") for cell in part.strip().strip("|").split("|")]

        if len(cells) >= 2 and kind.search(" | ".join(cells[1:])) and cells[0]:
            if counted and not _stems(counted) <= header:
                continue

            # Text before the table can run into its first cell.
            name = cells[0] if len(cells[0]) <= _NAME_CHARS else re.split(r"[.:!?]\s+", cells[0])[-1]
            rows.append(f"{name}: {', '.join(cell for cell in cells[1:] if re.search(r'\w', cell))}")
        elif rows and re.search(r"\w", part):
            break
        elif len(cells) >= 2 and re.search(r"\w", part):
            header = _stems(" ".join(cells[1:]))

    return tuple(rows[:_MAX_ROWS]) if len(rows) > 1 else ()


def figure_quotes(question: str, results: list[dict[str, Any]]) -> list[Quote]:
    """The sources' sentences with the figure asked for, the most direct first."""
    kind = answer_kind(question)

    if kind is None:
        return []

    if _HOW_LONG.search(question):
        # "How long did that record stand?": a sentence need not say "stand".
        return [
            Quote(rank, _clean(piece))
            for rank, piece in answering_passages(question, results)
            if _STARTS.match(piece)
        ]

    many = _HOW_MANY.search(question)
    counted = many["what"] if many and kind.figure.pattern == _COUNT else ""
    topic = _topic(question)

    if not topic:
        return []

    best: list[tuple[float, list[tuple[Quote, frozenset[str]]]]] = []

    for result in results:
        text = str(result.get("snippet") or "")
        title = _stems(_initials(str(result.get("title") or "")))
        rank = int(result["rank"])
        found: list[tuple[float, str]] = []

        for piece in source_pieces(text):
            whole_question = piece.rstrip().endswith("?")
            piece = _clean(piece)
            words = _stems(_initials(piece))
            here = sum(_has(word, words) for word in topic)

            if (
                not here
                or whole_question
                # "$4.On top of that, 00": the page's text is damaged.
                or re.search(r"\d\.[A-Z][a-z]", piece)
                # The end of a sentence that began elsewhere.
                or not _STARTS.match(piece)
                or "|" in piece
                or len(piece) > _PIECE_CHARS
                or not kind.figure.search(piece)
                or (kind.about and not kind.about.search(piece))
                or (counted and not _counts(piece, counted))
                or (kind.share and not _share_said(piece, question))
                # "The Silent Generation owned 65 percent", on a page about boomers.
                or not all(
                    _has_form(word, words) if kind.share else _has(word, words | title) for word in topic
                )
            ):
                continue

            found.append((
                2 * here / len(topic)
                + bool(_USUAL.search(piece))
                + 1.5 * bool(counted and _said_together(piece, question, many))
                # Cut off by the excerpt, or a heading.
                - 0.5 * (not re.search(r"[.!)\"\u201d]$", piece))
                # One with many figures lists parts.
                - (len(kind.figure.findall(piece)) > _MANY)
                - 2 * (bool(_WIDER.search(piece)) and not _WIDER.search(question)),
                piece,
            ))

        quotes = []
        score = 0.0

        if found:
            score, piece = max(found, key=lambda item: item[0])
            quotes.append((Quote(rank, piece), _figures(piece, kind.figure)))

        rows = _rows(text, kind.figure, counted) if kind.rows and all(_has(word, title) for word in topic) else ()

        if rows:
            score = max(score, _ROWS_SCORE)
            quotes.append((Quote(rank, "", rows), _figures(" ; ".join(rows), kind.figure)))

        if quotes:
            best.append((score, quotes))

    if not best:
        return []

    # Of those as direct, the newest for what changes, then the shortest.
    best.sort(key=lambda item: (-item[0], -_year(item[1][0][0].text) if kind.changes else 0, len(item[1][0][0].text)))
    chosen: list[Quote] = []
    said: set[str] = set()

    for score, quotes in best:
        if score < best[0][0] - _FAR_WORSE or score <= 0:
            continue

        for quote, figures in quotes:
            # One with nothing new is left out; a source that differs is not.
            if len(chosen) < MAX_QUOTES and not figures <= said:
                said |= figures
                chosen.append(quote)

    return chosen


def evidence_quotes(question: str, evidence: dict[str, Any]) -> list[Quote]:
    """The quotes to answer from; for a follow-up, those of the last answer's sources."""
    passages = evidence.get("passages")

    if passages:
        # As they are: "..." tells that the page goes on.
        return [Quote(int(rank), text) for rank, text in passages]

    return figure_quotes(question, evidence.get("results") or [])


def _year(text: str) -> int:
    return max((int(year) for year in re.findall(r"\b20\d\d\b", text)), default=0)


def _initials(text: str) -> str:
    return re.sub(r"\b(?:[A-Z]\.){2,}", lambda match: match.group(0).replace(".", ""), text)


def figure_prompt(question: str, quotes: list[Quote]) -> str:
    """The most direct sentence alone.

    Given all of them, the model joined two that count different things: "33 of
    45 presidents had pets", said of dogs. With the whole sources it also reads
    for ten seconds longer.
    """
    return "\n".join(
        [
            f'A web page says: "{_text(quotes[0])}"',
            "",
            "Answer the question from it in one short, full sentence. Say what the figure is of and as of "
            "when, if the page tells. Do not calculate, and add nothing that it does not say. Do not mention "
            "the page.",
            "",
            f"Question: {question}",
        ]
    )


def _text(quote: Quote) -> str:
    return quote.text or "; ".join(quote.rows)


def _numbers(text: str) -> set[str]:
    return {
        _DIGITS.get(match.lower(), match.replace(",", ""))
        for match in re.findall(rf"\d[\d,]*(?:\.\d+)?|\b(?:{_WORDS})\b", text, re.IGNORECASE)
    }


def figure_answered(question: str, quotes: list[Quote], written: str) -> str:
    """The model's sentence, if its quote has all its figures and names, and the quotes."""
    first = quotes[0]
    sentence = SENTENCE_END.split(CITED.sub("", written).replace("**", "").strip())[0].strip()
    given = SourceText(f"{_text(first)}\n{question}")
    figures = _numbers(sentence)
    backed = (
        "\n" not in sentence
        and bool(figures)
        and figures <= _numbers(f"{_text(first)} {question}")
        and all(given.has(kind, claim) for kind, claim in claims_get(sentence) if kind != "number")
    )
    lines = [f"{sentence.rstrip(' .!')} [{first.rank}].", ""] if backed else []
    figures_of = [_numbers(_text(quote)) for quote in quotes if not quote.rows]
    differ = len(figures_of) > 1 and not set.intersection(*figures_of)
    lines += [
        "The sources differ, or do not all count the same:" if differ else "What the sources say:",
        "",
    ]

    for quote in quotes:
        if quote.rows:
            lines += [f"- By group [{quote.rank}]:", *(f"  - {row}" for row in quote.rows)]
        else:
            lines.append(f'- "{quote.text}" [{quote.rank}]')

    return "\n".join(lines)
