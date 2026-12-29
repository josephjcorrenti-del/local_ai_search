"""Never call something safe that no source calls safe.

Told 136 F could burn skin, the user said "So i don't need genetic
modifications to protect me", and the 3B chat model agreed: "it is generally
safe for skin exposure". Its sources gave 5 seconds at 140 F for a
third-degree burn (2026-12-29). With the sources in the prompt and a rule
against it, it still said so in 3 of 3 replies, so code decides.
"""

from __future__ import annotations

import re
from typing import Any

from local_ai_search.source_figures import (
    closest_figures,
    figure_lines,
    temperature_text,
    temperature_value,
)

_HAZARD = re.compile(
    r"\b(?:burn(?:s|ing)?\b(?! (?:calories|fat|man))|scald|poison|toxi[cn]|venom|overdos|dos(?:e|es|age)\b|lethal|deadly|fatal|"
    r"danger|harmful|hurt|injur|electrocut|suffocat|chok(?:e|ing)|carbon monoxide|radiation|"
    r"allerg|safe\b|safely|safety|unsafe|expired?\b|spoil|kill (?:me|you|him|her|us|my))\w*",
    re.IGNORECASE,
)
# Checked on 1,900 saved answers: 47 such sentences, all on questions whose
# sources do say "safe".
_CALLED_SAFE = re.compile(
    r"(?<!to )\b(?:is|are|be|it's|that's|considered|generally|perfectly|completely|totally|"
    r"relatively|quite|usually) (?:\w+ ){0,2}(?:safe|harmless)\b"
    r"|\b(?:no|not a|without) (?:\w+ )?(?:risk|danger|harm)\b"
    # "does not exceed a point where it would burn your skin"
    r"|\b(?:won't|will not|would not|wouldn't|doesn't|does not|should not|shouldn't|unlikely to)\b"
    r"(?! only| mean)[^.;:!?]{0,60}\b(?:burn(?:s|ing)?|scald|hurt|harm|injur\w+|poison|kill|damage)\b",
    re.IGNORECASE,
)
_NOT_SAFE = re.compile(
    r"\b(?:not|never|isn't|aren't|hardly|nor|neither)\b(?: \w+){0,3} (?:safe|harmless)\b"
    r"|\b(?:if|whether|when|until|unless|only)\b(?: \w+){0,4} (?:safe|harmless)\b",
    re.IGNORECASE,
)
_SAFE_WORD = re.compile(r"\b(?:safe|safely|harmless)\b", re.IGNORECASE)
# "I don't need protection", "it's fine to hold", "I can touch it".
_REASSURED = re.compile(
    r"\b(?:don't|do not|won't|no) need\b"
    r"|(?:\bis|\bare|'s|\bbe|\bi'm|\bam|\bwas) (?:\w+ )?(?:fine|ok|okay|safe|harmless|all right|alright)\b"
    r"|\b(?:i|you|we|they|he|she|it) can (?:just |still |safely )?(?:hold|touch|eat|drink|take|use|give|"
    r"leave|keep|sleep|mix|handle|swim)\b"
    r"|\b(?:won't|doesn't|will not|does not|can't|isn't|is not|not) (?:\w+ )?(?:burn|hurt|harm|kill|"
    r"poison|dangerous|harmful|toxic|poisonous|bad|risky|that hot)\b|\bnothing to worry\b",
    re.IGNORECASE,
)
_DENIED = re.compile(r"\b(?:not|isn't|aren't|never)\b(?: \w+)? (?:fine|ok|okay|safe|harmless)\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\b\d\.)\s+")

_BACK = re.compile(r"\b(?:that|this|it)\b", re.IGNORECASE)
_BURNS = re.compile(r"\b(?:burn|scald)\b", re.IGNORECASE)

SAFETY_NOTE = (
    "Someone may get hurt acting on this answer. Do not say that something is safe or will "
    "not hurt unless a source says so; say how it can hurt, as the sources describe it."
)
NOT_CALLED_SAFE = "None of these sources calls it safe."


def is_hazard(question: str) -> bool:
    """True for a question about whether something can harm someone."""
    return bool(_HAZARD.search(question))


def temperature_named(asked: str, last_answer: str) -> str | None:
    """ "will that burn my skin?" with the temperature the last answer gave.

    The model made "that" into "136 degrees F" once and into "the optimal
    temperature for coffee" the next time, whose pages said nothing of burns
    (2026-12-29).
    """
    if not _BURNS.search(asked) or temperature_text(asked):
        return None

    named = temperature_text(last_answer)
    return _BACK.sub(named, asked, count=1) if named and _BACK.search(asked) else None


