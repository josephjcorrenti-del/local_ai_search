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
    r"exchange rate|up[- ]to[- ]date|most recent)\b",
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
        days = [_month_start(*match.groups()) for match in pattern.finditer(text)]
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


def outdated_dropped(query: str, evidence: dict[str, Any], today: date) -> dict[str, Any]:
    """The evidence without outdated sources, for a question about now.

    Sources with no known date stay. Ranks keep their numbers.
    The dropped addresses are listed in ``outdated``, for `trace`.
    """
    results = evidence.get("results") or []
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
