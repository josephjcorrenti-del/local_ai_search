"""Topic wikis (Minecraft Wiki, ArchWiki), and when a wiki page is enough.

A wiki is asked only when the question names its subject (``[wiki.*]
names``). Pages are found by title, built from the question's topic words
("oak trees in Minecraft" -> /w/Oak_tree, which redirects to Oak); when no
title exists, through the wiki's search API where ``api_url`` is set. Leave ``api_url``
out when the site's robots.txt disallows its API (minecraft.wiki does,
2026-12-27); robots.txt is followed for every page.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
import html
import json
import re
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from local_search.discovery import (
    USER_AGENT,
    USER_AGENT_TOKEN,
    HostThrottle,
    snippet_select,
)
from local_search.provider_contract import SearchProviderResponse, SearchProviderResult
from local_search.query_relevance import (
    ASKING_WORDS,
    DISTINGUISHING_WORDS,
    query_chunks,
    text_words,
    word_normalize,
)
from local_search.robots import (
    RobotsRules,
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
    web_page_from_resource,
    web_resource_fetch,
)

WIKIS_PROVIDER_NAME = "wikis"
MAX_PAGES = 2
MAX_TITLES_TRIED = 5
PAGE_MAX_BYTES = 2_000_000
INTRO_CHARS = 400
PASSAGE_CHARS = 1000
FACTS_CHARS = 400

Fetcher = Callable[..., FetchedResource]


@dataclass(frozen=True)
class WikiSite:
    """One ``[wiki.NAME]`` section of config.ini."""

    label: str
    # Words or phrases that mean a question is about this wiki's subject.
    names: tuple[str, ...]
    # Address of a page without its title: https://minecraft.wiki/w/
    page_url: str
    api_url: str = ""

    def __post_init__(self) -> None:
        if not self.label or not self.names:
            raise ValueError("[wiki.*] needs a label and names")

        for url in filter(None, (self.page_url, self.api_url)):
            if not url.startswith("https://"):
                raise ValueError(f"[wiki.*] addresses must start with https://: {url}")

        if not self.page_url:
            raise ValueError(f"[wiki.*] {self.label} needs a page_url")

    @property
    def host(self) -> str:
        return (urlsplit(self.page_url).hostname or "").lower()

    def named_in(self, query: str) -> bool:
        text = " ".join(text_words(query))
        return any(
            re.search(rf"\b{re.escape(' '.join(text_words(name)))}\b", text)
            for name in self.names
        )

    def topic_chunks(self, query: str) -> list[list[str]]:
        """The question's topic words without the wiki's own name."""
        own = {word_normalize(word) for name in self.names for word in text_words(name)}
        # "pacman cache" names ArchWiki, but pacman is also its topic.
        own &= {word_normalize(word) for word in text_words(self.label)} | {"linux"}
        chunks = [[word for word in chunk if word not in own] for chunk in query_chunks(query)]
        return [chunk for chunk in chunks if chunk]


def paragraphs_get(html_text: str) -> str:
    """The paragraphs and code blocks of a wiki page, one per line.

    The whole page's text also has menus, infobox data and tables, which
    took most of a snippet.
    """
    blocks = re.findall(
        r"<(p|pre)\b[^>]*>(.*?)</\1>", re.sub(r"(?s)<(script|style)\b.*?</\1>", "", html_text),
        flags=re.DOTALL | re.IGNORECASE,
    )
    lines = (
        " ".join(html.unescape(re.sub(r"<[^>]+>", "", block)).split()) for _, block in blocks
    )
    # minecraft.wiki keeps its infobox data as JSON in a <pre>.
    return "\n".join(line for line in lines if line and not line.startswith(("{ ", "{\"")))


def _cell_text(cell: str) -> str:
    """The text of one table cell."""
    cell = re.sub(r"<br\s*/?>", " ", cell).replace("</li>", ", ")
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", "", cell)).split())
    # minecraft.wiki keeps the data behind a loot table's cells as JSON.
    text = re.sub(r"\s*\{ ?\".*", "", text)
    # "[JE only]" marks an edition of the game, not a fact.
    text = re.sub(r"\s*\u200c?\s*\[\s*[BJ]E only\s*\]", "", text)
    text = re.sub(r"\s*,(\s*,)*\s*", ", ", text).replace(":,", ":").strip(" ,")
    # "Unused biomes: ..." lists places the game no longer has.
    return re.split(r",?\s*\bUnused\b", text)[0]


# minecraft.wiki's version history, sound files and block IDs.
_NOISE_TABLE = re.compile(r"\bid-table\b|data-description=\"(?:History|Sounds?)\"", re.IGNORECASE)


def table_rows_get(html_text: str, words: set[str]) -> str:
    """Rows of the page's content tables that have all of ``words``.

    ``words`` are the question's topic words that the page's name lacks:
    "diamond pickaxe" on the page "Obsidian". Without any, no row stands
    out and none is taken. "Tool: Diamond pickaxe, Time: 9.4", whole rows
    only, up to FACTS_CHARS.
    """
    if not words:
        return ""

    found = ""

    for table in re.finditer(
        r"(<table\b[^>]*\bwikitable\b[^>]*>)((?:(?!<table\b).)*?)</table>", html_text, flags=re.DOTALL
    ):
        if _NOISE_TABLE.search(table.group(1)):
            continue

        headers: list[str] = []

        for row in re.findall(r"<tr\b.*?</tr>", table.group(2), flags=re.DOTALL):
            cells = [
                (tag, _cell_text(cell))
                for tag, cell in re.findall(r"<(t[hd])\b[^>]*>(.*?)</t[hd]>", row, re.DOTALL)
            ]

            if cells and all(tag == "th" for tag, _ in cells):
                headers = [text for _, text in cells]
                continue

            texts = [text for _, text in cells]

            # Merged cells shift a row or its headers, and numbers without
            # their headers mislead ("Obsidian, 50, 250.05, 125.05").
            if len(headers) != len(texts) or len([text for text in texts if text]) < 2:
                continue

            # "DV: 4, Description: Oak Log (east-west)": internal block IDs.
            if "DV" in headers:
                break

            if not words <= {
                word_normalize(word) for word in text_words(" ".join(texts))
            }:
                continue

            fact = ", ".join(
                f"{header}: {text}" if header else text
                for header, text in zip(headers, texts)
                if text
            )

            if fact not in found and len(found) + len(fact) + 2 <= FACTS_CHARS:
                found += f"; {fact}" if found else fact

    return found


def infobox_facts_get(html_text: str) -> str:
    """The rows of the page's infobox: "Biomes: Forest, Plains; ...".

    minecraft.wiki lists where a tree grows or a mob spawns there, and
    hardly in its paragraphs. Whole rows only, up to FACTS_CHARS; a longer
    first row is cut.
    """
    table = re.search(
        r"<table\b[^>]*class=\"[^\"]*\binfobox-rows\b[^\"]*\".*?</table>", html_text, flags=re.DOTALL
    )

    if table is None:
        return ""

    facts = ""

    for row in re.findall(r"<tr\b.*?</tr>", table.group(0), flags=re.DOTALL):
        cells = [_cell_text(cell) for cell in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, re.DOTALL)]

        if len(cells) != 2 or not all(cells):
            continue

        fact = f"{cells[0]}: {cells[1]}"

        if not facts:
            facts = fact if len(fact) <= FACTS_CHARS else fact[:FACTS_CHARS].rsplit(",", 1)[0]
        elif len(facts) + len(fact) + 2 <= FACTS_CHARS:
            facts += f"; {fact}"

    return facts


def titles_get(chunks: list[list[str]]) -> list[str]:
    """Page titles to try: whole topics first, then without leading words."""
    titles = [" ".join(chunk) for chunk in chunks]
    titles += [" ".join(chunk[1:]) for chunk in chunks if len(chunk) > 1]
    titles += [word for chunk in chunks if len(chunk) > 1 for word in chunk]
    return list(dict.fromkeys(titles))


class WikisProvider:
    """Looks a question up in the wikis whose subject it names."""

    name = WIKIS_PROVIDER_NAME
    requires_network = True
    coverage = "encyclopedia"

    def __init__(
        self,
        sites: Sequence[WikiSite],
        *,
        timeout_seconds: float = 10.0,
        fetcher: Fetcher | None = None,
        throttle: HostThrottle | None = None,
    ) -> None:
        self.sites = tuple(sites)
        self.timeout_seconds = timeout_seconds
        self.fetcher = fetcher or partial(web_resource_fetch, user_agent=USER_AGENT)
        self.throttle = throttle or HostThrottle(1.0)
        self.robots: dict[str, RobotsRules] = {}

    def handles(self, query: str) -> bool:
        return any(site.named_in(query) for site in self.sites)

    def _fetch(self, url: str, media_types: frozenset[str]) -> FetchedResource:
        origin = url_origin(url)
        rules = self.robots.get(origin)
        self.throttle.wait(origin, rules.crawl_delay(USER_AGENT_TOKEN) if rules else None)
        return self.fetcher(
            url,
            accept=", ".join(sorted(media_types)),
            allowed_media_types=media_types,
            max_bytes=PAGE_MAX_BYTES,
            timeout_seconds=self.timeout_seconds,
        )

    def _allowed(self, url: str) -> bool:
        origin = url_origin(url)

        if origin not in self.robots:
            try:
                resource = self._fetch(robots_url(origin), frozenset({"text/plain"}))
            except WebFetchError as exc:
                self.robots[origin] = robots_rules_for_status(origin, exc.status)
            except (UnsafeUrlError, ValueError):
                self.robots[origin] = robots_rules_for_status(origin, None)
            else:
                self.robots[origin] = robots_rules_parse(origin, resource.text())

        return self.robots[origin].can_fetch(USER_AGENT_TOKEN, url)

    def _api_titles(self, site: WikiSite, words: str) -> list[str]:
        url = site.api_url + "?" + urlencode(
            {
                "action": "query",
                "list": "search",
                "format": "json",
                "srsearch": words,
                "srlimit": str(MAX_PAGES),
            }
        )

        if not self._allowed(url):
            return []

        payload = json.loads(self._fetch(url, frozenset({"application/json"})).text())
        found = payload.get("query", {}).get("search", []) if isinstance(payload, dict) else []
        return [str(item["title"]) for item in found if isinstance(item, dict) and item.get("title")]

    def _page_get(self, site: WikiSite, title: str) -> dict[str, Any] | None:
        """The page with this title (redirects followed), or None."""
        name = (title[:1].upper() + title[1:]).replace(" ", "_")
        url = site.page_url + quote(name, safe="/:()_,'")

        if not self._allowed(url):
            return None

        try:
            resource = self._fetch(url, PAGE_MEDIA_TYPES)
            page = web_page_from_resource(resource)
        except WebFetchError as exc:
            if exc.status == 404:
                return None

            raise

        if url_origin(page["url"]) != url_origin(url):
            return None

        return {
            **page,
            "content_text": paragraphs_get(resource.text()) or page["content_text"],
            "facts": infobox_facts_get(resource.text()),
            "html": resource.text(),
        }

    def _result(self, site: WikiSite, query: str, page: dict[str, Any]) -> SearchProviderResult:
        # "Oak – Minecraft Wiki" -> "Oak"
        name = re.split(r"\s+[–—-]\s+(?=[^–—-]*$)", (page.get("title") or "").strip())[0]
        # The label also carries the subject, which the page's own text
        # leaves out: without it, "Oak" was rejected for lacking "minecraft".
        title = f"{name} - {site.label}"
        text = page["content_text"]
        passage = snippet_select(query_chunks(query), text, PASSAGE_CHARS, title=title)
        intro = next(
            (
                line.strip()
                for line in text.split("\n")
                if len(line.split()) >= 10 and set(text_words(name)) & set(text_words(line))
            ),
            "",
        )[:INTRO_CHARS]
        snippet = passage if not intro or intro[:80] in passage else f"{intro} ... {passage}"

        own = {word_normalize(word) for word in text_words(name)}
        rows = table_rows_get(
            page.get("html", ""),
            {word for chunk in site.topic_chunks(query) for word in chunk} - own,
        )

        if rows:
            snippet = f"{rows}. {snippet}"

        if page.get("facts"):
            snippet = f"{name}: {page['facts']}. {snippet}"

        return SearchProviderResult(
            title=title, url=page["url"].split("#")[0], snippet=" ".join(snippet.split())
        )

    def _site_search(self, site: WikiSite, query: str) -> list[SearchProviderResult]:
        chunks = site.topic_chunks(query)
        words = [word for chunk in chunks for word in chunk]
        results = self._pages_get(site, query, titles_get(chunks)[:MAX_TITLES_TRIED])

        if not results and site.api_url and words:
            results = self._pages_get(site, query, self._api_titles(site, " ".join(words)))

        return results

    def _pages_get(
        self, site: WikiSite, query: str, titles: list[str]
    ) -> list[SearchProviderResult]:
        # By title: /w/Oak_log and /w/Log are both the page "Log".
        results: dict[str, SearchProviderResult] = {}

        for title in titles:
            page = self._page_get(site, title)

            if page is not None:
                result = self._result(site, query, page)
                results.setdefault(result.title, result)

            if len(results) >= MAX_PAGES:
                break

        return list(results.values())

    def search(self, query: str, *, limit: int) -> SearchProviderResponse:
        results: list[SearchProviderResult] = []
        error: Exception | None = None

        for site in self.sites:
            if not site.named_in(query):
                continue

            try:
                results.extend(self._site_search(site, query))
            except (WebFetchError, UnsafeUrlError, ValueError) as exc:
                error = exc

        if results:
            return SearchProviderResponse(
                self.name, query, "results", results=tuple(results[:limit])
            )

        if error is not None:
            status = getattr(error, "status", None)
            return SearchProviderResponse(
                self.name,
                query,
                "rate_limited" if status == 429 else "provider_failure",
                error_code=f"http_{status}" if status else "request_failed",
                message=str(error),
            )

        return SearchProviderResponse(self.name, query, "zero_results")


# Questions a page about the subject answers in its introduction. "How" and
# "why" need more than that, and so do comparisons and measures (below).
_QUESTION_START = re.compile(
    r"^(how|why|is|are|was|were|do|does|did|can|could|should|would|will|has|have|i|my)\b",
    re.IGNORECASE,
)
# Asking words an introduction does answer.
_LOOKUP_ASKING_WORDS = frozenset(
    {
        "wrote", "written", "author", "tell", "know", "mean", "means",
        "meaning", "happened",
    }
)
_COUNT_WORDS = frozenset({"many", "much"})
# Asking words that ask for one fact about the subject, not an overview.
_ONE_FACT_WORDS = frozenset({"wrote", "written", "author", "when", "where"})
_WHO_WON = re.compile(r"^\W*who won\b", re.IGNORECASE)
_WON_TEXT = re.compile(r"\b(won|winners?|defeat(ed|ing)|beat(ing)?|champions?)\b", re.IGNORECASE)
_YEAR = re.compile(r"(1[89]|20)\d\d")


@dataclass(frozen=True)
class WikiRules:
    """Which wiki pages go above web pages, and which end the search.

    ``labels`` maps each topic wiki's host to the label its titles end
    with; Wikipedia is always a wiki.
    """

    labels: dict[str, str]
    def _title_get(self, result: SearchProviderResult) -> str | None:
        """The page's own title, or None when it is not a wiki page."""
        host = (urlsplit(result.url).hostname or "").lower()

        if host in self.labels:
            return result.title.removesuffix(f" - {self.labels[host]}")

        return result.title if host.endswith(".wikipedia.org") else None

    def _title_words(self, query: str, result: SearchProviderResult) -> set[str]:
        """The title's words when all are in the question, else none.

        "Pride and Prejudice and Zombies" is about something more, and
        "Mercury (planet)" about one of several meanings.
        """
        title = self._title_get(result)

        # "Jaws (film)" is what "who directed Jaws" asks about.
        if title is not None and re.search(r"\bdirected\b", query, re.IGNORECASE):
            title = title.removesuffix(" (film)")

        if title is None or "(" in title:
            return set()

        words = {word_normalize(word) for word in text_words(title)}
        return words if words <= {word_normalize(word) for word in text_words(query)} else set()

    def subject_page(self, query: str, result: SearchProviderResult) -> bool:
        """True for a wiki page about the question's subject.

        Any page of a topic wiki (the question named the wiki's subject),
        or a Wikipedia article whose title is a whole topic of the
        question. Putting every wiki page first led "how high can a cat
        jump" with "Black Cat (manga)" and "Red Cat Ramen" (2026-12-27).
        """
        if (urlsplit(result.url).hostname or "").lower() in self.labels:
            return True

        words = self._title_words(query, result)
        return any(set(chunk) <= words for chunk in query_chunks(query))

    def _event_answer(
        self, query: str, results: Sequence[SearchProviderResult]
    ) -> SearchProviderResult | None:
        """The page of the one event that "who won the 1998 world cup" asks about.

        Without a year, the question is about the latest one, which a page
        about the event in general ("Super Bowl") does not say. A title may
        have one word more ("1998 FIFA World Cup"), but then only one page
        may fit, since "1999 Cricket World Cup" and "1999 Rugby World Cup"
        are different events.
        """
        asked = {word_normalize(word) for word in text_words(query)}
        topic = {word for chunk in query_chunks(query) for word in chunk} - {"won"}
        years = {word for word in asked if _YEAR.fullmatch(word)}
        fitting = []

        for result in results:
            title = self._title_get(result)

            if title is None or "(" in title:
                continue

            words = {word_normalize(word) for word in text_words(title)}

            if years and years <= words and topic <= words and len(words - asked) <= 1:
                fitting.append(result)

        if len(fitting) == 1 and _WON_TEXT.search(fitting[0].snippet):
            return fitting[0]

        return None

    def answer(
        self, query: str, results: Sequence[SearchProviderResult]
    ) -> SearchProviderResult | None:
        """The wiki page that has the one fact the question asks for, or None.

        With one, no other source is searched for. Strict, since a page can
        match without answering ("Cat" for "how high can a cat jump"):

        - one fact about the subject ("who wrote X", "population of X"), not
          how, why, a comparison, a count or a measure. "What is X" or just
          "X" asks for an overview, and one page made those answers too
          short (decisions.md, 2026-12-27)
        - every title word is in the question
        - the title has all the question's topic words but at most one, and
          that one is in the page's text ("capital of australia": Australia)

        "Who won" follows its own rule (_event_answer).
        """
        if _WHO_WON.search(query):
            return self._event_answer(query, results)

        words = text_words(query)
        blocked = ((ASKING_WORDS | DISTINGUISHING_WORDS) - _LOOKUP_ASKING_WORDS) | _COUNT_WORDS

        if (
            not words
            or _QUESTION_START.search(query.strip())
            or any(word in blocked for word in words)
        ):
            return None

        topic = {word for chunk in query_chunks(query) for word in chunk}
        asks_one_fact = any(word in _ONE_FACT_WORDS for word in words)

        for result in results:
            title_words = self._title_words(query, result)

            if not title_words:
                continue

            host = (urlsplit(result.url).hostname or "").lower()
            label = {word_normalize(word) for word in text_words(self.labels.get(host, ""))}
            missing = topic - label - title_words
            text = {word_normalize(word) for word in text_words(result.snippet)}

            if not missing and not asks_one_fact:
                continue

            if len(missing) <= 1 and missing <= text:
                return result

        return None
