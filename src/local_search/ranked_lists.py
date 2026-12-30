"""The names in a page's list, for questions that ask for a list.

"The 10 Best Pies, Ranked" reached the model as passages about three of its
pies, and the answer named only one (2026-12-28). A search provider's
excerpt keeps what matches the question's words, not the list. For a
question that asks for a list, the pages whose title announces one are read
again and its first names are put first in the excerpt:

    [Numbered list on this page: 1. Sweet Potato Pie; 2. Pumpkin Pie] ...

The names are numbered headings ("1. SWEET POTATO PIE", or "1" above "Wolf
Hall"), the rows of a table, or as many headings as the title announces.
"Books written in the 21st century" got the introductions of four such pages
and no title; the model made up seven (2026-12-30). Names without a rank are an unnumbered list:

    [List on this page: Everest, Height: 8,849 m; K2, Height: 8,611 m] ...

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
from local_search.query_relevance import text_words, word_normalize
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
# Rows of a table, or a name with its author, are longer.
ROW_CHARS = 100
MIN_ROWS = 5
ROW_CELLS = 3
# For robots.txt and for the page, each. A slow page keeps its excerpt.
TIMEOUT_SECONDS = 5.0
PAGE_MAX_BYTES = 3_000_000
LIST_LABEL = "Numbered list on this page"
UNRANKED_LABEL = "List on this page"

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
# Lists asked for without "best" or "popular".
_LIST_QUESTION = re.compile(
    r"\blists? of\b|\bexamples of\b|^\W*(list|name)\s+(?!of\b)(\w+\s+){0,4}\w+s\b"
    r"|^\W*(what|which)\s+(are|were)\s+(some|other|good|famous|well-known)\b"
    r"|^\W*(what|which)\s+(are|were)\s+the\s+(\d+\s+|ten\s+|five\s+)?(\w{2,}est|most\s+\w+)\s+(\w+\s+)?\w+s\b"
    # "Which skyrim mods add a menu", not "what was" or "which is".
    r"|^\W*(what|which)\s+(?!is\b|was\b|does\b|has\b)(\w+\s+){0,2}"
    r"(?!is\b|was\b|does\b|has\b)\w{2,}[^\Ws]s\s+(are|were|have|can|should|add|use)\b"
    r"|\b(any|some|other|more|anything)\b.*\b(popular|good|famous)\s+(\w+\s+)?\w+s\b"
    # "How about books written in the 21st century", also after "what are ...".
    r"|^\W*(how|what) about\s+(\w+\s+){0,2}\w{2,}[^\Ws]s\s+"
    r"(written|published|released|made|from|by|since|after|before|that|like|with|for)\b",
    re.IGNORECASE,
)
_LIST_TITLE = re.compile(
    r"\b\d{1,3}\b.*\b(best|top|\w{3,}est|favou?rites?|most \w+)\b"
    r"|\b(best|top|greatest)\s+\d{1,3}\b|\branked\b|\branking|\blists? of\b",
    re.IGNORECASE,
)
_NOT_LIST = re.compile(r"^\W*(how(?! about)|why|when)\b", re.IGNORECASE)
_RANK_COLUMN = re.compile(r"\W*|#|no\.?|rank|ranking|position|pos\.?", re.IGNORECASE)
_YEAR = re.compile(r"(1\d|20)\d\d")
_NUMBERED = re.compile(
    r"^(?:(?:#|no\.)\s*(?=\d+\s)|(?:#|no\.\s*)?(?=\d+\s*[.):\u2013\u2014-]))"
    r"(\d{1,3})\s*[.):\u2013\u2014-]?\s*(\S.*)$",
    re.IGNORECASE,
)
# "The 10 most famous operas", not "of 2025" or "the 21st century".
_ANNOUNCED = re.compile(r"\b(\d{1,3})\b(?!\s*%)")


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


def asks_for_list(query: str) -> bool:
    """True for a question whose answer is several names."""
    return asks_for_choices(query) or (
        bool(_LIST_QUESTION.search(query)) and not _NOT_LIST.search(query)
    )


def _text(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def _name_clean(name: str, limit: int) -> str:
    """The name without the characters that the label itself uses."""
    return " ".join(re.sub(r"[\[\];]", " ", name).split())[:limit].strip()


def _heading_texts(html_text: str, levels: str) -> list[str]:
    found = re.findall(
        rf"<h[{levels}]\b[^>]*>(.*?)</h[{levels}]>", html_text, re.DOTALL | re.IGNORECASE
    )
    return [_text(heading) for heading in found]


def announced_names(html_text: str, title: str) -> list[str]:
    """Headings without numbers, when there are as many as the title says.

    "The 10 most famous operas" has ten <h3>: "La Traviata , by Verdi". One
    or two more can be the page's own ("Read more"), at the end.
    """
    counts = {int(count) for count in _ANNOUNCED.findall(title)}

    for level in "234":
        names = [name for name in _heading_texts(html_text, level) if name]

        for count in counts:
            if MIN_ROWS <= count <= len(names) <= count + 2:
                return [re.sub(r"\s+,", ",", name) for name in names[:count]]

    return []


def _headings(html_text: str) -> list[str]:
    """The headings, with a number alone in one joined to the name after it.

    theguardian.com: <h2>1</h2><h2>Wolf Hall</h2><h2>by Hilary Mantel (2009)</h2>
    """
    found = _heading_texts(html_text, "2-4")
    joined = []

    for index, text in enumerate(found):
        name, *more = [*found[index + 1 : index + 3], ""]

        if re.fullmatch(r"#?\d{1,3}\.?", text) and name and not name[0].isdigit():
            by = f" {more[0]}" if more and more[0].startswith("by ") else ""
            text = f"{text.strip('#.')}. {name}{by}"

        joined.append(text)

    return joined


def numbered_names(html_text: str) -> list[tuple[int, str]]:
    """The page's numbered headings in number order, or [] for fewer than MIN_NAMES."""
    names: dict[int, str] = {}

    for text in _headings(html_text):
        match = _NUMBERED.match(text)

        if match is None:
            continue

        name = _name_clean(match.group(2), ROW_CHARS if " by " in match.group(2) else NAME_CHARS)

        if name:
            names.setdefault(int(match.group(1)), name.title() if name.isupper() else name)

    # Sections "1." to "3." of an article are numbered too, but a list
    # that announces its names starts at 1.
    return sorted(names.items()) if len(names) >= MIN_NAMES and 1 in names else []


