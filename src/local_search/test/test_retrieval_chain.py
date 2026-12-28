import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from local_search.outcome_cache import OutcomeCache, OutcomeCachePolicy
from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
)
from local_search.provider_state import (
    ProviderHealthPolicy,
    ProviderStateStore,
)
from local_search.retrieval_chain import retrieve
from local_search.search_artifacts import search_artifact_save


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
QUERY = "python release"


class FakeProvider:
    """Returns scripted outcomes and counts calls."""

    def __init__(
        self,
        name: str,
        *outcomes: str | Exception,
        requires_network: bool = False,
        **fields,
    ) -> None:
        self.name = name
        self.requires_network = requires_network
        self.outcomes = list(outcomes)
        self.fields = fields
        self.calls = 0

    def search(self, query: str, *, limit: int) -> SearchProviderResponse:
        self.calls += 1
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]

        if isinstance(outcome, Exception):
            raise outcome

        if outcome == "results":
            return SearchProviderResponse(
                provider=self.name,
                query=query,
                outcome="results",
                results=(
                    SearchProviderResult(
                        title=f"{self.name} result",
                        url=f"https://{self.name}.test/",
                        snippet="Python 3.14 was released.",
                    ),
                ),
            )

        if outcome == "zero_results":
            return SearchProviderResponse(self.name, query, "zero_results")

        return SearchProviderResponse(
            provider=self.name,
            query=query,
            outcome=outcome,
            error_code=outcome,
            message=f"{self.name} {outcome}",
            **self.fields,
        )


@pytest.fixture
def chain(tmp_path: Path):
    """Run retrieve() with isolated state, cache, and artifact directory."""
    indexed: list[Path] = []

    def indexer(path: Path) -> dict:
        indexed.append(path)
        return {"status": "indexed"}

    def run(providers, *, now: datetime = NOW, **overrides):
        options = {
            "now": now,
            "state_store": ProviderStateStore(tmp_path / "state.json"),
            "cache": OutcomeCache(tmp_path / "cache.json"),
            "health_policy": ProviderHealthPolicy(
                failure_threshold=2,
                circuit_open_seconds=600,
                backoff_base_seconds=30,
                backoff_max_seconds=60,
                quota_cooldown_seconds=3_600,
            ),
            "cache_policy": OutcomeCachePolicy(
                results_seconds=3_600,
                zero_results_seconds=300,
                failure_seconds=10,
            ),
            "artifact_dir": tmp_path / "web",
            "indexer": indexer,
        }
        options.update(overrides)
        return retrieve(QUERY, providers, **options)

    run.indexed = indexed
    run.artifact_dir = tmp_path / "web"
    return run


def test_first_provider_with_results_wins_and_is_saved_and_indexed(chain) -> None:
    first = FakeProvider("first", "results")
    second = FakeProvider("second", "results")

    result = chain([first, second])

    assert result.status == "fresh"
    assert result.provider == "first"
    assert result.results[0].url == "https://first.test/"
    assert result.artifact_path is not None and result.artifact_path.exists()
    assert result.index_status == "indexed"
    assert chain.indexed == [result.artifact_path]
    assert second.calls == 0


def test_falls_back_automatically_through_each_failure_kind(chain) -> None:
    providers = [
        FakeProvider("rate", "rate_limited"),
        FakeProvider("quota", "quota_exhausted"),
        FakeProvider("broken", "provider_failure"),
        FakeProvider("down", "unavailable"),
        FakeProvider("crashes", RuntimeError("bug")),
        FakeProvider("good", "results"),
    ]

    result = chain(providers)

    assert result.status == "fresh"
    assert result.provider == "good"
    assert [attempt.outcome for attempt in result.attempts] == [
        "rate_limited",
        "quota_exhausted",
        "provider_failure",
        "unavailable",
        "provider_failure",
        "results",
    ]
    assert "RuntimeError: bug" in result.attempts[4].detail


def test_zero_results_is_distinct_from_failure(chain) -> None:
    result = chain([FakeProvider("empty", "zero_results")])

    assert result.status == "zero_results"
    assert result.results == ()
    assert result.attempts[0].outcome == "zero_results"


