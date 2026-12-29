"""How old each source's information is, worked out by code.

"what is the latest stable python release?" was answered 3.13.5 from a
July 2025 page while another source gave the current version. Telling the
3B chat model to prefer newer sources changed nothing (2026-12-27), so for
questions about how things are now, code drops sources that are more than
half a year older than the newest one, and the prompt names the newest.
"""

from __future__ import annotations

from datetime import date, timedelta
import re
from typing import Any

# Questions about the present state of something that changes. A year in
# the question ("who won the 2026 final") is about one event, whose pages
# do not go out of date.
_CHANGING_PATTERN = re.compile(
    r"\b(latest|newest|current|currently|right now|now|today|prices?|"
    r"exchange rate|up[- ]to[- ]date|most recent|market share|adoption rate)\b"
    # A trend: "are people converting to windows 11"
    r"|^\W*(are|is) (people|users|companies|businesses|everyone|anyone)\b.*\b\w{3,}ing (to|from|away|over|off)\b",
    re.IGNORECASE,
)

# Sources this much older than the newest dated one are dropped. At a year,
# a page saying "As of 2026, the latest is 3.14" still beat 3.15.
OUTDATED_AFTER = timedelta(days=183)

_MONTHS = (
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
)
_MONTH = "(" + "|".join(f"{month[:3]}(?:{month[3:]})?" for month in _MONTHS) + r")\.?"
_MONTH_YEAR = re.compile(rf"\b{_MONTH}\s+(?:\d{{1,2}}(?:st|nd|rd|th)?,?\s+)?(20\d\d)\b", re.IGNORECASE)
# "Support ending after October 2025" may have been written long before.
_PLANNED = re.compile(r"\b(ends?|ending|expires?|until|by|after|before|in early|in late) $", re.IGNORECASE)
_AS_OF = re.compile(rf"\b(?:as of|updated:?|updated on)\s+(?:\d{{1,2}}\s+)?(?:{_MONTH}\s+)?(?:\d{{1,2}},?\s+)?(20\d\d)\b", re.IGNORECASE)


def asks_about_now(query: str) -> bool:
    return bool(_CHANGING_PATTERN.search(query))


def _month_start(month: str | None, year: str) -> date:
    number = [m[:3] for m in _MONTHS].index(month[:3].lower()) + 1 if month else 1
    return date(int(year), number, 1)


def source_date(result: dict[str, Any], today: date) -> date | None:
    """The date a source's information is from, or None when unknown.

    What the text says of itself ("As of July 2025", "Updated: 21 July
    2026") comes first, then the published date, then the latest month it
    mentions. Months are given as their first day; future ones are
    announcements, not the source's date.
    """
    text = f"{result.get('title') or ''}\n{result.get('snippet') or ''}"

    def latest(pattern: re.Pattern[str]) -> date | None:
        days = [
            _month_start(*match.groups())
            for match in pattern.finditer(text)
            if not _PLANNED.search(text[: match.start()])
        ]
        return max((day for day in days if day <= today), default=None)

    stated = latest(_AS_OF)

    if stated is not None:
        return stated

    if result.get("published"):
        return date.fromisoformat(result["published"])

    return latest(_MONTH_YEAR)


def newest_source(results: list[dict[str, Any]], today: date) -> tuple[dict[str, Any], date] | None:
    """The source with the latest date, first in rank order when tied."""
    dated = [(result, day) for result in results if (day := source_date(result, today))]
    return max(dated, key=lambda item: item[1], default=None)


_WEATHER = re.compile(
    r"\b(weather|forecast|rain\w*|snow\w*|storms?|temperature|sunny|umbrella|humid\w*|windy)\b",
    re.IGNORECASE,
)
_RELATIVE_DAYS = {"yesterday": -1, "last night": -1, "today": 0, "tonight": 0, "tomorrow": 1}


def relative_day(query: str, today: date) -> tuple[str, date] | None:
    """The day a question names relative to today: ("tomorrow", its date)."""
    for word, days in _RELATIVE_DAYS.items():
        if re.search(rf"\b{word}\b", query, re.IGNORECASE):
            return word, today + timedelta(days=days)

    return None


