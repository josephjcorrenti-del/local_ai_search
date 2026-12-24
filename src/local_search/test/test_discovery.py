from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from local_search.discovery import (
    DiscoveryPolicy,
    DiscoveryProvider,
    HostThrottle,
    _DiscoveryRun,
    query_terms,
    snippet_select,
)
from local_search.outcome_cache import OutcomeCache
from local_search.query_relevance import query_chunks
from local_search.provider_state import ProviderStateStore
from local_search.retrieval_chain import retrieve
from local_search.url_safety import UnsafeUrlError
from local_search.web_page import FetchedResource, WebFetchError


QUERY = "python 3.14 release"

NEWS_HOME = """
<html><head><title>News: Python</title>
<link rel="alternate" type="application/rss+xml" href="/feed.xml">
</head><body>
<p>Python news hub.</p>
<a href="/python/3-14-release">Python 3.14 release announced</a>
<a href="/sports">Sports scores</a>
<a href="/private/python-release">Python release draft</a>
<a href="https://docs.test/whatsnew/python-3.14">What's new in Python 3.14</a>
</body></html>
"""


def html(title: str, body: str) -> tuple[str, str]:
    return (f"<html><head><title>{title}</title></head><body>{body}</body></html>", "text/html")


def default_site() -> dict[str, object]:
    return {
        "https://news.test/robots.txt": (
            "User-agent: *\nDisallow: /private/\n"
            "Sitemap: https://news.test/sitemap.xml\n",
            "text/plain",
        ),
        "https://news.test/sitemap.xml": (
            "<urlset><url><loc>https://news.test/python/release-changelog</loc></url>"
            "<url><loc>https://news.test/gardening</loc></url></urlset>",
            "application/xml",
        ),
        "https://news.test/feed.xml": (
            "<rss><channel><item><title>Python 3.14 release candidate</title>"
            "<link>https://news.test/python/rc</link></item></channel></rss>",
            "application/rss+xml",
        ),
        "https://news.test/python": (NEWS_HOME, "text/html"),
        "https://news.test/python/3-14-release": html(
            "Python 3.14 release",
            "<p>Python 3.14 was released on October 7.</p>",
        ),
        "https://news.test/python/release-changelog": html(
            "Changelog", "<p>The Python 3.14 release changelog.</p>"
        ),
        "https://news.test/python/rc": html(
            "RC", "<p>Python 3.14 release candidate notes.</p>"
        ),
        "https://news.test/private/python-release": html(
            "Private", "<p>Python 3.14 release secret.</p>"
        ),
        "https://news.test/sports": html("Sports", "<p>Scores.</p>"),
        "https://docs.test/robots.txt": WebFetchError("not found", status=404),
        "https://docs.test/sitemap.xml": WebFetchError("not found", status=404),
        "https://docs.test/whatsnew/python-3.14": html(
            "What's New In Python 3.14",
            "<p>This article explains the new features in Python 3.14 release.</p>",
        ),
    }


class FakeWeb:
    """In-memory web: URL -> (body, media type) or an exception."""

    def __init__(self, site: dict[str, object]) -> None:
        self.site = site
        self.requests: list[str] = []

    def __call__(
        self,
        url: str,
        *,
        accept: str,
        allowed_media_types,
        max_bytes: int,
        timeout_seconds: float,
    ) -> FetchedResource:
        self.requests.append(url)
        entry = self.site.get(url)

        if entry is None:
            raise WebFetchError(f"HTTP 404: {url}", status=404)

        if isinstance(entry, Exception):
            raise entry

        body, media_type = entry

        if media_type not in allowed_media_types:
            raise WebFetchError(f"unsupported type {media_type}")

        return FetchedResource(
            url=url,
            content_type=media_type,
            media_type=media_type,
            body=body.encode("utf-8"),
        )


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def make_provider(tmp_path: Path):
    def build(
        site: dict[str, object] | None = None,
        *,
        seeds: list[str] | None = None,
        policy: DiscoveryPolicy | None = None,
        indexer=None,
    ):
        web = FakeWeb(site if site is not None else default_site())
        clock = FakeClock()
        indexed: list[Path] = []

        def record_index(path: Path) -> dict:
            indexed.append(path)
            return {"status": "indexed"}

        provider = DiscoveryProvider(
            policy=policy or DiscoveryPolicy(),
            fetcher=web,
            known_sources=lambda query, limit: list(
                seeds if seeds is not None else ["https://news.test/python"]
            )[:limit],
            indexer=indexer or record_index,
            page_dir=tmp_path / "pages",
            clock=clock,
            sleep=clock.sleep,
        )
        provider.web = web
        provider.fake_clock = clock
        provider.indexed = indexed
        return provider

    return build