def test_zero_results_tries_next_provider(chain) -> None:
    result = chain(
        [FakeProvider("empty", "zero_results"), FakeProvider("good", "results")]
    )

    assert result.status == "fresh"
    assert result.provider == "good"


def test_successful_results_are_reused_from_cache(chain) -> None:
    provider = FakeProvider("good", "results")
    first = chain([provider])

    second = chain([provider], now=NOW + timedelta(minutes=30))

    assert provider.calls == 1
    assert second.status == "cached"
    assert second.artifact_path == first.artifact_path
    assert second.results == first.results


def test_zero_results_are_cached_temporarily(chain) -> None:
    provider = FakeProvider("empty", "zero_results")
    chain([provider])

    cached = chain([provider], now=NOW + timedelta(minutes=4))
    expired = chain([provider], now=NOW + timedelta(minutes=6))

    assert cached.attempts[0].outcome == "cached_zero_results"
    assert expired.attempts[0].outcome == "zero_results"
    assert provider.calls == 2


def test_failures_suspend_provider_then_retry_after_backoff(chain) -> None:
    provider = FakeProvider("flaky", "provider_failure", "results")
    chain([provider])

    during_backoff = chain([provider], now=NOW + timedelta(seconds=20))
    after_backoff = chain([provider], now=NOW + timedelta(seconds=31))

    assert during_backoff.attempts[0].outcome == "skipped_suspended"
    assert after_backoff.status == "fresh"
    assert provider.calls == 2


def test_circuit_opens_after_repeated_failures(chain) -> None:
    provider = FakeProvider("down", "unavailable")
    chain([provider])
    chain([provider], now=NOW + timedelta(seconds=31))

    blocked = chain([provider], now=NOW + timedelta(seconds=300))
    retried = chain([provider], now=NOW + timedelta(seconds=31 + 601))

    assert "circuit_open" in blocked.attempts[0].detail
    assert retried.attempts[0].outcome == "unavailable"
    assert provider.calls == 3


def test_quota_exhausted_provider_is_not_contacted_until_reset(chain) -> None:
    reset_at = NOW + timedelta(days=2)
    provider = FakeProvider(
        "paid", "quota_exhausted", "results", quota_reset_at=reset_at
    )
    chain([provider])

    before_reset = chain([provider], now=reset_at - timedelta(minutes=1))
    after_reset = chain([provider], now=reset_at)

    assert before_reset.attempts[0].outcome == "skipped_suspended"
    assert "quota_exhausted" in before_reset.attempts[0].detail
    assert after_reset.status == "fresh"
    assert provider.calls == 2


def test_artifact_is_kept_when_indexing_fails(chain) -> None:
    def failing_indexer(path: Path) -> dict:
        raise RuntimeError("database locked")

    result = chain([FakeProvider("good", "results")], indexer=failing_indexer)

    assert result.status == "fresh"
    assert result.index_status == "failed"
    assert result.artifact_path.exists()
    assert any("could not be indexed" in warning for warning in result.warnings)


def test_uses_older_cached_evidence_with_freshness_warning(chain) -> None:
    stale_path = search_artifact_save(
        FakeProvider("old", "results").search(QUERY, limit=1),
        directory=chain.artifact_dir,
        fetched_at=NOW - timedelta(days=3),
    )

    result = chain([FakeProvider("down", "unavailable")])

    assert result.status == "stale"
    assert result.artifact_path == stale_path
    assert result.fetched_at == NOW - timedelta(days=3)
    assert "3 days ago" in result.warnings[0]


def test_fails_safely_when_every_source_is_unavailable(chain) -> None:
    result = chain(
        [FakeProvider("a", "unavailable"), FakeProvider("b", "rate_limited")]
    )

    assert result.status == "unavailable"
    assert result.results == ()
    assert result.artifact_path is None
    assert "a: unavailable" in result.warnings[0]
    assert "b: rate_limited" in result.warnings[0]


def test_no_providers_reports_unconfigured(chain) -> None:
    result = chain([])

    assert result.status == "unavailable"
    assert result.warnings == ("no retrieval source is configured",)


