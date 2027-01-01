"""Statements that someone or something is the only one, or the first.

"Any vp and president twice?": source [1] calls Nixon the only president
elected twice as vice president and as president. The model wrote that he "is
the only person who has been both Vice President and President", which fifteen
people have been (2027-01-01). No name or number in it was wrong, so nothing
noticed.

Such a statement is as good as its conditions. It stays when a source says "only"
or "first" of the same, with nothing left out; otherwise it goes, or the
source's own sentence takes its place.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from local_ai_search.source_check import CITED, CITED_AFTER_STOP, SENTENCE_END, claims_get, is_heading
from local_ai_search.source_figures import source_pieces
from local_search.query_relevance import IGNORED_WORDS, text_words, word_normalize

# "The first step", "in the first month", "the first source" count or point, and
# claim nothing about the rest of the world.
_COUNTED = (
    r"step|time|thing|part|half|line|number|digit|column|row|word|letter|sentence|paragraph|source|result|"
    r"page|article|option|method|rule|item|example|one|place|lady|name|edition|episode|season|chapter|book|"
    r"act|packet|match|matching|non-null|argument|set|few|several|couple|two|three|four|five|six|ten|"
    r"second|minute|hour|day|week|month|year|quarter|century|decade|\d[\w.-]*"
)
_ONLY = re.compile(
    r"\b(?:is|are|was|were|be|been|being|became|become|becomes|becoming|remains?|remained|makes?|made|making|as|"
    r"him|her|it|them|this)\s+(?:still\s+|also\s+)?(?:the|his|her|its|their)\s+(?:only|sole)\s+(?P<rest>.+)",
    re.IGNORECASE,
)
_FIRST = re.compile(
    r"\b(?:is|are|was|were|be|been|being|became|become|becomes|becoming|remains?|remained|makes?|made|making|as|"
    rf"him|her|it|them)\s+(?:also\s+)?the\s+(?:very\s+)?first\s+(?!(?:{_COUNTED})s?\b)(?P<rest>.+)",
    re.IGNORECASE,
)
_SAID_ONLY = re.compile(r"\b(?:only|sole|no other|unique)\b", re.IGNORECASE)
_SAID_FIRST = re.compile(r"\b(?:first|1st|earliest|inaugural)\b", re.IGNORECASE)
_PEOPLE = frozenset("person individual man woman one someone somebody people human figure history".split())


class Record(NamedTuple):
    said: re.Pattern[str]  # how a source says the same
    scope: set[str]  # of what it is the only or the first


def _words(text: str) -> set[str]:
    return {
        word_normalize(word)
        for word in text_words(re.sub(r"\bU\.S\.(?:A\.)?|\bUSA?\b|\bAmericans?\b", "United States", text))
        if word not in IGNORED_WORDS and word not in _PEOPLE and len(word) > 1
    }


def record_get(sentence: str) -> Record | None:
    text = CITED.sub(" ", sentence)

    for pattern, said in ((_ONLY, _SAID_ONLY), (_FIRST, _SAID_FIRST)):
        match = pattern.search(text)

        if match is not None:
            return Record(said, _words(re.split(r",\s|[;:(]", match["rest"])[0]))

    return None


# Without one of these the statement says more: "elected twice", "the first sitting ...".
_CONDITIONS = frozenset(
    "twice thrice consecutive consecutively sitting living surviving current modern official officially known "
    "independent professional amateur united female male black".split()
)
_SHARED = 0.6
_DROPPED = 0.4
_CLAUSE = re.compile(r"[;:]|,\s+(?:but|and|which|who|while|although|though)\b|\s[\u2013\u2014-]\s")
_DENIED = re.compile(r"\b(?:no|not|never|nobody|cannot)\b|n['\u2019]t\b", re.IGNORECASE)


_CAPITAL = re.compile(r"(?<![.!?] )(?<!^)\b[A-Z][a-z][\w'-]*")


def _of_another(sentence: str, piece: str, said_at: int, title: str) -> bool:
    """True when the piece says it of someone else by name.

    "John Adams served as the first vice president to become president after the
    death of his predecessor": the source has that of John Tyler (2027-01-01).
    """
    record = _ONLY.search(sentence) or _FIRST.search(sentence)
    before = CITED.sub(" ", sentence[: record.start()] if record else sentence)
    names = [name.split()[-1].lower() for kind, name in claims_get(before) if kind == "name"]
    there = set(text_words(f"{title} {piece}"))
    return bool(
        names
        and not there.intersection(names)
        # "He was the first ...": the piece does not say who.
        and (_CAPITAL.search(piece[:said_at]) or "|" in piece[:said_at])
    )


def _backed(record: Record, sentence: str, piece: str, title: str) -> bool:
    """True when the piece says it of the same, and under no more conditions."""
    match = record.said.search(piece)

    # "The first president since McKinley to ..." is the only one since him.
    if match is None and " since " in sentence and " since " in piece:
        match = _SAID_FIRST.search(piece)

    if match is None:
        return False

    if _of_another(sentence, piece, match.start(), title):
        return False

    has = _words(piece)
    # "Hold the men's and women's World Cups" is found in more words than it has.
    if len(record.scope & has) < _SHARED * len(record.scope):
        return False

    own = _words(_CLAUSE.split(piece[match.end() :])[0])
    dropped = own - _words(CITED.sub(" ", sentence))
    return not dropped & _CONDITIONS and len(dropped) <= _DROPPED * len(own)


def record_unbacked(question: str, results: list[dict[str, Any]], sentence: str) -> bool:
    """True for "the only ..." or "the first ..." that no source says like that.

    Not when the question asks for the first or only one: then it is the answer,
    and sources say it in many ways. Nor when the sentence denies something.
    """
    record = record_get(sentence)

    if (
        record is None
        or not record.scope
        or record.said.search(question)
        or _DENIED.search(sentence[: sentence.lower().find(" only ")] if " only " in sentence else sentence)
    ):
        return False

    return not any(
        _backed(record, sentence, piece, str(result.get("title") or ""))
        for result in results
        for piece in source_pieces(str(result.get("snippet") or ""))
    )


_ITEM = re.compile(r"^(\s*(?:[-*\u2022]\s+|\d{1,3}[.)]\s+)?)(.*)$", re.DOTALL)
# ", making him the only person to ...": the rest of the sentence can stay.
_TAIL = re.compile(
    r",\s+(?:(?:thus|thereby|and|which)\s+)?(?:making|makes|made|becoming|became|being|is|was|remaining|as)\b[^,]*$",
    re.IGNORECASE,
)
_END = re.compile(r"(?P<cited>(?:\s*\[\d+(?:\s*,\s*\d+)*\])*)\s*(?P<stop>[.!?]?)\s*$")
_QUOTE_CHARS = 300


NOT_SAID = "(none of the pages I found says so)"
_NO_PERSON = frozenset("president presidents vice united states office house senate congress union war world cup".split())
# The next sentence is about whoever the one before it named.
_HE = re.compile(r"^((?:\[\d+(?:\s*,\s*\d+)*\]\s*)*)(He|She|His|Her)\b(?!self)")
_REFERS = re.compile(r"^(?:\[\d+(?:\s*,\s*\d+)*\]\s*)*(?:He|She|His|Her|It|Its|They|Their|This|That|These|Those)\b")


def _name_in(text: str) -> str | None:
    """The last full name in it, of what may be a person."""
    names = [
        name
        for kind, name in claims_get(CITED.sub(" ", text))
        if kind == "name" and not _NO_PERSON & set(text_words(name))
    ]
    return names[-1] if names else None


def _subject(sentence: str) -> str | None:
    """The name that the claim is made of in the sentence itself."""
    record = _ONLY.search(sentence) or _FIRST.search(sentence)
    return _name_in(sentence[: record.start()]) if record else None


def _source_sentence(record: Record, results: list[dict[str, Any]], about: str | None) -> str | None:
    """What a source says of the same as the only or the first, as a quote.

    Only of ``about``: a quote on John Tyler in place of a sentence on George Bush
    made the next one, "He presided over ...", a false one (2027-01-01).
    """
    best: tuple[int, int, str] | None = None
    last_name = about.split()[-1].lower() if about else None

    for result in results:
        for piece in source_pieces(str(result.get("snippet") or "")):
            text = re.sub(r"\*\*|^[#\s>*-]+", "", piece).strip()
            shared = len(record.scope & _words(text))
            named = last_name is None or last_name in text_words(text)
            said = record.said.search(text)

            if said is None or not named and (
                last_name not in text_words(str(result.get("title") or "")) or _CAPITAL.search(text[: said.start()])
            ):
                continue

            if (
                shared >= max(2, _SHARED * len(record.scope))
                and len(text) <= _QUOTE_CHARS
                and re.match(r"[A-Z0-9\u201c\"]", text)
                and text.endswith((".", "!"))
                and "|" not in text
                and (best is None or shared > best[0])
            ):
                best = (shared, int(result["rank"]), CITED.sub("", text).strip(' "\u201c\u201d'))

    if best is None:
        return None

    unnamed = about and last_name not in text_words(best[2])
    return f'According to [{best[1]}]{f", about {about}" if unnamed else ""}: "{best[2]}"'


def _repaired(
    question: str, results: list[dict[str, Any]], sentence: str, answer: str, before: str
) -> str:
    """The sentence without its claim; a source's sentence or nothing in its place.

    ``before`` is the answer up to it: who "he" is.
    """
    end = _END.search(sentence)
    text = sentence[: end.start()] if end else sentence
    tail = _TAIL.search(text)

    if end and tail and record_get(tail.group(0)) and not record_unbacked(question, results, text[: tail.start()]):
        return f"{text[: tail.start()]}{end['cited']}{end['stop'] or '.'}"

    record = record_get(sentence)
    quote = _source_sentence(record, results, _subject(sentence) or _name_in(before)) if record else None
    return quote if quote and quote.split('"')[1] not in answer else ""


def _sentences_repaired(
    question: str, results: list[dict[str, Any]], sentences: list[str], answer: str, before: str
) -> list[str]:
    new: list[str] = []
    gone: str | None = None  # whom a removed sentence was about

    for index, sentence in enumerate(sentences):
        if gone and (he := _HE.match(sentence)):
            own = he[2] in ("His", "Her")
            sentence = f"{he[1]}{gone}{chr(39) + 's' if own else ''}{sentence[he.end():]}"

        gone = None

        if not record_unbacked(question, results, sentence):
            new.append(sentence)
            continue

        fixed = _repaired(question, results, sentence, answer, " ".join([before, *sentences[:index]]))
        following = sentences[index + 1] if index + 1 < len(sentences) else ""

        if not fixed and _REFERS.match(following) and not _REFERS.match(sentence):
            gone = _subject(sentence)

            if gone is None or not _HE.match(following):
                # The next sentence would be about something else.
                gone = None
                end = _END.search(sentence)
                fixed = f"{sentence[: end.start()]} {NOT_SAID}{end['cited']}{end['stop'] or '.'}" if end else sentence

        if fixed:
            new.append(fixed)

    return new


def records_repaired(question: str, results: list[dict[str, Any]], answer: str) -> str:
    """The answer without "the only" and "the first" that no source backs.

    Unchanged when nothing would be left.
    """
    lines = []
    code = False

    for line in answer.split("\n"):
        if line.lstrip().startswith("```"):
            code = not code

        if code or not line.strip() or line.lstrip().startswith(("|", "```", ">")) or is_heading(line):
            lines.append(line)
            continue

        start, body = _ITEM.match(line).groups()  # type: ignore[union-attr]
        sentences = [item.strip() for item in SENTENCE_END.split(CITED_AFTER_STOP.sub(r" \2\1 ", body)) if item.strip()]
        new = _sentences_repaired(question, results, sentences, answer, "\n".join(lines))

        if new == sentences:
            lines.append(line)
        elif any(new):
            lines.append(start + " ".join(item for item in new if item).replace("] .", "]."))

    text = "\n".join(lines).strip()
    return text if any(re.search(r"\w", CITED.sub("", line)) and not is_heading(line) for line in lines) else answer