def page_artifacts(directory: Path) -> dict[str, dict]:
    return {
        artifact["url"]: artifact
        for artifact in (
            json.loads(path.read_text(encoding="utf-8"))
            for path in directory.glob("page_*.json")
        )
    }


def test_query_terms_drop_stopwords_but_keep_numbers() -> None:
    assert query_terms("What is the latest Python 3.14 release?") == {
        "python", "3", "14", "release",
    }


def test_snippet_select_picks_most_relevant_line() -> None:
    terms = query_chunks(QUERY)
    text = "Welcome\nPython 3.14 release notes are here\nPython docs"

    assert snippet_select(terms, text, 400) == "Python 3.14 release notes are here"
    assert snippet_select(terms, text, 10) == "Python..."


def test_snippet_select_skips_line_repeating_the_title() -> None:
    terms = query_chunks(QUERY)
    text = "Python 3.14 release\nPython 3.14 was released in October"

    assert snippet_select(terms, text, 400, title="Python 3.14 release") == (
        "Python 3.14 was released in October"
    )
    assert snippet_select(terms, "Python 3.14 release", 400,
                          title="Python 3.14 release") == "Python 3.14 release"


def test_discovers_through_known_source_sitemap_feed_and_links(
    make_provider, tmp_path: Path
) -> None:
    provider = make_provider()

    response = provider.search(QUERY, limit=10)

    assert response.outcome == "results"
    urls = {result.url for result in response.results}
    assert urls == {
        "https://news.test/python",
        "https://news.test/python/3-14-release",
        "https://news.test/python/release-changelog",
        "https://news.test/python/rc",
        "https://docs.test/whatsnew/python-3.14",
    }

    artifacts = page_artifacts(tmp_path / "pages")
    methods = {url: a["discovery"]["method"] for url, a in artifacts.items()}

    assert methods == {
        "https://news.test/python": "known_source",
        "https://news.test/python/3-14-release": "link",
        "https://news.test/python/release-changelog": "sitemap",
        "https://news.test/python/rc": "feed",
        "https://docs.test/whatsnew/python-3.14": "link",
    }
    assert artifacts["https://news.test/python/rc"]["discovery"]["via"] == (
        "https://news.test/feed.xml"
    )
    assert artifacts["https://news.test/python"]["discovery"]["query"] == QUERY
    assert all(a["artifact_type"] == "web_page" for a in artifacts.values())
    assert len(provider.indexed) == 5


def test_results_are_fetched_live_and_ranked_by_relevance(make_provider) -> None:
    response = make_provider().search(QUERY, limit=2)

    assert len(response.results) == 2
    assert all("3" in r.snippet and "14" in r.snippet for r in response.results)


def test_robots_disallow_and_irrelevant_links_are_not_fetched(make_provider) -> None:
    provider = make_provider()
    provider.search(QUERY, limit=10)

    assert "https://news.test/private/python-release" not in provider.web.requests
    assert "https://news.test/sports" not in provider.web.requests
    assert "https://news.test/gardening" not in provider.web.requests


def test_robots_is_fetched_once_per_site(make_provider) -> None:
    provider = make_provider()
    provider.search(QUERY, limit=10)

    assert provider.web.requests.count("https://news.test/robots.txt") == 1
    assert provider.web.requests.count("https://docs.test/robots.txt") == 1


def test_site_with_failing_robots_is_skipped(make_provider) -> None:
    site = default_site()
    site["https://news.test/robots.txt"] = WebFetchError("HTTP 503", status=503)
    provider = make_provider(site)

    response = provider.search(QUERY, limit=10)

    assert response.outcome == "zero_results"
    assert provider.web.requests == ["https://news.test/robots.txt"]