def test_network_providers_are_skipped_when_network_is_disabled(chain) -> None:
    live = FakeProvider("live", "results", requires_network=True)

    result = chain([live])

    assert live.calls == 0
    assert result.attempts[0].outcome == "skipped_network_disabled"
    assert result.status == "unavailable"


def test_rejects_naive_now(chain) -> None:
    with pytest.raises(ValueError):
        chain([], now=datetime(2026, 12, 21))


class BudgetedProvider(FakeProvider):
    """Fake provider that can refuse calls without failing."""

    def __init__(self, name: str, *outcomes, reason=None, **fields) -> None:
        super().__init__(name, *outcomes, **fields)
        self.reason = reason
        self.freshness_seen: list[bool] = []

    def skip_reason(self, *, freshness_critical: bool):
        self.freshness_seen.append(freshness_critical)
        return self.reason


class CountedProvider(FakeProvider):
    """Returns a fixed number of results."""

    def __init__(self, name: str, count: int) -> None:
        super().__init__(name, "results")
        self.count = count

    def search(self, query, *, limit):
        self.calls += 1
        return SearchProviderResponse(
            provider=self.name,
            query=query,
            outcome="results",
            results=tuple(
                SearchProviderResult(
                    title=f"{self.name} {n}",
                    url=f"https://{self.name}.test/{n}",
                    snippet="Python",
                )
                for n in range(self.count)
            ),
        )


def test_provider_skip_is_not_a_failure(chain, tmp_path: Path) -> None:
    budgeted = BudgetedProvider("paid", "results", reason="monthly budget spent")

    result = chain([budgeted, FakeProvider("free", "results")])

    assert result.provider == "free"
    assert result.attempts[0].outcome == "skipped_by_provider"
    assert result.attempts[0].detail == "monthly budget spent"
    assert budgeted.calls == 0
    assert ProviderStateStore(tmp_path / "state.json").load("paid").consecutive_failures == 0


def test_cached_results_are_used_even_when_provider_would_skip(chain) -> None:
    budgeted = BudgetedProvider("paid", "results")
    chain([budgeted])
    budgeted.reason = "monthly budget spent"

    result = chain([budgeted], now=NOW + timedelta(minutes=5))

    assert result.status == "cached"
    assert budgeted.calls == 1


def test_freshness_is_inferred_or_explicit(chain) -> None:
    provider = BudgetedProvider("paid", "zero_results")

    # "python release" has no freshness keywords, so it is inferred False.
    chain([provider])
    chain([provider], freshness_critical=True, now=NOW + timedelta(hours=1))

    assert provider.freshness_seen == [False, True]


def test_query_freshness_heuristic() -> None:
    from local_search.retrieval_chain import query_is_freshness_critical

    assert query_is_freshness_critical("weather in Boston today", now=NOW)
    assert query_is_freshness_critical("latest python release", now=NOW)
    assert query_is_freshness_critical("best laptops 2026", now=NOW)
    assert not query_is_freshness_critical("how many legs does a cat have", now=NOW)
    assert not query_is_freshness_critical("where do lions live", now=NOW)


def test_too_few_results_falls_through_to_next_provider(chain) -> None:
    thin = CountedProvider("discovery", 1)
    general = CountedProvider("tavily", 3)

    result = chain([thin, general], min_results=2)

    # The later provider adds to the earlier one's results; all of its
    # results share one site, so only two are used.
    assert result.provider == "discovery+tavily"
    assert [r.url for r in result.results] == [
        "https://discovery.test/0",
        "https://tavily.test/0",
        "https://tavily.test/1",
    ]
    assert [a.outcome for a in result.attempts] == ["results", "results"]


def test_partial_results_are_used_when_nothing_better_exists(chain) -> None:
    thin = CountedProvider("discovery", 1)

    result = chain(
        [thin, FakeProvider("tavily", "unavailable")],
        min_results=2,
    )

    assert result.provider == "discovery"
    assert result.status == "fresh"
    assert result.artifact_path is not None
    assert "only 1 result found; 2 were wanted" in result.warnings
    assert [a.outcome for a in result.attempts] == ["results", "unavailable"]


