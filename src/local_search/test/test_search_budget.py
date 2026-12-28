"""Fast and saving mode: which search runs first, and when discovery is skipped."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from local_search.exa import ExaProvider, ExaSettings
from local_search.provider_config import retrieval_settings_load
from local_search.provider_state import ProviderState, ProviderStateStore
from local_search.provider_usage import ProviderUsageLedger
from local_search.search_budget import SearchBudget, search_budget_get
from local_search.tavily import TavilyProvider, TavilySettings
from local_search.test.test_retrieval_chain import (  # noqa: F401 - chain is a fixture
    QUERY,
    CountedProvider,
    FakeProvider,
    chain,
)

NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)
FAST = SearchBudget(left=501, reserve=500)
SAVING = SearchBudget(left=500, reserve=500)


def paid_providers(tmp_path, *, tavily_key="key", exa_key="key", used=(121, 308_000)):
    ledger = ProviderUsageLedger(tmp_path / "usage.json")
    ledger.record("tavily", used[0], NOW)
    ledger.record("exa", used[1], NOW)
    options = {"ledger": ledger, "clock": lambda: NOW}
    return [
        TavilyProvider(settings=TavilySettings(), api_key=tavily_key, **options),
        ExaProvider(settings=ExaSettings(), api_key=exa_key, **options),
    ]


def budget(providers, tmp_path, now=NOW):
    return search_budget_get(
        [FakeProvider("discovery", "results"), *providers],
        reserve=500,
        state_store=ProviderStateStore(tmp_path / "state.json"),
        now=now,
    )


def test_searches_left_count_to_the_real_limits(tmp_path) -> None:
    assert budget(paid_providers(tmp_path), tmp_path).left == 879 + 1384


def test_a_provider_without_a_key_has_none_left(tmp_path) -> None:
    assert budget(paid_providers(tmp_path, exa_key=None), tmp_path).left == 879


def test_overspending_does_not_go_below_zero(tmp_path) -> None:
    assert budget(paid_providers(tmp_path, used=(1_200, 11_000_000)), tmp_path).left == 0


def test_a_quota_the_provider_reports_as_spent_counts_as_none(tmp_path) -> None:
    providers = paid_providers(tmp_path)
    store = ProviderStateStore(tmp_path / "state.json")
    until = NOW + timedelta(days=1)

    for reason, left in (("quota_exhausted", 1384), ("backoff", 879 + 1384)):
        store.save(ProviderState(provider="tavily", suspended_until=until, suspension_reason=reason))
        assert budget(providers, tmp_path).left == left

    # Counted again once the suspension is over.
    assert budget(providers, tmp_path, now=until).left == 879 + 1384


def test_the_reserve_itself_is_saving_mode() -> None:
    assert (FAST.mode, SAVING.mode) == ("fast", "saving")
    assert "501" in FAST.text()


@pytest.mark.parametrize(("mode", "first", "discovery_calls"), [(FAST, "exa", 0), (SAVING, "discovery", 1)])
def test_the_mode_decides_what_runs_first(chain, mode, first, discovery_calls) -> None:  # noqa: F811
    discovery = CountedProvider("discovery", 2)
    result = chain(
        [discovery, CountedProvider("exa", 5)],
        min_results=5,
        max_per_site=10,
        budget=mode,
        enough_after_paid=3,
    )

    assert result.attempts[0].provider == first
    assert discovery.calls == discovery_calls


@pytest.mark.parametrize(("paid_results", "calls"), [(2, 1), (3, 0)])
def test_discovery_fills_in_only_when_too_few(chain, paid_results, calls) -> None:  # noqa: F811
    discovery = CountedProvider("discovery", 2)
    result = chain(
        [discovery, CountedProvider("exa", paid_results)],
        max_per_site=10,
        min_results=5,
        budget=FAST,
        enough_after_paid=3,
    )

    assert discovery.calls == calls
    # Fewer than wanted is still said.
    assert any("were wanted" in warning for warning in result.warnings)


def test_discovery_still_covers_failed_paid_searches(chain) -> None:  # noqa: F811
    wiki = CountedProvider("wikipedia", 3)
    discovery = CountedProvider("discovery", 2)
    chain(
        [wiki, discovery, FakeProvider("exa", "provider_failure")],
        min_results=5,
        budget=FAST,
        enough_after_paid=3,
    )

    assert discovery.calls == 1


def test_the_trace_names_the_mode(chain, test_run_logs) -> None:  # noqa: F811
    from local_search.trace import search_events, trace_lines

    chain([FakeProvider("exa", "results")], budget=FAST)
    events = search_events(QUERY, path=test_run_logs / "local_search.log")

    assert any("mode: fast" in line for line in trace_lines(QUERY, events))


def test_settings_are_read_and_checked(tmp_path) -> None:
    config = tmp_path / "config.ini"
    config.write_text("[retrieval]\npaid_search_reserve = 200\nenough_after_paid = 4\n")
    settings = retrieval_settings_load(config)
    assert (settings.paid_search_reserve, settings.enough_after_paid) == (200, 4)

    config.write_text("[retrieval]\npaid_search_reserve = -1\n")
    with pytest.raises(ValueError):
        retrieval_settings_load(config)