def test_requests_to_one_site_respect_crawl_delay(make_provider) -> None:
    site = default_site()
    site["https://news.test/robots.txt"] = (
        "User-agent: *\nCrawl-delay: 3\n", "text/plain"
    )
    provider = make_provider(site)
    provider.search(QUERY, limit=10)

    news_sleeps = provider.fake_clock.sleeps

    assert news_sleeps
    assert max(news_sleeps) == pytest.approx(3.0)


def test_site_with_excessive_crawl_delay_is_skipped(make_provider) -> None:
    site = default_site()
    site["https://news.test/robots.txt"] = (
        "User-agent: *\nCrawl-delay: 60\n", "text/plain"
    )
    provider = make_provider(site)

    response = provider.search(QUERY, limit=10)

    assert response.outcome == "zero_results"
    assert "https://news.test/python" not in provider.web.requests


def test_host_throttle_spaces_requests_per_origin() -> None:
    clock = FakeClock()
    throttle = HostThrottle(1.0, clock=clock, sleep=clock.sleep)

    throttle.wait("https://a.test")
    throttle.wait("https://b.test")
    throttle.wait("https://a.test")
    clock.now += 5
    throttle.wait("https://a.test")

    assert clock.sleeps == [1.0]


@pytest.mark.parametrize(
    ("policy", "expected_max_pages"),
    [
        (DiscoveryPolicy(max_pages=2), 2),
        (DiscoveryPolicy(max_pages_per_host=1, max_cross_site_pages=0), 1),
        (DiscoveryPolicy(max_depth=0), 1),
    ],
)
def test_discovery_bounds_limit_pages_fetched(
    make_provider, tmp_path: Path, policy, expected_max_pages
) -> None:
    provider = make_provider(policy=policy)
    provider.search(QUERY, limit=10)

    page_requests = [
        url for url in provider.web.requests
        if not url.endswith((".txt", ".xml"))
    ]

    assert len(page_requests) == expected_max_pages


def test_cross_site_expansion_is_bounded(make_provider) -> None:
    provider = make_provider(policy=DiscoveryPolicy(max_cross_site_pages=0))
    response = provider.search(QUERY, limit=10)

    assert "https://docs.test/whatsnew/python-3.14" not in provider.web.requests
    assert all(r.url.startswith("https://news.test/") for r in response.results)


def test_run_time_budget_stops_discovery(make_provider) -> None:
    policy = DiscoveryPolicy(max_run_seconds=1.5, min_request_interval_seconds=1.0)
    provider = make_provider(policy=policy)
    provider.search(QUERY, limit=10)

    assert len(provider.web.requests) < 6


def test_slow_pages_cannot_overrun_the_time_budget(make_provider) -> None:
    # Every request takes 3 s. Before, the budget was checked only between
    # requests, so a run could end a whole request timeout late (28.7 s
    # for a 30 s budget plus waits).
    policy = DiscoveryPolicy(
        max_run_seconds=8.0, request_timeout_seconds=10.0, min_request_interval_seconds=1.0
    )
    provider = make_provider(policy=policy)
    clock = provider.fake_clock
    web = provider.fetcher
    started: list[tuple[float, float]] = []

    def slow(url, **kwargs):
        started.append((clock.now, kwargs["timeout_seconds"]))
        clock.now += min(3.0, kwargs["timeout_seconds"])
        return web(url, **kwargs)

    provider.fetcher = slow
    provider.search(QUERY, limit=10)

    assert started
    # Each request may use only the time left, and none starts with less
    # than a second left.
    assert all(at + timeout <= 8.0 for at, timeout in started)
    assert all(8.0 - at >= 1.0 for at, _ in started)
    assert clock.now <= 8.0


def test_robots_is_not_fetched_without_time_left(make_provider) -> None:
    provider = make_provider(policy=DiscoveryPolicy(max_run_seconds=2.0))
    run = _DiscoveryRun(provider, QUERY, 5)
    provider.fake_clock.now += 1.5

    rules = run.robots_get("https://news.test/python")

    assert rules.disallow_all
    assert provider.web.requests == []
    # Not remembered: a later run reads robots.txt normally.
    assert run.robots == {}