def test_partial_results_are_combined(chain) -> None:
    """Regression: "popular linux distros for gaming" got two discovery
    results and never asked Tavily; now partial results add up."""
    result = chain(
        [CountedProvider("a", 1), CountedProvider("b", 2)],
        min_results=5,
    )

    assert result.provider == "a+b"
    assert len(result.results) == 3
    assert "only 3 results found; 5 were wanted" in result.warnings
    # The combined results are saved so evidence can load them.
    assert result.artifact_path is not None and result.artifact_path.exists()


def test_combined_results_skip_duplicates_and_respect_the_limit(chain) -> None:
    from local_search.retrieval_chain import RetrievalResult, results_combine

    def part(provider, urls, coverage):
        return RetrievalResult(
            query="q", status="fresh", provider=provider, coverage=coverage,
            results=tuple(SearchProviderResult(title=u, url=u, snippet="s") for u in urls),
        )

    combined = results_combine(
        [
            part("discovery", ["https://a.test/x/", "https://b.test/"], "familiar"),
            part("tavily", ["https://A.test/x", "https://c.test/", "https://d.test/"], "general"),
        ],
        limit=3,
    )

    assert [r.url for r in combined.results] == [
        "https://a.test/x/", "https://b.test/", "https://c.test/",
    ]

    same_title = results_combine(
        [
            RetrievalResult(query="q", status="fresh", provider="discovery", results=(
                SearchProviderResult(title="Popular Distros", url="https://fosspost.org/coding/d/", snippet="s"),)),
            RetrievalResult(query="q", status="fresh", provider="tavily", results=(
                SearchProviderResult(title="Popular  distros", url="https://www.fosspost.org/d", snippet="s"),
                SearchProviderResult(title="Popular Distros", url="https://other.test/d", snippet="s"),)),
        ],
        limit=5,
    )
    assert [r.url for r in same_title.results] == ["https://fosspost.org/coding/d/", "https://other.test/d"]
    # General web search was used, so the "known sites only" warning goes.
    assert combined.coverage == "general"
    assert not any("already known" in warning for warning in combined.warnings)


def test_combined_results_put_the_best_match_first(chain) -> None:
    """Regression: a mobile-distro release note from discovery ranked
    above Tavily's gaming guides for "popular linux distros for gaming"."""
    from local_search.retrieval_chain import RetrievalResult, results_combine

    question = "What are popular linux distros for gaming?"
    combined = results_combine(
        [
            RetrievalResult(query=question, status="fresh", provider="discovery", results=(
                SearchProviderResult(
                    title="Nura 26.12 Mobile Linux Distro Debuts",
                    url="https://commandlinux.com/nura",
                    snippet="A popular mobile distro, not built for gaming.",
                ),
            )),
            RetrievalResult(query=question, status="fresh", provider="tavily", results=(
                SearchProviderResult(
                    title="Best Linux Distros for Gaming in 2026",
                    url="https://androidexperto.com/distros",
                    snippet="Popular picks: Fedora, Pop!_OS, Nobara.",
                ),
                SearchProviderResult(
                    title="Linux news",
                    url="https://news.test/",
                    snippet="Popular Linux distros for gaming this year.",
                ),
            )),
        ],
        limit=2,
    )

    assert [r.url for r in combined.results] == [
        "https://androidexperto.com/distros", "https://commandlinux.com/nura",
    ]


