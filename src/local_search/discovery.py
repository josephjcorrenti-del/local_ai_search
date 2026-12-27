"""Provider-independent discovery: find current pages without a search API.

Discovery starts from sources the index already knows are relevant to the
query, refreshes them, and expands outward through each site's sitemaps
and feeds and through links, all within fixed bounds. Every page is fetched
live before it is used, robots.txt is honored, requests to one site are
spaced out, and every saved page records how it was discovered.

Because it can only reach sites linked from what is already known, its
coverage is reported as ``familiar``. A general-web provider such as
Tavily is the fallback when discovery finds nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
import hashlib
import heapq
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import time
from typing import Any

from local_search.discovery_parse import (
    FEED_MEDIA_TYPES,
    LinkCandidate,
    feed_parse,
    html_feed_links_extract,
    html_links_extract,
    sitemap_parse,
    url_normalize,
)
from local_search.log import log_event
from local_search.paths import WEB_ARTIFACTS_DIR
from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
)
from local_search.query_relevance import (
    PassageScore,
    best_passage,
    chunk_key_words,
    chunks_needed,
    chunk_words_found,
    passage_score,
    query_chunks,
    score_relevant,
    text_words,
    word_normalize,
)
from local_search.result_filter import domain_excluded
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


DISCOVERY_PROVIDER_NAME = "discovery"
USER_AGENT_TOKEN = "local_search"
USER_AGENT = f"{USER_AGENT_TOKEN}/0.1 (personal research crawler)"

Fetcher = Callable[..., FetchedResource]
KnownSources = Callable[[str, int], list[str]]
Indexer = Callable[[Path], dict[str, Any]]

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "are", "but", "not", "you", "all", "any",
        "can", "had", "her", "was", "one", "our", "out", "has", "have",
        "how", "what", "when", "where", "which", "who", "why", "with",
        "this", "that", "from", "they", "will", "would", "there", "their",
        "about", "into", "does", "did", "is", "of", "to", "in", "on", "a",
        "an", "it", "be", "as", "at", "by", "or", "do", "my", "me", "much",
        "many", "some", "than", "then", "them", "these", "those", "your",
        "best", "latest", "current", "today", "now",
    }
)


# A request with less time than this left is not started.
MIN_REQUEST_SECONDS = 1.0


@dataclass(frozen=True)
class DiscoveryPolicy:
    """Bounds that keep one discovery run small and polite."""

    max_known_sources: int = 5
    max_pages: int = 12
    max_pages_per_host: int = 5
    max_cross_site_pages: int = 4
    max_depth: int = 2
    max_sitemap_fetches_per_host: int = 2
    max_sitemap_urls: int = 500
    max_feed_fetches_per_host: int = 1
    max_feed_entries: int = 50
    max_links_per_page: int = 100
    min_request_interval_seconds: float = 1.0
    max_crawl_delay_seconds: float = 10.0
    # Most kept pages arrive early: of 82 in the logs (2026-12-24), 67 came
    # within 15 s and 49 within 10 s. [retrieval] discovery_max_seconds.
    max_run_seconds: float = 15.0
    request_timeout_seconds: float = 10.0
    page_max_bytes: int = 1_000_000
    xml_max_bytes: int = 2_000_000
    robots_max_bytes: int = 500_000
    # About a fifth of the default evidence budget (4000), so five pages fit.
    snippet_max_chars: int = 800


def query_terms(query: str) -> frozenset[str]:
    """Return the meaningful lowercase words of a query."""
    words = re.findall(r"[a-z0-9]+", query.lower())
    return frozenset(
        word
        for word in words
        if word not in _STOPWORDS and (len(word) >= 3 or word.isdigit())
    )


def text_terms(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z0-9]+", text.lower()))


def relevance_score(terms: frozenset[str], text: str) -> int:
    """Number of query terms that appear in the text."""
    if not terms:
        return 0

    return len(terms & text_terms(text))


# Path segments of "share this page" endpoints. News pages link to them
# with the article in the query string ("share to ChatGPT", Facebook's
# sharer.php, X's intent/tweet); they are never evidence.
SHARE_PATH_SEGMENTS = frozenset(
    {"share", "sharer", "sharer.php", "share.php", "intent", "shareArticle", "submit"}
)


def share_link(url: str) -> bool:
    """True for links that share the current page rather than add content."""
    segments = [segment for segment in urlsplit(url).path.split("/") if segment]
    return any(segment in SHARE_PATH_SEGMENTS for segment in segments)


# Lines with fewer words are usually navigation, headings, or table cells
# ("Dig Minecraft", "Skip to main content", "Building Blocks").
SENTENCE_MIN_WORDS = 6


def _is_sentence(line: str) -> bool:
    return len(line.split()) >= SENTENCE_MIN_WORDS


def snippet_select(
    chunks: tuple[tuple[str, ...], ...],
    content_text: str,
    max_chars: int,
    *,
    title: str | None = None,
) -> str:
    """Return the passage of a page that best answers the question.

    The passage starts at the best line and continues with the sentence
    lines after it, up to max_chars. Lines are ranked by:

    1. coverage with the title, as the relevance rule and the result filter
       score a page, so the passage keeps what made the page relevant;
    2. being a sentence rather than navigation or a heading;
    3. coverage of the line alone, which decides when the title already
       covers the question and every line would otherwise tie.

    Lines that only repeat the page title (or part of it, such as a
    heading) are skipped when the page has any other text, because the
    title is already shown separately.
    """
    title_text = (title or "").strip()
    lines = [line.strip() for line in content_text.split("\n")]
    lines = [line for line in lines if line]

    if title_text:
        body_lines = [line for line in lines if line not in title_text]

        if body_lines:
            lines = body_lines

    if not lines:
        return ""

    def rank(index: int) -> tuple:
        line = lines[index]
        return (
            passage_score(chunks, f"{title_text}\n{line}"),
            _is_sentence(line),
            passage_score(chunks, line),
            -index,
        )

    best = max(range(len(lines)), key=rank)
    passage = lines[best]

    for line in lines[best + 1:]:
        if not _is_sentence(line):
            continue

        if len(passage) + 1 + len(line) > max_chars:
            break

        passage = f"{passage} {line}"

    if len(passage) <= max_chars:
        return passage

    return passage[: max_chars - 3].rstrip() + "..."


@dataclass(order=True)
class _Candidate:
    priority: tuple[int, int]
    url: str = field(compare=False)
    depth: int = field(compare=False)
    method: str = field(compare=False)
    via: str | None = field(compare=False)


@dataclass
class HostThrottle:
    """Space out requests to the same origin."""

    min_interval_seconds: float
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    _last_request: dict[str, float] = field(default_factory=dict)

    def delay(self, origin: str, crawl_delay: float | None = None) -> float:
        """Seconds to wait before the next request to ``origin``."""
        interval = max(self.min_interval_seconds, crawl_delay or 0.0)
        last = self._last_request.get(origin)

        if last is None:
            return 0.0

        return max(last + interval - self.clock(), 0.0)

    def wait(self, origin: str, crawl_delay: float | None = None) -> None:
        remaining = self.delay(origin, crawl_delay)

        if remaining > 0:
            self.sleep(remaining)

        self._last_request[origin] = self.clock()


def link_words_needed(word_count: int) -> int:
    """Topic words a link's URL and text must contain to be followed."""
    if word_count <= 2:
        return max(word_count, 1)

    return -(-word_count // 2)


def known_source_urls_from_index(query: str, limit: int) -> list[str]:
    """Return URLs of indexed web sources relevant to the query.

    The index is searched for the whole query and for each meaningful word,
    because it requires every word of a search to match. Each URL is then
    judged by its own title, URL, and snippet: the index also matches
    artifact file paths, so a source is kept only when its own text passes
    the same rule as evidence (see ``query_relevance``). Half the chunks
    were enough before, so cat-photo sites became seeds for "how high can a
    cat jump" on the word "cat" alone.
    """
    import sqlite3

    from local_search.storage import schema_init, search_get

    terms = query_terms(query)
    chunks = query_chunks(query)

    if not terms or not chunks:
        return []

    seed_needed = chunks_needed(len(chunks))

    scores: dict[str, PassageScore] = {}

    try:
        schema_init()

        for search_text in [query, *sorted(terms)]:
            for row in search_get(search_text, limit=limit * 4):
                url = url_normalize(str(row.get("url") or ""))

                if url is None:
                    continue

                text = " ".join(
                    str(row.get(key) or "")
                    for key in ("title", "url", "snippet")
                )
                scores[url] = max(
                    scores.get(url, PassageScore(0, 0, 0)),
                    passage_score(chunks, text),
                )
    except sqlite3.Error as exc:
        log_event(
            "discovery.known_sources.error",
            level="WARNING",
            query=query,
            event_outcome="failure",
            error_message=str(exc),
        )
        return []

    ranked = sorted(
        (url for url, score in scores.items() if score_relevant(chunks, score)),
        key=lambda url: scores[url],
        reverse=True,
    )
    seeds = ranked[:limit]

    log_event(
        "discovery.seeds",
        query=query,
        result_count=len(seeds),
        details={
            "words_looked_up": sorted(terms),
            "chunks": [list(chunk) for chunk in chunks],
            "chunks_needed": seed_needed,
            "candidates": [
                {
                    "url": url,
                    "chunks_covered": score.covered,
                    "seed": url in seeds,
                }
                for url, score in sorted(
                    scores.items(), key=lambda item: item[1], reverse=True
                )[: limit * 4]
            ],
        },
    )

    return seeds


def page_artifact_save(
    page: dict[str, Any],
    *,
    provenance: dict[str, Any],
    directory: Path,
) -> Path:
    """Save a fetched page with its discovery provenance."""
    directory.mkdir(parents=True, exist_ok=True)
    url_hash = hashlib.sha256(page["url"].encode("utf-8")).hexdigest()[:16]
    fetched_at = datetime.fromisoformat(page["fetched_at"])
    path = directory / (
        f"page_{url_hash}_{fetched_at.strftime('%Y%m%d%H%M%S')}.json"
    )

    artifact = {
        "artifact_type": "web_page",
        **page,
        "discovery": provenance,
    }
    path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    return path


def _default_indexer(path: Path) -> dict[str, Any]:
    from local_search.ingest import web_artifact_index
    from local_search.storage import schema_init

    schema_init()
    return web_artifact_index(path)


class _DiscoveryRun:
    """State for one query's discovery."""

    def __init__(
        self,
        provider: DiscoveryProvider,
        query: str,
        limit: int,
    ) -> None:
        self.provider = provider
        self.policy = provider.policy
        self.query = query
        self.limit = limit
        self.terms = query_terms(query)
        self.chunks = query_chunks(query)
        # A link is followed when its URL and text contain the question's
        # topic words: both of two, at least half of more. One word was
        # enough before, so a cat-jumping question would crawl every cat
        # page on a site.
        self.link_words = frozenset(word for chunk in self.chunks for word in chunk)
        self.link_words_needed = link_words_needed(len(self.link_words))
        self.started = provider.clock()
        self.frontier: list[_Candidate] = []
        self.queued: set[str] = set()
        self.fetched_pages = 0
        self.page_network_errors = 0
        self.last_fetch_network_error = False
        self.pages_per_host: dict[str, int] = {}
        self.sitemap_fetches: dict[str, int] = {}
        self.feed_fetches: dict[str, int] = {}
        self.expanded_origins: set[str] = set()
        self.seed_origins: set[str] = set()
        self.cross_site_pages = 0
        self.robots: dict[str, RobotsRules] = {}
        self.results: list[tuple[int, SearchProviderResult]] = []
        self.recorded_urls: set[str] = set()
        self.recorded_content: set[str] = set()
        self.sequence = 0

    # -- bounds -----------------------------------------------------------

    def time_left(self) -> float:
        return self.policy.max_run_seconds - (self.provider.clock() - self.started)

    def out_of_time(self) -> bool:
        return self.time_left() <= 0

    def request_timeout(self, origin: str, crawl_delay: float | None = None) -> float | None:
        """The timeout for a request now, or None when it would not finish in time.

        ``max_run_seconds`` was checked only between requests, so a run
        could overrun it by a whole request timeout (10 s) plus a crawl
        delay: "Windows 11 adoption rate" took 28.7 s. A request may now
        use only the time left after the wait for its site.
        """
        left = self.time_left() - self.provider.throttle.delay(origin, crawl_delay)

        if left < MIN_REQUEST_SECONDS:
            return None

        return min(self.policy.request_timeout_seconds, left)

    def done(self) -> bool:
        return (
            self.fetched_pages >= self.policy.max_pages
            or len(self.results) >= self.limit
            or self.out_of_time()
        )

    # -- fetching ---------------------------------------------------------

    def fetch(
        self,
        url: str,
        *,
        accept: str,
        media_types: frozenset[str],
        max_bytes: int,
        crawl_delay: float | None,
    ) -> FetchedResource | None:
        origin = url_origin(url)
        self.last_fetch_network_error = False
        timeout = self.request_timeout(origin, crawl_delay)

        if timeout is None:
            log_event("discovery.fetch.skip", url=url, event_outcome="out_of_time")
            return None

        self.provider.throttle.wait(origin, crawl_delay)

        try:
            return self.provider.fetcher(
                url,
                accept=accept,
                allowed_media_types=media_types,
                max_bytes=max_bytes,
                timeout_seconds=timeout,
            )
        except (WebFetchError, UnsafeUrlError, ValueError) as exc:
            # A page that answers with an HTTP error is not an outage;
            # only failures to get any answer count as one.
            self.last_fetch_network_error = (
                isinstance(exc, WebFetchError) and exc.status is None
            )
            log_event(
                "discovery.fetch.error",
                level="WARNING",
                url=url,
                event_outcome="failure",
                error_message=str(exc),
                error_type=type(exc).__name__,
            )
            return None

    def robots_get(self, url: str) -> RobotsRules:
        origin = url_origin(url)
        rules = self.robots.get(origin)

        if rules is not None:
            return rules

        timeout = self.request_timeout(origin)

        if timeout is None:
            # Out of time: fetch nothing from this site, and do not
            # remember it, since robots.txt was not read.
            return robots_rules_for_status(origin, None)

        self.provider.throttle.wait(origin)

        try:
            resource = self.provider.fetcher(
                robots_url(origin),
                accept="text/plain",
                allowed_media_types=frozenset({"text/plain"}),
                max_bytes=self.policy.robots_max_bytes,
                timeout_seconds=timeout,
            )
        except WebFetchError as exc:
            rules = robots_rules_for_status(origin, exc.status)
        except (UnsafeUrlError, ValueError):
            rules = robots_rules_for_status(origin, None)
        else:
            rules = robots_rules_parse(origin, resource.text())

        self.robots[origin] = rules
        return rules

    def allowed(self, url: str) -> tuple[bool, float | None]:
        rules = self.robots_get(url)

        if not rules.can_fetch(USER_AGENT_TOKEN, url):
            return False, None

        delay = rules.crawl_delay(USER_AGENT_TOKEN)

        if delay is not None and delay > self.policy.max_crawl_delay_seconds:
            return False, None

        return True, delay

    # -- frontier ---------------------------------------------------------

    def enqueue(
        self,
        url: str,
        *,
        score: int,
        depth: int,
        method: str,
        via: str | None,
    ) -> None:
        if url in self.queued or depth > self.policy.max_depth:
            return

        if domain_excluded(url, self.provider.excluded_domains):
            return

        if share_link(url):
            return

        self.queued.add(url)
        self.sequence += 1
        heapq.heappush(
            self.frontier,
            _Candidate(
                priority=(-score, self.sequence),
                url=url,
                depth=depth,
                method=method,
                via=via,
            ),
        )

    def candidates_enqueue(
        self,
        candidates: list[LinkCandidate],
        *,
        depth: int,
        method: str,
        via: str,
    ) -> None:
        for candidate in candidates:
            link_text = f"{candidate.url} {candidate.text}"
            found = len(self.link_words & {word_normalize(word) for word in text_words(link_text)})

            if found < self.link_words_needed:
                continue

            score = relevance_score(self.terms, link_text)

            if score > 0:
                self.enqueue(
                    candidate.url,
                    score=score,
                    depth=depth,
                    method=method,
                    via=via,
                )

    # -- site expansion ---------------------------------------------------

    def sitemaps_expand(self, origin: str, rules: RobotsRules) -> None:
        pending = list(rules.sitemaps) or [f"{origin}/sitemap.xml"]

        while pending:
            if (
                self.sitemap_fetches.get(origin, 0)
                >= self.policy.max_sitemap_fetches_per_host
                or self.out_of_time()
            ):
                return

            sitemap_url = pending.pop(0)

            if url_origin(sitemap_url) != origin:
                continue

            self.sitemap_fetches[origin] = (
                self.sitemap_fetches.get(origin, 0) + 1
            )
            resource = self.fetch(
                sitemap_url,
                accept="application/xml,text/xml;q=0.9",
                media_types=FEED_MEDIA_TYPES | frozenset({"text/plain"}),
                max_bytes=self.policy.xml_max_bytes,
                crawl_delay=rules.crawl_delay(USER_AGENT_TOKEN),
            )

            if resource is None:
                continue

            contents = sitemap_parse(
                resource.text(),
                max_urls=self.policy.max_sitemap_urls,
            )
            pending.extend(contents.sitemaps)
            self.candidates_enqueue(
                list(contents.pages),
                depth=1,
                method="sitemap",
                via=sitemap_url,
            )

    def feeds_expand(
        self,
        page_url: str,
        feed_urls: list[str],
        depth: int,
        rules: RobotsRules,
    ) -> None:
        origin = url_origin(page_url)

        for feed_url in feed_urls:
            if (
                self.feed_fetches.get(origin, 0)
                >= self.policy.max_feed_fetches_per_host
                or self.out_of_time()
            ):
                return

            if not rules.can_fetch(USER_AGENT_TOKEN, feed_url):
                continue

            self.feed_fetches[origin] = self.feed_fetches.get(origin, 0) + 1
            resource = self.fetch(
                feed_url,
                accept="application/rss+xml,application/atom+xml,"
                "application/xml;q=0.9",
                media_types=FEED_MEDIA_TYPES,
                max_bytes=self.policy.xml_max_bytes,
                crawl_delay=rules.crawl_delay(USER_AGENT_TOKEN),
            )

            if resource is None:
                continue

            self.candidates_enqueue(
                feed_parse(
                    resource.text(),
                    feed_url,
                    max_entries=self.policy.max_feed_entries,
                ),
                depth=depth + 1,
                method="feed",
                via=feed_url,
            )

    # -- pages ------------------------------------------------------------

    def page_visit(self, candidate: _Candidate) -> None:
        if self.out_of_time():
            return

        origin = url_origin(candidate.url)

        if self.pages_per_host.get(origin, 0) >= self.policy.max_pages_per_host:
            return

        cross_site = origin not in self.seed_origins

        if cross_site and self.cross_site_pages >= self.policy.max_cross_site_pages:
            return

        allowed, crawl_delay = self.allowed(candidate.url)

        if not allowed:
            log_event(
                "discovery.robots.skip",
                url=candidate.url,
                event_outcome="skipped",
            )
            return

        if origin not in self.expanded_origins:
            self.expanded_origins.add(origin)
            self.sitemaps_expand(origin, self.robots[origin])

        self.pages_per_host[origin] = self.pages_per_host.get(origin, 0) + 1

        if cross_site:
            self.cross_site_pages += 1

        resource = self.fetch(
            candidate.url,
            accept="text/html,text/plain;q=0.9",
            media_types=PAGE_MEDIA_TYPES,
            max_bytes=self.policy.page_max_bytes,
            crawl_delay=crawl_delay,
        )
        self.fetched_pages += 1

        if resource is None:
            if self.last_fetch_network_error:
                self.page_network_errors += 1
            return

        if resource.url in self.recorded_urls:
            return

        final_origin = url_origin(resource.url)

        if final_origin != origin:
            # Redirected to another site: that site's robots.txt applies.
            redirect_allowed, _delay = self.allowed(resource.url)

            if not redirect_allowed:
                return

        # Expand links before reading the page's text: a navigation page
        # with little text can still lead to relevant pages.
        if resource.media_type == "text/html" and candidate.depth < self.policy.max_depth:
            html_text = resource.text()
            self.feeds_expand(
                resource.url,
                html_feed_links_extract(html_text, resource.url),
                candidate.depth,
                self.robots[final_origin],
            )
            links = html_links_extract(html_text, resource.url)
            self.candidates_enqueue(
                links[: self.policy.max_links_per_page],
                depth=candidate.depth + 1,
                method="link",
                via=resource.url,
            )

        try:
            page = web_page_from_resource(resource)
        except WebFetchError:
            return

        self.page_record(candidate, page)

    def page_record(self, candidate: _Candidate, page: dict[str, Any]) -> None:
        self.recorded_urls.add(page["url"])
        passage, passage_text = best_passage(
            self.chunks,
            page["content_text"],
            title=page.get("title"),
        )
        found, missing = chunk_words_found(self.chunks, passage_text)
        verdict = {
            "title": (page.get("title") or "").strip(),
            "method": candidate.method,
            "via": candidate.via,
            "depth": candidate.depth,
            "chunks_covered": passage.covered,
            "chunks_needed": chunks_needed(len(self.chunks)),
            "names_required": sorted(
                word for words in chunk_key_words(self.chunks).values() for word in words
            ),
            "words_found": found,
            "words_missing": missing,
        }

        if not score_relevant(self.chunks, passage, title=verdict["title"]):
            log_event(
                "discovery.page",
                url=page["url"],
                event_outcome="not_relevant",
                details=verdict,
            )
            return

        # Rank by chunks covered, then by chunk words present.
        score = passage.covered * 100 + passage.matched

        # The same page is often reachable under several URLs, such as
        # ?orderby= or ?page= variants; keep only the first copy.
        content_hash = hashlib.sha256(
            page["content_text"].encode("utf-8")
        ).hexdigest()

        if content_hash in self.recorded_content:
            log_event(
                "discovery.page",
                url=page["url"],
                event_outcome="duplicate",
                details=verdict,
            )
            return

        self.recorded_content.add(content_hash)
        log_event(
            "discovery.page", url=page["url"], event_outcome="kept", details=verdict
        )

        provenance = {
            "method": candidate.method,
            "via": candidate.via,
            "query": self.query,
            "depth": candidate.depth,
            "discovered_at": page["fetched_at"],
        }

        try:
            path = page_artifact_save(
                page,
                provenance=provenance,
                directory=self.provider.page_dir,
            )
        except OSError as exc:
            log_event(
                "discovery.page.save_error",
                level="WARNING",
                url=page["url"],
                event_outcome="failure",
                error_message=str(exc),
            )
        else:
            try:
                self.provider.indexer(path)
            except Exception as exc:  # noqa: BLE001 - keep the artifact
                log_event(
                    "discovery.page.index_error",
                    level="WARNING",
                    path=str(path),
                    event_outcome="failure",
                    error_message=str(exc),
                )

        title = (page.get("title") or "").strip()
        snippet = snippet_select(
            self.chunks,
            page["content_text"],
            self.policy.snippet_max_chars,
            title=title,
        )
        self.results.append(
            (
                score,
                SearchProviderResult(
                    title=title or page["url"],
                    url=page["url"],
                    snippet=snippet,
                    published=page.get("published"),
                ),
            )
        )

    # -- run --------------------------------------------------------------

    def run(self) -> SearchProviderResponse:
        seeds = self.provider.known_sources(
            self.query,
            self.policy.max_known_sources,
        )

        for seed in seeds:
            self.seed_origins.add(url_origin(seed))
            # Known sources are refreshed first, whatever their URL says.
            self.enqueue(
                seed,
                score=len(self.terms) + 1,
                depth=0,
                method="known_source",
                via=None,
            )

        while self.frontier and not self.done():
            self.page_visit(heapq.heappop(self.frontier))

        log_event(
            "discovery.done",
            query=self.query,
            result_count=len(self.results),
            event_outcome="results" if self.results else "zero_results",
        )

        if self.results:
            ranked = sorted(
                self.results,
                key=lambda item: item[0],
                reverse=True,
            )
            return SearchProviderResponse(
                provider=self.provider.name,
                query=self.query,
                outcome="results",
                results=tuple(result for _, result in ranked[: self.limit]),
            )

        if (
            self.fetched_pages > 0
            and self.page_network_errors == self.fetched_pages
        ):
            return SearchProviderResponse(
                provider=self.provider.name,
                query=self.query,
                outcome="unavailable",
                error_code="all_fetches_failed",
                message=(
                    f"all {self.fetched_pages} discovery page fetches "
                    "failed to connect"
                ),
            )

        return SearchProviderResponse(
            provider=self.provider.name,
            query=self.query,
            outcome="zero_results",
        )


class DiscoveryProvider:
    """Search provider that discovers pages by crawling from known sources."""

    name = DISCOVERY_PROVIDER_NAME
    requires_network = True
    coverage = "familiar"

    def __init__(
        self,
        *,
        policy: DiscoveryPolicy | None = None,
        fetcher: Fetcher | None = None,
        known_sources: KnownSources | None = None,
        indexer: Indexer | None = None,
        page_dir: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        excluded_domains: Sequence[str] = (),
    ) -> None:
        self.policy = policy or DiscoveryPolicy()
        # Never fetched, so excluded sites cost no requests.
        self.excluded_domains = tuple(excluded_domains)
        self.fetcher = fetcher or partial(
            web_resource_fetch,
            user_agent=USER_AGENT,
        )
        self.known_sources = known_sources or known_source_urls_from_index
        self.indexer = indexer or _default_indexer
        self.page_dir = page_dir or (WEB_ARTIFACTS_DIR / "pages")
        self.clock = clock
        self.throttle = HostThrottle(
            min_interval_seconds=self.policy.min_request_interval_seconds,
            clock=clock,
            sleep=sleep,
        )

    def search(self, query: str, *, limit: int) -> SearchProviderResponse:
        return _DiscoveryRun(self, query, limit).run()