def test_no_known_sources_returns_zero_results(make_provider) -> None:
    provider = make_provider(seeds=[])

    response = provider.search(QUERY, limit=5)

    assert response.outcome == "zero_results"
    assert provider.web.requests == []


def test_network_failure_on_every_page_reports_unavailable(make_provider) -> None:
    site = {
        "https://news.test/robots.txt": WebFetchError("not found", status=404),
        "https://news.test/python": WebFetchError("connection refused"),
    }
    response = make_provider(site).search(QUERY, limit=5)

    assert response.outcome == "unavailable"
    assert response.error_code == "all_fetches_failed"


def test_missing_page_is_not_an_outage(make_provider) -> None:
    site = {"https://news.test/robots.txt": WebFetchError("nf", status=404)}
    response = make_provider(site).search(QUERY, limit=5)

    assert response.outcome == "zero_results"


def test_unsafe_urls_are_skipped(make_provider) -> None:
    site = default_site()
    site["https://docs.test/whatsnew/python-3.14"] = UnsafeUrlError("private")
    response = make_provider(site).search(QUERY, limit=10)

    assert response.outcome == "results"
    assert "https://docs.test/whatsnew/python-3.14" not in {
        r.url for r in response.results
    }


def test_indexing_failure_keeps_results_and_artifacts(
    make_provider, tmp_path: Path
) -> None:
    def failing_indexer(path: Path) -> dict:
        raise RuntimeError("database locked")

    response = make_provider(indexer=failing_indexer).search(QUERY, limit=10)

    assert response.outcome == "results"
    assert len(page_artifacts(tmp_path / "pages")) == len(response.results)