def test_combined_results_keep_at_most_two_per_site(chain) -> None:
    """Regression: four of five results for "What is the longest day of
    the year?" came from cgaa.org."""
    from local_search.retrieval_chain import RetrievalResult, results_combine

    def part(provider, urls):
        return RetrievalResult(
            query="longest day", status="fresh", provider=provider,
            artifact_path=None,
            results=tuple(SearchProviderResult(title=u, url=u, snippet="the longest day") for u in urls),
        )

    combined = results_combine(
        [
            part("discovery", ["https://www.cgaa.org/a"]),
            part("tavily", ["https://cgaa.org/b", "https://cgaa.org/c", "https://other.test/d"]),
        ],
        limit=5,
    )
    assert [r.url for r in combined.results] == [
        "https://www.cgaa.org/a", "https://cgaa.org/b", "https://other.test/d",
    ]

    # One provider's results keep their order and are only capped and cut.
    single = results_combine(
        [part("tavily", ["https://cgaa.org/a", "https://cgaa.org/b", "https://cgaa.org/c",
                         "https://b.test/", "https://c.test/", "https://d.test/", "https://e.test/"])],
        limit=5,
    )
    assert [r.url for r in single.results] == [
        "https://cgaa.org/a", "https://cgaa.org/b", "https://b.test/", "https://c.test/", "https://d.test/",
    ]
    assert single.artifact_path is None


def test_paid_searches_count_new_tavily_requests_only() -> None:
    from local_search.retrieval_chain import (
        ProviderAttempt,
        RetrievalResult,
        paid_searches_count,
        retrieval_result_dump,
    )

    def result(*attempts):
        return RetrievalResult(
            query="q", status="zero_results",
            attempts=tuple(ProviderAttempt(provider, outcome) for provider, outcome in attempts),
        )

    # A new search that found nothing usable still cost a credit.
    assert paid_searches_count(result(("discovery", "results"), ("tavily", "zero_results"))) == 1
    assert paid_searches_count(result(("tavily", "results"))) == 1
    assert paid_searches_count(result(("tavily", "cached_results"), ("tavily", "skipped_by_provider"))) == 0
    assert retrieval_result_dump(result(("tavily", "results")))["paid_searches"] == 1


def test_min_results_must_be_positive(chain) -> None:
    with pytest.raises(ValueError):
        chain([], min_results=0)


def test_zero_results_names_skipped_providers(chain) -> None:
    result = chain(
        [
            FakeProvider("discovery", "zero_results"),
            BudgetedProvider("tavily", "results", reason="no API key"),
        ]
    )

    assert result.status == "zero_results"
    assert "tavily was skipped: no API key" in result.warnings


# --- result filter ---------------------------------------------------------


def url_filter(blocked: str):
    """A result filter that drops results whose URL contains ``blocked``."""
    from local_search.result_filter import FilterOutcome

    def result_filter(query, results):
        kept = tuple(r for r in results if blocked not in r.url)
        removed = len(results) - len(kept)
        return FilterOutcome(kept=kept, dropped=(("not_relevant", removed),) if removed else ())

    return result_filter


def test_fully_filtered_provider_counts_as_no_results_and_next_is_tried(chain) -> None:
    junk = FakeProvider("junk", "results")
    good = FakeProvider("good", "results")

    result = chain([junk, good], result_filter=url_filter("junk.test"))

    assert result.status == "fresh"
    assert result.provider == "good"
    assert [r.url for r in result.results] == ["https://good.test/"]
    assert result.attempts[0].provider == "junk"
    assert "filtered out 1 result" in result.attempts[0].detail
    # Only the provider with usable results leaves an artifact.
    assert len(chain.indexed) == 1


def test_all_providers_filtered_returns_zero_results(chain) -> None:
    result = chain(
        [FakeProvider("junk", "results")],
        result_filter=url_filter("junk.test"),
    )

    assert result.status == "zero_results"
    assert result.results == ()
    assert chain.indexed == []


def test_cached_results_are_filtered_with_the_current_rules(chain) -> None:
    junk = FakeProvider("junk", "results")
    good = FakeProvider("good", "results")

    first = chain([junk, good])
    second = chain([junk, good], result_filter=url_filter("junk.test"))

    assert first.provider == "junk"
    assert junk.calls == 1  # the second run used junk's cached outcome
    assert second.provider == "good"
    assert second.attempts[0].outcome == "cached_results"
    assert "filtered out 1 result" in second.attempts[0].detail