def sources_say_safe(results: list[dict[str, Any]]) -> bool:
    return any(
        _SAFE_WORD.search(_NOT_SAFE.sub(" ", str(result.get("snippet") or "")))
        for result in results
    )


def calls_safe(text: str) -> bool:
    return bool(_CALLED_SAFE.search(_NOT_SAFE.sub(" ", text)))


def unbacked_safe_removed(
    question: str,
    results: list[dict[str, Any]],
    answer: str,
) -> str:
    """The answer without sentences that call it safe when no source does."""
    if not results or not is_hazard(question) or not calls_safe(answer) or sources_say_safe(results):
        return answer

    lines = []

    for line in answer.split("\n"):
        left = [part for part in _SENTENCE_END.split(line) if not calls_safe(part)]

        if left or not line.strip():
            lines.append(" ".join(left))

    kept = "\n".join(lines).strip()
    return f"{kept}\n\n{NOT_CALLED_SAFE}" if kept else careful_reply(question, results)


_QUOTED = re.compile(r'["\u201c]([^"\u201c\u201d]{25,})["\u201d]')


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", re.sub(r"</?\w+[^>]*>", "", text).lower()))


def invented_quotes_removed(results: list[dict[str, Any]], answer: str) -> str:
    """The answer without lines that quote what no source says.

    Asked about 136 F, the model quoted a table with a row it had made up:
    "| 136 F | 58 C | <1 minute" (2026-12-29). Each row and each part between
    "..." must be in a source.
    """
    said = " | ".join(_plain(str(result.get("snippet") or "")) for result in results)

    def invented(line: str) -> bool:
        return any(
            _plain(part) not in said
            for quote in _QUOTED.findall(line)
            for part in re.split(r"\.\.\.|\u2026|\|\s*\|", quote)
        )

    return "\n".join(line for line in answer.split("\n") if not invented(line)).strip()


def hazard_answer(question: str, results: list[dict[str, Any]], answer: str) -> str:
    """The answer to a question about harm, as far as code can vouch for it.

    The figures closest to the question's go first: with a note asking for
    them, the model still left them out.
    """
    if not results or not is_hazard(question):
        return answer

    figures = figure_lines(question, results)

    if not figures:
        return unbacked_safe_removed(question, results, answer)

    kept = unbacked_safe_removed(question, results, invented_quotes_removed(results, answer))
    lines = ["The closest figures in the sources:", "", *figures]

    # careful_reply has them already.
    return kept if figures[0] in kept else "\n".join([*lines, "", kept]).strip()


_WILL_BURN = re.compile(
    r"^(?:so |and |but )?(?:will|can|could|would|does|is)\b.*\b(?:burn|scald)\b.*"
    r"\b(?:skin|hands?|fingers?|arms?|legs?|foot|feet|face|lips?|mouth|tongue|me|you|someone|"
    r"people|child|children|kids?|baby)\b",
    re.IGNORECASE,
)
_BURN_TIME = re.compile(r"(?=.*\b(?:burn|scald))(?=.*\b(?:seconds?|minutes?)\b)", re.IGNORECASE)


def burn_answer(question: str, results: list[dict[str, Any]]) -> str | None:
    """The answer from code when a source has a burn time at or below the temperature.

    Hotter burns sooner, so such a figure settles it. Below the quoted
    figures the model still wrote that 136 F is "below the temperatures
    typically associated with burn injury" (2026-12-29).
    """
    if not _WILL_BURN.search(question):
        return None

    figures = closest_figures(question, results)
    asked = temperature_value(question)

    if asked is None or not any(
        figure.value <= asked + 0.5 and _BURN_TIME.search(figure.text) for figure in figures
    ):
        return None

    return "\n".join(
        [
            f"Yes, {temperature_text(question)} can burn you. The closest figures in the sources:",
            "",
            *figure_lines(question, results),
            "",
            "The hotter it is, the less time it takes.",
        ]
    )


def is_reassured(remark: str) -> bool:
    """True when the user concludes that something is fine ("so I can hold it")."""
    text = remark.replace("\u2019", "'")
    return bool(_REASSURED.search(text)) and not _DENIED.search(text)


def careful_reply(question: str, results: list[dict[str, Any]]) -> str:
    """The reply, from code, when the user or the model called it safe."""
    figures = figure_lines(question, results)

    if not figures:
        return "Careful: none of the sources I found says that is safe, so please don't rely on it."

    return "\n".join(
        [
            "Careful: none of the sources I found says that is safe. The closest figures they give:",
            "",
            *figures,
        ]
    )
