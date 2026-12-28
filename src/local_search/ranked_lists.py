"""The names in a page's numbered list, for "best X" questions.

"The 10 Best Pies, Ranked" reached the model as passages about three of its
pies, and the answer named only one (2026-12-28). A search provider's
excerpt keeps what matches the question's words, not the list. For a "best
X" question, the pages whose title announces a list are read again and the
numbered headings ("1. SWEET POTATO PIE") are put first in the excerpt:

    [Numbered list on this page: 1. Sweet Potato Pie; 2. Pumpkin Pie] ...

Free: at most MAX_PAGES pages, read at the same time, following robots.txt.
A page that cannot be read keeps its excerpt.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import html
import re

from local_search.discovery import USER_AGENT, USER_AGENT_TOKEN
from local_search.log import log_event
from local_search.provider_contract import SearchProviderResult
from local_search.robots import (
    robots_rules_for_status,
    robots_rules_parse,
    robots_url,
    url_origin,
)
from local_search.url_safety import UnsafeUrlError
from local_search.web_page import (
    PAGE_MEDIA_TYPES,
    FetchedResource,
    WebFetchError,
    web_resource_fetch,
)

MAX_PAGES = 3
MAX_NAMES = 10
MIN_NAMES = 3
NAME_CHARS = 60
TIMEOUT_SECONDS = 8.0
PAGE_MAX_BYTES = 3_000_000
LIST_LABEL = "Numbered list on this page"

Fetcher = Callable[..., FetchedResource]

_BEST_QUESTION = re.compile(
    r"\b(best|greatest|top|favou?rites?)\b"
    # "Some popular mods", not "the popular vote" or "is chess popular".
    r"|\b(some|are|most|any)\s+(popular|recommended)\s+\w|^\W*(popular|recommended|recommend)\b",
    re.IGNORECASE,
)
# These ask for instructions or one fact, not for choices.
_NOT_CHOICES = re.compile(
    r"^\W*(how|why|when)\b|\bbest[- ](way|ways|practices?|method|time|friend|selling|known)\b", re.IGNORECASE
)
_LIST_TITLE = re.compile(
    r"\b\d{1,3}\b.*\b(best|top|greatest|favou?rites?|most popular)\b"
    r"|\b(best|top|greatest)\s+\d{1,3}\b|\branked\b|\branking",
    re.IGNORECASE,
)
_NUMBERED = re.compile(r"^(?:#|no\.\s*)?(\d{1,3})\s*[.):\u2013\u2014-]\s*(\S.*)$", re.IGNORECASE)


# "Emporium Pies | Dallas, TX": shops, in a list titled "16 Best Pies in America".
_PLACE_NAME = re.compile(r",\s*(?:[A-Z]{2}|D\.C\.)$")
_PLACE_QUESTION = re.compile(
    r"\b(where|in|near|places?|restaurants?|shops?|stores?|baker(y|ies)|bars?|cafes?|"
    r"hotels?|cit(y|ies)|towns?)\b",
    re.IGNORECASE,
)


def lists_places(names: Sequence[tuple[int, str]]) -> bool:
    return 2 * sum(bool(_PLACE_NAME.search(name)) for _, name in names) > len(names)


def asks_for_choices(query: str) -> bool:
    return bool(_BEST_QUESTION.search(query)) and not _NOT_CHOICES.search(query)


def numbered_names(html_text: str) -> list[tuple[int, str]]:
    """The page's numbered headings in number order, or [] for fewer than MIN_NAMES."""
    names: dict[int, str] = {}

    for heading in re.findall(r"<h[2-4]\b[^>]*>(.*?)</h[2-4]>", html_text, re.DOTALL | re.IGNORECASE):
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", heading)).split())
        match = _NUMBERED.match(text)

        if match is None:
            continue

        # Kept out of the label's own punctuation.
        name = " ".join(re.sub(r"[\[\];]", " ", match.group(2)).split())[:NAME_CHARS].strip()

        if name:
            names.setdefault(int(match.group(1)), name.title() if name.isupper() else name)

    # Sections "1." to "3." of an article are numbered too, but a list
    # that announces its names starts at 1.
    return sorted(names.items()) if len(names) >= MIN_NAMES and 1 in names else []


def _page_read(url: str, fetcher: Fetcher) -> str | None:
    def fetch(address: str, media_types: frozenset[str]) -> str:
        return fetcher(
            address,
            user_agent=USER_AGENT,
            accept=", ".join(sorted(media_types)),
            allowed_media_types=media_types,
            max_bytes=PAGE_MAX_BYTES,
            timeout_seconds=TIMEOUT_SECONDS,
        ).text()

    origin = url_origin(url)

    try:
        try:
            rules = robots_rules_parse(origin, fetch(robots_url(origin), frozenset({"text/plain"})))
        except WebFetchError as exc:
            rules = robots_rules_for_status(origin, exc.status)

        return fetch(url, PAGE_MEDIA_TYPES) if rules.can_fetch(USER_AGENT_TOKEN, url) else None
    except (WebFetchError, UnsafeUrlError, ValueError, OSError):
        return None


def ranked_lists_add(
    query: str,
    results: Sequence[SearchProviderResult],
    *,
    fetcher: Fetcher | None = None,
) -> tuple[SearchProviderResult, ...]:
    """The results, with the names of the lists that their titles announce."""
    pages = [item for item in results if _LIST_TITLE.search(item.title)][:MAX_PAGES]

    if not pages or not asks_for_choices(query):
        return tuple(results)

    with ThreadPoolExecutor(MAX_PAGES) as pool:
        texts = list(pool.map(lambda item: _page_read(item.url, fetcher or web_resource_fetch), pages))

    found: dict[str, str] = {}

    for item, text in zip(pages, texts):
        names = numbered_names(text or "")[:MAX_NAMES]

        if lists_places(names) and not _PLACE_QUESTION.search(query):
            names = []

        log_event("ranked_list.read", query=query, url=item.url, result_count=len(names))

        if names:
            listed = "; ".join(f"{number}. {name}" for number, name in names)
            found[item.url] = f"[{LIST_LABEL}: {listed}] {item.snippet}"

    return tuple(
        replace(item, snippet=found[item.url]) if item.url in found else item for item in results
    )
