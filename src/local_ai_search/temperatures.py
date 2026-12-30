"""The last answer with its temperatures in another unit.

"I use kelvin", said after a recipe with 375°F, was taken for a remark, and the
model answered that kelvin is useful in science (2026-12-30). Code does the
sum: "375°F (464 K)". Only temperatures: how many grams a cup is depends on
what is in it.
"""

from __future__ import annotations

import re

_NAMES = {
    "kelvin": "K", "kelvins": "K", "celsius": "C", "celcius": "C", "centigrade": "C",
    "fahrenheit": "F", "farenheit": "F", "fahrenheits": "F",
}
_UNIT_TEXT = {"K": "kelvin", "C": "Celsius", "F": "Fahrenheit"}
# All that may be said besides the unit: "what is kelvin?" is a question.
_ASKING = frozenset(
    "i we use only prefer want need would like can could you it that this those these them the temperature "
    "temperatures temps temp in to into as give show tell me us convert change please pls and now but oh ok okay "
    "sorry actually instead degrees units unit have get my oven is uses what's whats what are be all again with "
    "for do i'm im i'd".split()
)
_WHAT_IS = re.compile(r"^\W*what(?:'s| is| are)?\s+(?:a |the )?\w+\W*$", re.IGNORECASE)
_NUMBER = r"(?<![\w.,/])(-?\d{1,4}(?:\.\d+)?)"
_DEGREES = r"(?:\s*(?:\u00b0|\u00ba|degrees?)\s*)"
_UNIT = r"(fahrenheit|celsius|centigrade|kelvins?|[FCK])\b"
_TEMPERATURE = re.compile(
    # "350-375°F": the first has no unit of its own. "2 C flour" is two cups.
    rf"(?:{_NUMBER}(\s*{_DEGREES}?(?:-|\u2013|to|and)\s*))?"
    rf"(?:(?<![\w.,])(-?\d{{1,4}}(?:\.\d+)?)({_DEGREES}{_UNIT}|\s*(fahrenheit|celsius|kelvins?)\b|(?<=\d\d)\s?([FCK])\b))",
    re.IGNORECASE,
)


def unit_asked(text: str) -> str | None:
    """K, C or F when the text only asks for that unit of temperature."""
    words = re.findall(r"[a-z']+", text.replace("\u2019", "'").lower())
    units = {_NAMES[word] for word in words if word in _NAMES}

    if len(units) != 1 or re.search(r"\d", text) or _WHAT_IS.match(text):
        return None

    return units.pop() if all(word in _ASKING or word in _NAMES for word in words) else None


def _converted(value: float, unit: str, to: str) -> str:
    kelvin = {"K": value, "C": value + 273.15, "F": (value - 32) * 5 / 9 + 273.15}[unit]
    result = {"K": kelvin, "C": kelvin - 273.15, "F": (kelvin - 273.15) * 9 / 5 + 32}[to]
    # As exact as it was given: 57.8 is not 331.
    return f"{result:.1f}" if value != int(value) else str(round(result))


def _shown(number: str, unit: str) -> str:
    return f"{number} K" if unit == "K" else f"{number}\u00b0{unit}"


def temperatures_converted(answer: str, to: str) -> str | None:
    """The answer with that unit behind each temperature, or None without any."""
    parts: list[str] = []
    position = 0
    matches = []

    for match in _TEMPERATURE.finditer(answer):
        named = next(group for group in match.group(5, 6, 7) if group)
        matches.append((match, _NAMES.get(named.lower(), named[0].upper())))

    index = 0

    while index < len(matches):
        match, unit = matches[index]
        group = [(match, unit)]

        # "190°C/375°F" and "375°F (190°C)" are one temperature in two units.
        while index + 1 < len(matches):
            after, other = matches[index + 1]
            between = answer[group[-1][0].end() : after.start()]

            if not re.fullmatch(r"\s*[/(]\s*|\s+or\s+", between) or other in {item[1] for item in group}:
                break

            group.append((after, other))
            index += 1

        index += 1

        if to in {item[1] for item in group}:
            continue

        low, high = match.group(1), match.group(3)
        value = _converted(float(high), unit, to)

        if low is not None:
            value = f"{_converted(float(low), unit, to)}\u2013{value}"

        end = match.end()
        inside = answer.count("(", 0, end) > answer.count(")", 0, end)
        added = f" / {_shown(value, to)}" if inside or len(group) > 1 else f" ({_shown(value, to)})"
        parts.extend([answer[position:end], added])
        position = end

    if not matches:
        return None

    return "".join([*parts, answer[position:]])


def temperatures_answer(asked: str, last_answer: str) -> str | None:
    """The reply to "I use kelvin", or None when it is something else."""
    unit = unit_asked(asked)

    if unit is None:
        return None

    # Asked for one unit after another: the text above the answer is new.
    last_answer = re.sub(r"^The same with the temperatures in \w+:\n\n", "", last_answer)
    converted = temperatures_converted(last_answer, unit)

    if converted is None:
        return None

    if converted == last_answer:
        return f"The last answer already gives its temperatures in {_UNIT_TEXT[unit]}."

    return f"The same with the temperatures in {_UNIT_TEXT[unit]}:\n\n{converted}"