def _cell(markup: str) -> str:
    """A cell's text without footnote marks and hidden sort keys."""
    markup = re.sub(r"<sup\b.*?</sup>|<style\b.*?</style>", "", markup, flags=re.DOTALL)
    # "{{cite web": a template that the wiki could not show.
    text = re.sub(r"\s+([,.)])", r"\1", _text(markup).split("{{")[0])
    # "6,650 (7,088)", both km: the second was told as miles.
    return re.sub(r"^([\d,.]+)\s*\([\d,.]+\)$", r"\1", text)


def table_names(html_text: str, query: str) -> tuple[bool, list[str]]:
    """The first rows of the page's table that fits the question best.

    (whether the table ranks them, "10. Wolf Hall, Hilary Mantel, 2009"). A
    table has column names, one of them the question's subject, and
    MIN_ROWS rows or more.
    """
    wanted = {word_normalize(word) for word in text_words(query)}
    best: tuple[int, bool, list[str]] = (0, False, [])

    # A table around other tables is layout.
    for table in re.findall(
        r"<table\b[^>]*>((?:(?!<table\b).)*?)</table>", html_text, re.DOTALL | re.IGNORECASE
    ):
        headers: list[str] = []
        rows: list[list[str]] = []

        for row in re.findall(r"<tr\b.*?</tr>", table, re.DOTALL | re.IGNORECASE):
            cells = re.findall(r"<(t[hd])\b[^>]*>(.*?)</t[hd]>", row, re.DOTALL | re.IGNORECASE)
            texts = [_cell(cell) for _, cell in cells]

            if cells and not headers and all(tag.lower() == "th" for tag, _ in cells):
                headers = texts
            # Merged cells shift a row against its column names.
            elif headers and len(texts) == len(headers):
                rows.append(texts)

        fits = len(wanted & {word_normalize(word) for word in text_words(" ".join(headers))})

        # Of tables that fit equally the first: the best-selling books come
        # before those that sold less.
        if fits <= best[0] or len(rows) < MIN_ROWS:
            continue

        ranked = bool(_RANK_COLUMN.fullmatch(headers[0])) and rows[0][0].strip(".") == "1"
        names = []

        for cells_text in rows[:MAX_NAMES]:
            parts = [
                # "8,849 m" needs its column's name, a title or a year does not.
                f"{header}: {text}" if text[0].isdigit() and not _YEAR.fullmatch(text) else text
                for header, text in zip(headers, cells_text)
                if text and not _RANK_COLUMN.fullmatch(header)
            ]
            parts = parts[:ROW_CELLS]

            # Whole cells: half of one misleads.
            while len(parts) > 1 and len(", ".join(parts)) > ROW_CHARS:
                parts.pop()

            name = _name_clean(", ".join(parts), ROW_CHARS)
            rank = cells_text[0].strip(".")

            # The page's own rank: a row before this one may be left out.
            if name and ranked:
                names.append(f"{rank}. {name}" if rank.isdigit() else name)
            elif name:
                names.append(name)

        best = (fits, ranked, names)

    return best[1], best[2]


def page_list(html_text: str, query: str, title: str = "") -> str | None:
    """The page's list, labelled, for the start of its excerpt."""
    names = numbered_names(html_text)[:MAX_NAMES]

    if lists_places(names) and not _PLACE_QUESTION.search(query):
        return None

    if names:
        return f"[{LIST_LABEL}: {'; '.join(f'{number}. {name}' for number, name in names)}]"

    ranked, rows = table_names(html_text, query)

    if not rows:
        rows = [_name_clean(name, ROW_CHARS) for name in announced_names(html_text, title)[:MAX_NAMES]]

    if not rows:
        return None

    return f"[{LIST_LABEL if ranked else UNRANKED_LABEL}: {'; '.join(rows)}]"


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

    if not pages or not asks_for_list(query):
        return tuple(results)

    with ThreadPoolExecutor(MAX_PAGES) as pool:
        texts = list(pool.map(lambda item: _page_read(item.url, fetcher or web_resource_fetch), pages))

    found: dict[str, str] = {}

    for item, text in zip(pages, texts):
        listed = page_list(text, query, item.title) if text else None
        log_event(
            "ranked_list.read",
            query=query,
            url=item.url,
            event_outcome="listed" if listed else "no_list" if text else "not_read",
        )

        if listed:
            found[item.url] = f"{listed} {item.snippet}"

    return tuple(
        replace(item, snippet=found[item.url]) if item.url in found else item for item in results
    )