def test_chain_reports_familiar_coverage(
    make_provider, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("LOCAL_SEARCH_DISABLE_NETWORK", raising=False)

    result = retrieve(
        QUERY,
        [make_provider()],
        now=datetime(2026, 12, 21, tzinfo=timezone.utc),
        state_store=ProviderStateStore(tmp_path / "state.json"),
        cache=OutcomeCache(tmp_path / "cache.json"),
        artifact_dir=tmp_path / "web",
        indexer=lambda path: {"status": "indexed"},
    )

    assert result.status == "fresh"
    assert result.coverage == "familiar"
    assert "already known" in result.warnings[0]


def test_chain_skips_discovery_when_network_is_disabled(
    make_provider, tmp_path: Path
) -> None:
    provider = make_provider()

    result = retrieve(
        QUERY,
        [provider],
        now=datetime(2026, 12, 21, tzinfo=timezone.utc),
        state_store=ProviderStateStore(tmp_path / "state.json"),
        cache=OutcomeCache(tmp_path / "cache.json"),
        artifact_dir=tmp_path / "web",
    )

    assert result.attempts[0].outcome == "skipped_network_disabled"
    assert provider.web.requests == []


def test_known_sources_come_from_the_index(tmp_path: Path) -> None:
    from local_search.discovery import known_source_urls_from_index
    from local_search.ingest import web_artifact_index
    from local_search.provider_contract import (
        SearchProviderResponse,
        SearchProviderResult,
    )
    from local_search.search_artifacts import search_artifact_save
    from local_search.storage import schema_init

    schema_init()
    response = SearchProviderResponse(
        provider="fake",
        query="python release",
        outcome="results",
        results=(
            SearchProviderResult(
                title="Python 3.14 release",
                url="https://news.test/python/3-14-release",
                snippet="Python 3.14 release notes",
            ),
            SearchProviderResult(
                title="Gardening",
                url="https://garden.test/roses",
                snippet="How to prune roses",
            ),
        ),
    )
    path = search_artifact_save(
        response,
        directory=tmp_path,
        fetched_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
    )
    web_artifact_index(path)

    exact = known_source_urls_from_index("python 3.14 release", 5)
    partial = known_source_urls_from_index(
        "what changed in the python 3.14 release schedule", 5
    )

    assert "https://news.test/python/3-14-release" in exact
    assert "https://garden.test/roses" not in exact
    # A seed must cover the question like evidence does: this page says
    # nothing about what "changed", so it is not a starting point.
    assert "https://news.test/python/3-14-release" not in partial
    assert "https://garden.test/roses" not in partial


def test_navigation_page_without_text_still_expands_links(make_provider) -> None:
    site = default_site()
    site["https://news.test/python"] = (
        '<html><body><a href="/python/3-14-release">Python 3.14 release</a>'
        "</body></html>",
        "text/html",
    )

    response = make_provider(site).search(QUERY, limit=10)

    assert "https://news.test/python/3-14-release" in {
        r.url for r in response.results
    }


class RedirectingWeb(FakeWeb):
    """Serves one URL from a different final URL, like an HTTP redirect."""

    def __init__(self, site, redirects: dict[str, str]) -> None:
        super().__init__(site)
        self.redirects = redirects

    def __call__(self, url: str, **kwargs) -> FetchedResource:
        target = self.redirects.get(url)

        if target is None:
            return super().__call__(url, **kwargs)

        resource = super().__call__(target, **kwargs)
        return FetchedResource(
            url=target,
            content_type=resource.content_type,
            media_type=resource.media_type,
            body=resource.body,
        )


def test_redirect_target_site_robots_is_honored(make_provider) -> None:
    site = default_site()
    site["https://blocked.test/robots.txt"] = ("User-agent: *\nDisallow: /\n", "text/plain")
    site["https://blocked.test/python-3.14-release"] = html(
        "Blocked", "<p>Python 3.14 release mirror.</p>"
    )
    provider = make_provider(site)
    provider.fetcher = RedirectingWeb(
        site,
        {"https://news.test/python/3-14-release": "https://blocked.test/python-3.14-release"},
    )

    response = provider.search(QUERY, limit=10)

    urls = {r.url for r in response.results}
    assert "https://blocked.test/python-3.14-release" not in urls
    assert "https://blocked.test/robots.txt" in provider.fetcher.requests


def test_redirect_to_already_recorded_page_is_not_duplicated(make_provider) -> None:
    site = default_site()
    provider = make_provider(site)
    provider.fetcher = RedirectingWeb(
        site,
        {"https://news.test/python/rc": "https://news.test/python/3-14-release"},
    )

    response = provider.search(QUERY, limit=10)
    urls = [r.url for r in response.results]

    assert len(urls) == len(set(urls))


def test_pages_mentioning_too_few_query_words_are_not_results(make_provider) -> None:
    site = default_site()
    site["https://news.test/python/3-14-release"] = html(
        "Python tips", "<p>Python packaging tips for beginners.</p>"
    )

    response = make_provider(site).search(QUERY, limit=10)

    # "python" alone is 1 of 4 query words; at least 2 are required.
    assert "https://news.test/python/3-14-release" not in {
        r.url for r in response.results
    }


def test_same_page_under_two_urls_is_one_result(make_provider) -> None:
    site = default_site()
    site["https://news.test/python"] = (
        NEWS_HOME.replace(
            "</body>",
            '<a href="/python/3-14-release?orderby=helpful">Python 3.14 release (sorted)</a></body>',
        ),
        "text/html",
    )
    site["https://news.test/python/3-14-release?orderby=helpful"] = site[
        "https://news.test/python/3-14-release"
    ]

    response = make_provider(site).search(QUERY, limit=10)
    urls = [r.url for r in response.results]

    assert "https://news.test/python/3-14-release" in urls
    assert "https://news.test/python/3-14-release?orderby=helpful" not in urls


def test_short_question_must_match_every_word() -> None:
    from local_search.query_relevance import text_relevant

    springtails = "Springtails do not bite humans or pets, nor spread disease."

    assert not text_relevant("how many presidents had pets?", springtails, title="Springtails")


def test_scattered_words_across_a_page_do_not_add_up() -> None:
    from local_search.query_relevance import text_relevant

    query = "who won the 2026 fifa world cup final"
    tea_page = (
        "The best teas in the world for health.\n"
        "Pour a cup of Gyokuro and enjoy.\n"
        "December 16, 2026"
    )
    match_report = "Argentina won the 2026 FIFA World Cup final in New Jersey."

    assert not text_relevant(query, tea_page, title="Tea brands")
    assert text_relevant(query, match_report, title="Match report")


def test_title_counts_together_with_a_passage() -> None:
    from local_search.query_relevance import text_relevant

    assert text_relevant(
        "who won the 2026 fifa world cup final",
        "Argentina won on penalties.\nThe final was close.",
        title="2026 FIFA World Cup final",
    )


def test_discovery_skips_excluded_domains(make_provider) -> None:
    site = default_site()
    provider = make_provider(site)
    provider.excluded_domains = ("news.test",)

    response = provider.search(QUERY, limit=10)

    assert not any("news.test" in request for request in provider.web.requests)
    assert all("news.test" not in result.url for result in response.results)


def test_discovery_rejects_page_with_only_scattered_matches(make_provider) -> None:
    site = default_site()
    site["https://news.test/python/3-14-release"] = html(
        "Snake care",
        "<p>Python snakes need warm tanks.</p><p>Release dates for pet stores.</p>"
        "<p>Our guide was updated 14 times.</p>",
    )

    response = make_provider(site).search(QUERY, limit=10)

    assert "https://news.test/python/3-14-release" not in {
        r.url for r in response.results
    }


def test_snippet_is_the_line_that_makes_the_page_relevant_with_its_title() -> None:
    from local_search.query_relevance import text_relevant

    question = "where do i find oak trees in Minecraft?"
    text = "Welcome to our Minecraft guides.\nOak trees grow in forests and plains."
    snippet = snippet_select(query_chunks(question), text, 400, title="Minecraft biomes")

    assert snippet == "Oak trees grow in forests and plains."
    assert text_relevant(question, snippet, title="Minecraft biomes")


DIG_MINECRAFT_PAGE = "\n".join([
    "How to make Oak Log in Minecraft",
    "Dig Minecraft",
    "Home",
    "Materials",
    "Minecraft Basics",
    "This Minecraft tutorial explains how to get an oak log with screenshots.",
    "In Minecraft, an oak log is an item that you can not make with a crafting table.",
    "Instead, you need to find and gather this item from oak trees.",
    "Supported Platforms",
    "Java Edition (PC/Mac) Yes",
])


def test_snippet_skips_navigation_when_the_title_covers_the_question() -> None:
    """Regression: every line tied with the title, so "Dig Minecraft" won."""
    question = "Where do i find oak logs in minecraft?"

    snippet = snippet_select(
        query_chunks(question),
        DIG_MINECRAFT_PAGE,
        800,
        title="How to make Oak Log in Minecraft",
    )

    assert snippet.startswith("This Minecraft tutorial explains how to get an oak log")
    assert "find and gather this item from oak trees" in snippet
    assert "Dig Minecraft" not in snippet
    assert "Supported Platforms" not in snippet


def test_snippet_passage_stays_within_max_chars() -> None:
    question = "Where do i find oak logs in minecraft?"
    chunks = query_chunks(question)

    snippet = snippet_select(chunks, DIG_MINECRAFT_PAGE, 160, title="How to make Oak Log in Minecraft")

    assert len(snippet) <= 160
    assert snippet.startswith("This Minecraft tutorial")


def test_snippet_prefers_line_that_covers_the_question_on_its_own() -> None:
    question = "Where do i find oak logs in minecraft?"
    text = "\n".join([
        "Our Minecraft guides are written by long time players.",
        "You get oak logs by chopping the trunk of an oak tree.",
    ])

    snippet = snippet_select(query_chunks(question), text, 60, title="Oak logs in Minecraft")

    assert snippet == "You get oak logs by chopping the trunk of an oak tree."


def test_snippet_keeps_a_short_line_when_only_it_is_relevant() -> None:
    """The result filter judges title + snippet, so relevance comes first."""
    from local_search.query_relevance import text_relevant

    question = "what is the latest Python 3.14 release?"
    text = "Welcome to our website, we write about many things.\nPython 3.14 release notes"

    snippet = snippet_select(query_chunks(question), text, 800, title="News")

    assert snippet == "Python 3.14 release notes"
    assert text_relevant(question, snippet, title="News")


@pytest.mark.parametrize(
    ("url", "is_share"),
    [
        ("https://www.facebook.com/sharer/sharer.php?u=https://news.test/a", True),
        ("https://x.com/intent/tweet?url=https://news.test/a", True),
        ("https://www.linkedin.com/shareArticle?url=https://news.test/a", True),
        ("https://reddit.com/submit?url=https://news.test/a", True),
        ("https://news.test/share/abc", True),
        ("https://news.test/python/3-14-release", False),
        ("https://news.test/shared-hosting-guide", False),
    ],
)
def test_share_link(url, is_share) -> None:
    from local_search.discovery import share_link

    assert share_link(url) is is_share


def test_discovery_does_not_follow_share_links(make_provider) -> None:
    from local_search.discovery import share_link

    share_url = "https://news.test/share/python-3-14-release"
    site = default_site()
    site["https://news.test/python/3-14-release"] = html(
        "Python 3.14 release",
        "<p>Python 3.14 was released on October 7.</p>"
        f'<a href="{share_url}">Share the Python 3.14 release</a>',
    )
    site[share_url] = html("Share", "<p>Share the Python 3.14 release with friends.</p>")
    provider = make_provider(site)

    response = provider.search(QUERY, limit=10)

    assert "https://news.test/python/3-14-release" in provider.web.requests
    assert share_url not in provider.web.requests
    assert not any(share_link(result.url) for result in response.results)


def test_config_excludes_ai_assistant_sites() -> None:
    """Regression: discovery returned a "share to ChatGPT" link as evidence."""
    from local_search.provider_config import retrieval_settings_load

    settings = retrieval_settings_load()

    for domain in ("chatgpt.com", "claude.ai", "perplexity.ai", "gemini.google.com"):
        assert domain in settings.excluded_domains


def test_each_fetched_page_is_logged_with_its_verdict(make_provider, test_run_logs) -> None:
    """`trace` shows why each page was kept or rejected."""
    from local_search.trace import trace_lines
    import json

    site = default_site()
    site["https://news.test/python/3-14-release"] = html(
        "Python tips", "<p>Python packaging tips for beginners.</p>"
    )

    make_provider(site).search(QUERY, limit=10)

    log = test_run_logs / "local_search.log"
    pages = [
        event
        for event in map(json.loads, log.read_text(encoding="utf-8").splitlines())
        if event["event"] == "discovery.page"
    ]
    rejected = next(
        event for event in pages
        if event["params"]["url"] == "https://news.test/python/3-14-release"
    )

    assert rejected["event_outcome"] == "not_relevant"
    assert rejected["details"]["words_found"] == ["python"]
    assert "release" in rejected["details"]["words_missing"]
    assert any(event["event_outcome"] == "kept" for event in pages)

    # The page events render without a retrieval.start (discovery alone).
    lines = trace_lines(QUERY, [{"event": "retrieval.start", "params": {"query": QUERY}}, *pages,
                                {"event": "retrieval.done", "event_outcome": "fresh"}])
    assert any(line.startswith("  rejected news.test/python/3-14-release") for line in lines)


def test_seed_choice_is_logged(tmp_path: Path, test_run_logs) -> None:
    import json

    from local_search.discovery import known_source_urls_from_index
    from local_search.storage import schema_init

    schema_init()
    known_source_urls_from_index("how high can a cat jump", 5)

    events = [
        json.loads(line)
        for line in (test_run_logs / "local_search.log").read_text(encoding="utf-8").splitlines()
    ]
    seeds = [event for event in events if event["event"] == "discovery.seeds"]

    assert seeds[-1]["details"]["words_looked_up"] == ["cat", "high", "jump"]
    assert seeds[-1]["details"]["candidates"] == []


def test_links_need_the_question_words_to_be_followed(make_provider) -> None:
    from local_search.discovery import link_words_needed

    assert [link_words_needed(n) for n in range(0, 6)] == [1, 1, 2, 2, 2, 3]

    site = default_site()
    site["https://news.test/python/3-14-release"] = html(
        "Python 3.14 release",
        '<p>Python 3.14 release notes.</p><a href="/python/tips">Python tips</a>',
    )
    site["https://news.test/python/tips"] = html("Python tips", "<p>Python 3.14 release tips.</p>")

    response = make_provider(site).search(QUERY, limit=10)

    # "Python tips" has 1 of the 4 topic words (python, 3, 14, release).
    assert "https://news.test/python/tips" not in {r.url for r in response.results}
