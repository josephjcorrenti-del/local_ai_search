from datetime import datetime, timedelta, timezone
from pathlib import Path

from local_search.outcome_cache import (
    OutcomeCache,
    OutcomeCachePolicy,
    query_normalize,
)
from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
)


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
POLICY = OutcomeCachePolicy(
    results_seconds=600,
    zero_results_seconds=60,
    failure_seconds=10,
    max_entries=3,
)


def _response(outcome: str, query: str = "Python Release") -> SearchProviderResponse:
    if outcome == "results":
        return SearchProviderResponse(
            provider="fake",
            query=query,
            outcome="results",
            results=(
                SearchProviderResult(
                    title="Python",
                    url="https://python.test/",
                    snippet="release",
                ),
            ),
            quota_reset_at=NOW,
        )

    if outcome == "zero_results":
        return SearchProviderResponse("fake", query, "zero_results")

    return SearchProviderResponse(
        "fake", query, outcome, error_code="boom", message="failed"
    )


def test_query_normalize_ignores_case_and_spacing() -> None:
    assert query_normalize("  Python   Release ") == "python release"


def test_results_round_trip_with_artifact_path(tmp_path: Path) -> None:
    cache = OutcomeCache(tmp_path / "cache.json")
    response = _response("results")
    artifact = tmp_path / "artifact.json"

    cache.put(response, NOW, POLICY, artifact_path=artifact)
    cached = cache.get("fake", "python   release", NOW)

    assert cached is not None
    assert cached.response == response
    assert cached.artifact_path == artifact
    assert cached.cached_at == NOW


def test_each_outcome_expires_after_its_ttl(tmp_path: Path) -> None:
    for outcome, ttl in (
        ("results", 600),
        ("zero_results", 60),
        ("provider_failure", 10),
        ("rate_limited", 10),
    ):
        cache = OutcomeCache(tmp_path / f"{outcome}.json")
        cache.put(_response(outcome), NOW, POLICY)

        before = NOW + timedelta(seconds=ttl - 1)
        after = NOW + timedelta(seconds=ttl)

        assert cache.get("fake", "python release", before) is not None
        assert cache.get("fake", "python release", after) is None


def test_cache_is_bounded_to_newest_entries(tmp_path: Path) -> None:
    cache = OutcomeCache(tmp_path / "cache.json")

    for minute in range(5):
        cache.put(
            _response("results", query=f"query {minute}"),
            NOW + timedelta(minutes=minute),
            POLICY,
        )

    check_at = NOW + timedelta(minutes=5)

    assert cache.get("fake", "query 0", check_at) is None
    assert cache.get("fake", "query 1", check_at) is None
    assert cache.get("fake", "query 4", check_at) is not None


def test_corrupt_cache_is_treated_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    path.write_text("[]", encoding="utf-8")
    cache = OutcomeCache(path)

    assert cache.get("fake", "python release", NOW) is None

    cache.put(_response("zero_results"), NOW, POLICY)

    assert cache.get("fake", "python release", NOW) is not None