def test_only_kept_results_are_saved_and_dropped_are_reported(chain) -> None:
    import json

    class Mixed:
        name = "mixed"
        requires_network = False

        def search(self, query, *, limit):
            return SearchProviderResponse(
                provider=self.name,
                query=query,
                outcome="results",
                results=(
                    SearchProviderResult("Keep", "https://keep.test/", "Python release."),
                    SearchProviderResult("Drop", "https://drop.test/", "Python release."),
                ),
            )

    result = chain([Mixed()], result_filter=url_filter("drop.test"))

    assert [r.url for r in result.results] == ["https://keep.test/"]
    assert result.dropped == (("not_relevant", 1),)
    saved = json.loads(chain.indexed[0].read_text(encoding="utf-8"))
    assert [r["url"] for r in saved["results"]] == ["https://keep.test/"]


def test_trace_explains_providers_and_why_the_search_stopped(chain, test_run_logs) -> None:
    from local_search.trace import search_events, trace_lines

    chain([FakeProvider("first", "results"), FakeProvider("second", "results")])

    events = search_events(QUERY, path=test_run_logs / "local_search.log")
    text = "\n".join(trace_lines(QUERY, events))

    assert events[0]["event"] == "retrieval.start"
    assert events[-1]["event"] == "retrieval.done"
    assert "  first: results" in text
    assert "later providers were not tried: first returned enough results" in text
    assert "https://first.test/" not in text  # shown without the scheme
    assert "first.test/" in text


def test_trace_uses_the_latest_search_and_matches_questions_loosely(test_run_logs) -> None:
    import json

    from local_search.trace import search_events, trace_lines

    test_run_logs.mkdir(parents=True, exist_ok=True)
    log = test_run_logs / "run.log"
    rows = [
        {"event": "retrieval.start", "run_id": "a", "params": {"query": "Cat jump"}},
        {"event": "retrieval.done", "run_id": "a", "event_outcome": "fresh", "result_count": 1},
        {"event": "retrieval.start", "run_id": "b", "params": {"query": "dog"}},
        {"event": "retrieval.done", "run_id": "b", "event_outcome": "fresh"},
        {"event": "retrieval.start", "run_id": "c", "params": {"query": "cat  jump"}},
        {"event": "retrieval.filter", "run_id": "c",
         "details": {"dropped": [{"url": "https://x.test/", "reason": "not_relevant"}]}},
        {"event": "retrieval.done", "run_id": "c", "event_outcome": "zero_results", "result_count": 0},
    ]
    log.write_text("\n".join(map(json.dumps, rows)) + "\nnot json\n", encoding="utf-8")

    events = search_events("CAT JUMP", path=log)
    lines = trace_lines("CAT JUMP", events)

    assert [event["run_id"] for event in events] == ["c", "c", "c"]
    assert "  not_relevant: x.test/" in lines
    # Older searches did not log providers; the trace says so.
    assert any("were not logged" in line for line in lines)
    assert search_events("bird", path=log) == []
    assert "No web search" in trace_lines("bird", [])[0]


def test_one_paid_search_per_retrieval(chain) -> None:
    # Tavily found too few; Exa is not asked as well.
    tavily = CountedProvider("tavily", 1)
    exa = CountedProvider("exa", 3)

    result = chain([tavily, exa], min_results=3)

    assert exa.calls == 0
    assert [(a.provider, a.outcome) for a in result.attempts] == [
        ("tavily", "results"),
        ("exa", "skipped_paid_answered"),
    ]


def test_exa_covers_a_failed_or_skipped_tavily(chain) -> None:
    exa = CountedProvider("exa", 3)

    result = chain([FakeProvider("tavily", "provider_failure"), exa], min_results=3)

    assert exa.calls == 1
    assert result.provider == "exa"


def test_cached_paid_answer_also_counts(chain) -> None:
    chain([CountedProvider("tavily", 1)], min_results=3)
    exa = CountedProvider("exa", 3)

    result = chain([CountedProvider("tavily", 1), exa], min_results=3)

    assert exa.calls == 0
    assert result.attempts[0].outcome == "cached_results"


def test_paid_searches_count_exa_too() -> None:
    from local_search.retrieval_chain import ProviderAttempt, RetrievalResult, paid_searches_count

    result = RetrievalResult(
        query="q",
        status="fresh",
        attempts=(ProviderAttempt("tavily", "skipped_by_provider"), ProviderAttempt("exa", "results")),
    )

    assert paid_searches_count(result) == 1