def weather_day(query: str, today: date) -> date | None:
    """The day of a question about one day's weather, else None."""
    day = relative_day(query, today)
    return day[1] if day is not None and _WEATHER.search(query) else None


def names_day(result: dict[str, Any], day: date) -> bool:
    """True when a source's text gives this day's date.

    "28 December", "December 28, 2026", "Dec. 28", "2026-12-28", not
    "December 28, 2024". "Tomorrow" on a page may be any day: five Boston
    forecasts for "tomorrow" were from three seasons (2026-12-27).
    """
    text = f"{result.get('title') or ''}\n{result.get('snippet') or ''}"
    month = _MONTHS[day.month - 1]
    name = rf"{month[:3]}(?:{month[3:]})?\.?"
    other_year = rf"(?!,?\s+(?!{day.year})(?:19|20)\d\d\b)"
    return bool(
        re.search(
            rf"\b{name}\s+0?{day.day}(?:st|nd|rd|th)?\b{other_year}"
            rf"|\b0?{day.day}(?:st|nd|rd|th)?\s+(?:of\s+)?{name}(?!\w){other_year}"
            rf"|\b{day.isoformat()}\b",
            text,
            re.IGNORECASE,
        )
    )


# Advice on what to buy. Asked what to get after a Pixel 8, the model offered
# a Nokia Lumia 1020 of 2013, whose Wikipedia page was a source (2026-12-29).
_BUYING = re.compile(
    r"\b(buy|buying|purchase|upgrad\w*|replace my|shopping for|recommend\w*|worth (?:it|getting)|"
    r"(?:which|what)\b.{0,40}\bshould i (?:get|choose|pick)|need a new|best\b.{0,40}\bfor (?:the money|under))\b",
    re.IGNORECASE,
)
_OLD_WANTED = re.compile(
    r"\b(used|second[- ]?hand|refurbished|vintage|retro|classic|antique|old|older|collect\w*|(?:19|20)\d\d)\b",
    re.IGNORECASE,
)
_ON_SALE = re.compile(
    r"\b(released|unveiled|announced|introduced|launched|discontinued|went on sale)\b", re.IGNORECASE
)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
OLD_PRODUCT_YEARS = 4


def asks_what_to_buy(query: str) -> bool:
    return bool(_BUYING.search(query)) and not _OLD_WANTED.search(query)


def old_product(query: str, result: dict[str, Any], today: date) -> bool:
    """True for a page on a product that was new years ago.

    Its text says when it went on sale and names no recent year; a line
    that is still sold ("introduced in 2008 ... the 2025 model") does. A
    product the question names stays: it is what the user has.
    """
    text = f"{result.get('title') or ''}\n{result.get('snippet') or ''}"
    published = str(result.get("published") or "")[:4]
    years = [int(year) for year in _YEAR.findall(text)] + ([int(published)] if published.isdigit() else [])

    if not years or not _ON_SALE.search(text) or max(years) > today.year - OLD_PRODUCT_YEARS:
        return False

    name = re.findall(r"\w+", re.split(r" [-|–(]", str(result.get("title") or ""))[0].lower())
    return not set(name) <= set(re.findall(r"\w+", query.lower()))


def outdated_dropped(query: str, evidence: dict[str, Any], today: date) -> dict[str, Any]:
    """The evidence without outdated sources, for a question about now.

    Sources with no known date stay. Ranks keep their numbers. For advice on
    what to buy, pages on old products go, unless nothing else is left.
    The dropped addresses are listed in ``outdated``, for `trace`.
    """
    results = evidence.get("results") or []

    if asks_what_to_buy(query):
        sold = [result for result in results if not old_product(query, result, today)]

        if sold and len(sold) < len(results):
            old = [result.get("url") for result in results if result not in sold]
            return {**evidence, "results": sold, "outdated": old}

    newest = newest_source(results, today) if asks_about_now(query) else None

    if newest is None:
        return evidence

    kept = [
        result
        for result in results
        if (day := source_date(result, today)) is None or newest[1] - day <= OUTDATED_AFTER
    ]

    if len(kept) == len(results):
        return evidence

    outdated = [result.get("url") for result in results if result not in kept]
    return {**evidence, "results": kept, "outdated": outdated}
