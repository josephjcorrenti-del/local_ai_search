"""The sources' figures closest to the one in the question, found by code.

"will 136 degrees F burn my skin?" was answered with "may not directly cause
immediate burning". One source had a table with 5 seconds at 60 C (140 F) and
30 seconds at 55 C (131 F) for a third-degree burn; the 3B chat model did not
use it (2026-12-29). Quoted next to the question, with the units converted,
such figures are used.

Temperatures and weights only: their units are clear without context.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

_NUMBER = r"(?<![\w.,/])(-?\d+(?:,\d{3})*(?:\.\d+)?)"
# "136F" and "136 degrees F" and "136 Fahrenheit", but not "vitamin 5 c".
_TEMPERATURE = re.compile(
    _NUMBER + r"(?:\s*(?:\u00b0|\u00ba|degrees?|deg\.?)\s*(f|c|fahrenheit|celsius)|(f|c)"
    r"|\s+(fahrenheit|celsius))\b",
    re.IGNORECASE,
)
_WEIGHT = re.compile(
    _NUMBER + r"[\s-]?(mcg|\u00b5g|micrograms?|mg|milligrams?|g|grams?|kg|kilograms?|kilos?|"
    r"oz|ounces?|lbs?|pounds?)\b",
    re.IGNORECASE,
)
_GRAMS = {
    "mcg": 1e-6, "\u00b5g": 1e-6, "microgram": 1e-6, "mg": 1e-3, "milligram": 1e-3,
    "g": 1.0, "gram": 1.0, "kg": 1e3, "kilogram": 1e3, "kilo": 1e3,
    "oz": 28.35, "ounce": 28.35, "lb": 453.6, "pound": 453.6,
}
# Further away than this, a figure says nothing about the one asked for.
_NEAR_DEGREES = 15.0
_NEAR_TIMES = 3.0

_PIECE_END = re.compile(
    r"\n+|\|\s*\|(?=[^|])|(?:\||\s)\s*\.\.\.(?:\s|\||$)|(?<=[.!?])(?<!\b[A-Z]\.)\s+(?=[A-Z\[*])"
)
_HEADER_UNIT = re.compile(r"\((?:\u00b0|\u00ba)\s*([FC])\)", re.IGNORECASE)
_TAG = re.compile(r"</?\w+[^>]*>")
_PIECE_CHARS = 220


class Figure(NamedTuple):
    rank: int
    value: float  # Celsius, or grams
    text: str


def _temperatures(text: str) -> list[float]:
    found = []

    for match in _TEMPERATURE.finditer(text):
        value = float(match[1].replace(",", ""))
        unit = next(group for group in match.groups()[1:] if group)
        found.append((value - 32) / 1.8 if unit[0].lower() == "f" else value)

    return found


def temperature_text(text: str) -> str | None:
    """The first temperature in a text, as "136 degrees F"."""
    match = _TEMPERATURE.search(text)

    if match is None:
        return None

    unit = next(group for group in match.groups()[1:] if group)
    return f"{match[1]} degrees {unit[0].upper()}"


def temperature_value(text: str) -> float | None:
    """The first temperature in a text, in Celsius."""
    return next(iter(_temperatures(text)), None)


def _weights(text: str) -> list[float]:
    found = []

    for match in _WEIGHT.finditer(text):
        unit = match[2].lower()
        grams = _GRAMS.get(unit) or _GRAMS[unit.removesuffix("s")]
        found.append(float(match[1].replace(",", "")) * grams)

    return found


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def source_pieces(text: str) -> list[str]:
    """Sentences and table rows, each row with its column names."""
    pieces: list[str] = []
    header: list[str] = []

    for part in _PIECE_END.split(_TAG.sub("", text)):
        part = " ".join(part.split())

        if not part or not re.search(r"\w", part):
            continue

        cells = _cells(part)

        if len(cells) < 2:
            # "general guideline: | Temperature (F) | Time |" ends in a header.
            pieces.append(part)
            continue

        if any(_HEADER_UNIT.search(cell) for cell in cells):
            # What comes before the first bar is prose.
            header = cells

            if not part.startswith("|") and not _HEADER_UNIT.search(cells[0]):
                pieces.append(cells[0])
                header = cells[1:]

            continue

        if len(header) == len(cells):
            named = []

            for name, cell in zip(header, cells):
                unit = _HEADER_UNIT.search(name)
                bare = _HEADER_UNIT.sub("", name).strip()
                number = re.fullmatch(r"-?\d+(\.\d+)?", cell)
                named.append(f"{bare}: {cell}" + (f"\u00b0{unit[1]}" if unit and number else ""))

            part = "; ".join(named)

        # Scanned papers: "Time for a 3rd degree bum".
        pieces.append(part.replace("degree bum", "degree burn"))

    return pieces


def _quote(piece: str) -> str:
    if len(piece) <= _PIECE_CHARS:
        return piece

    return piece[:_PIECE_CHARS].rsplit(" ", 1)[0] + " ..."


def closest_figures(query: str, results: list[dict[str, Any]]) -> list[Figure]:
    """The closest figure at or below the question's and the closest above it.

    Empty unless the question has exactly one temperature or weight.
    """
    for read in (_temperatures, _weights):
        asked = read(query)

        if len(asked) == 1:
            break
    else:
        return []

    target = asked[0]

    def near(value: float) -> bool:
        if read is _temperatures:
            return abs(value - target) <= _NEAR_DEGREES

        return target > 0 and value > 0 and max(value / target, target / value) <= _NEAR_TIMES

    figures = [
        Figure(int(result["rank"]), value, _quote(piece))
        for result in results
        for piece in source_pieces(str(result.get("snippet") or ""))
        for value in read(piece)
        if near(value)
    ]
    # Half a degree is rounding: 130 F is written as 54 C and 54.4 C.
    slack = 0.5 if read is _temperatures else target * 0.01
    same = [figure for figure in figures if abs(figure.value - target) <= slack]

    if same:
        return same[:1]

    below = [figure for figure in figures if figure.value < target]
    above = [figure for figure in figures if figure.value > target]
    chosen = []

    if below:
        chosen.append(max(below, key=lambda figure: figure.value))

    if above:
        chosen.append(min(above, key=lambda figure: figure.value))

    if len(chosen) == 2 and chosen[0].text == chosen[1].text:
        return chosen[:1]

    return chosen


def _both_units(figure: Figure, query: str) -> str:
    """" (140 °F)" when the question's unit is not in the quoted text."""
    asked = _TEMPERATURE.search(query)

    if asked is None:
        return ""

    unit = next(group for group in asked.groups()[1:] if group)[0].upper()

    if re.search(rf"(?:\u00b0|\u00ba|degrees?)\s*{unit}\b", figure.text, re.IGNORECASE):
        return ""

    value = figure.value * 1.8 + 32 if unit == "F" else figure.value
    return f" ({figure.value:.0f} \u00b0C is {value:.0f} \u00b0F)" if unit == "F" else (
        f" (that is {value:.0f} \u00b0C)"
    )


def figure_lines(query: str, results: list[dict[str, Any]]) -> list[str]:
    return [
        f'- [{figure.rank}] says: "{figure.text}"{_both_units(figure, query)}'
        for figure in closest_figures(query, results)
    ]


def figure_notes(query: str, results: list[dict[str, Any]]) -> list[str]:
    """What the model must use from the sources, placed next to the question."""
    lines = figure_lines(query, results)

    if not lines:
        return []

    return [
        "The sources' figures closest to the one in the question:",
        *lines,
        "Give these figures in the answer, each with its source, and answer from them.",
    ]