def test_demoted_sites_go_after_equal_matches() -> None:
    from local_search.retrieval_chain import RetrievalResult, results_combine

    def item(url, title):
        return SearchProviderResult(title=title, url=url, snippet="best linux laptop")

    quora = item("https://www.quora.com/q", "Best linux laptop?")
    guide = item("https://guide.test/a", "Best linux laptop")
    one = RetrievalResult(query="best linux laptop", status="fresh", provider="tavily",
                          results=(quora, guide))

    # One provider: only the demoted result moves.
    combined = results_combine([one], limit=5, demoted_domains=("quora.com",))
    assert [r.url for r in combined.results] == [guide.url, quora.url]
    # And it is the first cut.
    assert results_combine([one], limit=1, demoted_domains=("quora.com",)).results == (guide,)
    # Not demoted: provider order.
    assert results_combine([one], limit=5).results == (quora, guide)

    # Combined: a demoted page that covers the question still beats one
    # that misses a chunk.
    weak = SearchProviderResult(title="Laptop deals", url="https://weak.test/b", snippet="laptop deals")
    two = RetrievalResult(query="best linux laptop", status="fresh", provider="wikipedia",
                          results=(weak,))
    combined = results_combine([two, one], limit=5, demoted_domains=("quora.com",))
    assert [r.url for r in combined.results] == [guide.url, quora.url, weak.url]


def test_wikipedia_mirror_is_one_page_with_the_article() -> None:
    from local_search.retrieval_chain import RetrievalResult, results_combine

    def part(provider, *urls):
        return RetrievalResult(
            query="turning point civil war",
            status="fresh",
            provider=provider,
            results=tuple(
                SearchProviderResult(title=f"Turning point {n}", url=url,
                                     snippet="turning point civil war")
                for n, url in enumerate(urls)
            ),
        )

    article = "https://en.wikipedia.org/wiki/Turning_point_of_the_American_Civil_War"
    mirror = "https://owiki.org/wiki/Turning_point_of_the_American_Civil_War"
    other = "https://army.test/article"

    combined = results_combine([part("wikipedia", article), part("tavily", mirror, other)], limit=5)
    assert [r.url for r in combined.results] == [article, other]
    # Also within one provider's results.
    single = results_combine([part("tavily", article, mirror, other)], limit=5)
    assert [r.url for r in single.results] == [article, other]


def test_encyclopedia_articles_go_before_equal_matches() -> None:
    from local_search.retrieval_chain import RetrievalResult, results_combine

    def part(provider, coverage, *items):
        return RetrievalResult(
            query="who won world war 2", status="fresh", provider=provider,
            coverage=coverage,
            results=tuple(SearchProviderResult(title=t, url=u, snippet=s) for t, u, s in items),
        )

    wiki = part("wikipedia", "encyclopedia",
                ("World War II", "https://en.wikipedia.org/wiki/World_War_II", "The Allies won World War II."))
    web = part("tavily", "general",
               ("Who Won World War 2", "https://spam.test/a", "Who won world war 2? The Allies won."),
               ("War news", "https://weak.test/b", "war news"))

    combined = results_combine([web, wiki], limit=5)

    assert [r.url for r in combined.results] == [
        "https://en.wikipedia.org/wiki/World_War_II",
        "https://spam.test/a",
        "https://weak.test/b",
    ]


class BudgetProvider(FakeProvider):
    def __init__(self, name, used, *outcomes):
        super().__init__(name, *outcomes)
        self.used = used

    def budget_used(self):
        return self.used


@pytest.mark.parametrize(
    ("tavily_used", "exa_used", "chosen"),
    [(0.13, 0.01, "exa"), (0.13, 0.20, "tavily"), (0.0, 0.0, "tavily")],
)
def test_paid_search_goes_to_the_less_used_budget(chain, tavily_used, exa_used, chosen) -> None:
    free = FakeProvider("discovery", "zero_results")
    paid = [
        BudgetProvider("tavily", tavily_used, "results"),
        BudgetProvider("exa", exa_used, "results"),
    ]

    result = chain([free, *paid], balance_paid=True)

    assert result.attempts[0].provider == "discovery"
    assert result.provider == chosen
    assert sum(provider.calls for provider in paid) == 1


