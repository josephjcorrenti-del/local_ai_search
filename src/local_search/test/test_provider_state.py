from datetime import datetime, timedelta, timezone
from pathlib import Path

from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
)
from local_search.provider_state import (
    ProviderHealthPolicy,
    ProviderState,
    ProviderStateStore,
    provider_state_update,
    provider_suspension_get,
)


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
POLICY = ProviderHealthPolicy(
    failure_threshold=3,
    circuit_open_seconds=900,
    backoff_base_seconds=30,
    backoff_max_seconds=120,
    quota_cooldown_seconds=3_600,
)


def _response(outcome: str, **fields) -> SearchProviderResponse:
    if outcome == "results":
        fields.setdefault(
            "results",
            (
                SearchProviderResult(
                    title="Result",
                    url="https://example.test/",
                    snippet="snippet",
                ),
            ),
        )
    elif outcome != "zero_results":
        fields.setdefault("error_code", outcome)

    return SearchProviderResponse(
        provider="fake",
        query="query",
        outcome=outcome,
        **fields,
    )


def test_new_provider_is_not_suspended() -> None:
    assert provider_suspension_get(ProviderState("fake"), NOW) is None


def test_failure_backs_off_exponentially_and_caps() -> None:
    state = ProviderState("fake")
    delays = []

    for _ in range(2):
        state = provider_state_update(
            state, _response("provider_failure"), NOW, POLICY
        )
        delays.append((state.suspended_until - NOW).total_seconds())

    assert delays == [30, 60]
    assert state.suspension_reason == "provider_failure"
    assert state.consecutive_failures == 2


def test_failures_open_circuit_at_threshold() -> None:
    state = ProviderState("fake")

    for _ in range(3):
        state = provider_state_update(
            state, _response("unavailable"), NOW, POLICY
        )

    assert state.suspension_reason == "circuit_open"
    assert state.suspended_until == NOW + timedelta(seconds=900)
    assert provider_suspension_get(state, NOW) == "circuit_open"


def test_open_circuit_retries_after_cooldown_and_reopens_on_failure() -> None:
    state = ProviderState("fake", consecutive_failures=3)
    state = provider_state_update(state, _response("unavailable"), NOW, POLICY)
    after_cooldown = NOW + timedelta(seconds=901)

    assert provider_suspension_get(state, after_cooldown) is None

    state = provider_state_update(
        state, _response("unavailable"), after_cooldown, POLICY
    )

    assert state.suspension_reason == "circuit_open"


def test_success_resets_failures_and_suspension() -> None:
    state = ProviderState(
        "fake",
        consecutive_failures=5,
        suspended_until=NOW,
        suspension_reason="circuit_open",
    )

    for outcome in ("results", "zero_results"):
        updated = provider_state_update(state, _response(outcome), NOW, POLICY)

        assert updated.consecutive_failures == 0
        assert updated.suspended_until is None
        assert updated.last_outcome == outcome


def test_rate_limit_honors_retry_after() -> None:
    state = provider_state_update(
        ProviderState("fake"),
        _response("rate_limited", retry_after_seconds=45),
        NOW,
        POLICY,
    )

    assert state.suspended_until == NOW + timedelta(seconds=45)
    assert state.suspension_reason == "rate_limited"


def test_quota_exhausted_suspends_until_reset() -> None:
    reset_at = NOW + timedelta(days=3)
    state = provider_state_update(
        ProviderState("fake"),
        _response("quota_exhausted", quota_reset_at=reset_at),
        NOW,
        POLICY,
    )

    assert provider_suspension_get(state, reset_at - timedelta(seconds=1)) == (
        "quota_exhausted"
    )
    assert provider_suspension_get(state, reset_at) is None


def test_quota_exhausted_without_reset_uses_cooldown() -> None:
    state = provider_state_update(
        ProviderState("fake"),
        _response("quota_exhausted"),
        NOW,
        POLICY,
    )

    assert state.suspended_until == NOW + timedelta(seconds=3_600)


def test_store_round_trips_state(tmp_path: Path) -> None:
    store = ProviderStateStore(tmp_path / "state.json")
    state = ProviderState(
        "fake",
        consecutive_failures=2,
        suspended_until=NOW,
        suspension_reason="rate_limited",
        last_outcome="rate_limited",
        last_checked_at=NOW,
    )

    store.save(state)
    store.save(ProviderState("other"))

    assert store.load("fake") == state
    assert store.load("other") == ProviderState("other")
    assert store.load("missing") == ProviderState("missing")


def test_store_treats_corrupt_file_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("{not json", encoding="utf-8")

    assert ProviderStateStore(path).load("fake") == ProviderState("fake")