def test_a_cached_paid_answer_is_used_before_the_less_used_budget(chain) -> None:
    tavily = BudgetProvider("tavily", 0.0, "results")
    exa = BudgetProvider("exa", 0.5, "results")
    chain([tavily, exa], balance_paid=True)
    tavily.used = 0.9

    result = chain([tavily, exa], balance_paid=True)

    assert (result.status, result.provider, exa.calls) == ("cached", "tavily", 0)


def test_the_other_paid_provider_covers_a_failure(chain) -> None:
    exa = BudgetProvider("exa", 0.0, "provider_failure")

    result = chain([BudgetProvider("tavily", 0.5, "results"), exa], balance_paid=True)

    assert (result.provider, exa.calls) == ("tavily", 1)


def test_published_day_is_saved_and_cached(chain) -> None:
    from dataclasses import replace
    import json

    class Dated(FakeProvider):
        def search(self, query, *, limit):
            response = super().search(query, limit=limit)
            return replace(
                response, results=(replace(response.results[0], published="2024-05-31"),)
            )

    provider = Dated("exa", "results")
    fresh = chain([provider])
    cached = chain([provider])

    assert json.loads(fresh.artifact_path.read_text())["results"][0]["published"] == "2024-05-31"
    assert cached.status == "cached"
    assert cached.results[0].published == "2024-05-31"


class OneWiki:
    """Stands in for WikiRules: every wikipedia.test page is the subject."""

    def subject_page(self, query, result):
        return "wikipedia" in result.url

    def answer(self, query, results):
        return next((r for r in results if self.subject_page(query, r)), None)


def test_a_wiki_answer_ends_the_search_except_for_questions_about_now(chain) -> None:
    wiki, web = FakeProvider("wikipedia", "results"), FakeProvider("tavily", "results")
    result = chain([wiki, web], min_results=5, wiki_rules=OneWiki())
    assert (result.provider, web.calls, result.warnings) == ("wikipedia", 0, ())
    assert len(result.results) == 1 and result.artifact_path.exists()

    chain([wiki, web], min_results=5, wiki_rules=OneWiki(), freshness_critical=True)
    assert web.calls == 1


def test_the_subject_page_goes_first_and_survives_the_site_cap() -> None:
    from local_search.retrieval_chain import RetrievalResult, results_combine
    from local_search.wikis import WikiRules

    def page(title, url):
        return SearchProviderResult(title=title, url=url, snippet="pride and prejudice")

    base = "https://en.wikipedia.org/wiki/"
    wiki = RetrievalResult(
        query="who wrote pride and prejudice", status="fresh", provider="wikipedia",
        coverage="encyclopedia",
        results=(page("Pride and Prejudice and Zombies", base + "Z"), page("Jane Austen", base + "J"),
                 page("Pride and Prejudice", base + "P")),
    )
    web = RetrievalResult(
        query=wiki.query, status="fresh", provider="tavily", coverage="general",
        results=(page("Who wrote Pride and Prejudice?", "https://web.test/"),),
    )

    for parts in ([wiki], [web, wiki]):
        combined = results_combine(parts, limit=5, max_per_site=2, wiki_rules=WikiRules({}))
        assert combined.results[0].title == "Pride and Prejudice"


def test_a_cached_search_filtered_differently_is_saved_again(chain) -> None:
    """Regression: the answer was written from the file of the older filter."""
    provider = FakeProvider("one", "results")
    first = chain([provider])
    same = chain([provider])
    assert same.artifact_path == first.artifact_path

    data = json.loads(first.artifact_path.read_text())
    data["results"] = []
    first.artifact_path.write_text(json.dumps(data))
    again = chain([provider])
    assert again.artifact_path != first.artifact_path
    saved = json.loads(again.artifact_path.read_text())["results"]
    assert [item["url"] for item in saved] == [item.url for item in again.results]
