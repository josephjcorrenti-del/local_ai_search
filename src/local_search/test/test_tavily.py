from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.error import URLError

import pytest

from local_search.provider_config import (
    default_providers_build,
    retrieval_settings_load,
    tavily_settings_load,
)
from local_search.provider_usage import (
    ProviderUsageLedger,
    next_period_start,
    usage_period,
)
from local_search.tavily import (
    TAVILY_SEARCH_URL,
    HttpResponse,
    TavilyProvider,
    TavilySettings,
    tavily_api_key_get,
)


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
API_KEY = "tvly-test-secret"


def ok_body(results: list[dict], credits: int | None = 1) -> bytes:
    payload: dict = {
        "query": "q",
        "answer": None,
        "images": [],
        "results": results,
        "response_time": 0.5,
    }

    if credits is not None:
        payload["usage"] = {"credits": credits}

    return json.dumps(payload).encode("utf-8")


RESULTS = [
    {
        "title": "Python 3.14 released",
        "url": "https://python.test/314",
        "content": "Python 3.14 is out.",
        "score": 0.98,
        "raw_content": None,
    },
    {
        "title": "Bad URL",
        "url": "ftp://python.test/file",
        "content": "ignored",
        "score": 0.5,
    },
    {
        "title": "Duplicate",
        "url": "https://python.test/314",
        "content": "dup",
        "score": 0.4,
    },
]


class FakeTransport:
    def __init__(self, *responses: HttpResponse | Exception) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict, dict, float]] = []

    def __call__(self, url, body, headers, timeout) -> HttpResponse:
        self.calls.append((url, json.loads(body), headers, timeout))
        response = self.responses.pop(0)

        if isinstance(response, Exception):
            raise response

        return response


@pytest.fixture
def make_tavily(tmp_path: Path):
    def build(*responses, settings: TavilySettings | None = None, api_key=API_KEY):
        transport = FakeTransport(*responses)
        provider = TavilyProvider(
            settings=settings or TavilySettings(
                monthly_credit_budget=10,
                freshness_reserve=3,
            ),
            ledger=ProviderUsageLedger(tmp_path / "usage.json"),
            api_key=api_key,
            transport=transport,
            clock=lambda: NOW,
        )
        provider.fake_transport = transport
        return provider

    return build


def test_successful_search_normalizes_results_and_drops_scores(make_tavily) -> None:
    provider = make_tavily(HttpResponse(200, {}, ok_body(RESULTS)))

    response = provider.search("python 3.14", limit=5)

    assert response.outcome == "results"
    assert [(r.title, r.url, r.snippet) for r in response.results] == [
        ("Python 3.14 released", "https://python.test/314", "Python 3.14 is out."),
    ]
    assert response.quota_remaining == 9


def test_request_uses_bearer_auth_and_bounded_options(make_tavily) -> None:
    provider = make_tavily(HttpResponse(200, {}, ok_body(RESULTS)))

    provider.search("python 3.14", limit=50)

    url, body, headers, timeout = provider.fake_transport.calls[0]
    assert url == TAVILY_SEARCH_URL
    assert headers["Authorization"] == f"Bearer {API_KEY}"
    assert body == {
        "query": "python 3.14",
        "search_depth": "basic",
        # A larger limit asks for more, up to Tavily's maximum of 20.
        "max_results": 20,
        "include_answer": False,
        "include_raw_content": False,
        "include_images": False,
        "include_usage": True,
    }
    assert "api_key" not in body
    assert timeout == 20.0


def test_request_asks_for_max_results_even_with_a_smaller_limit(make_tavily) -> None:
    """The credit cost is per search, so a search asks for max_results and
    the retrieval chain keeps what it needs."""
    provider = make_tavily(HttpResponse(200, {}, ok_body(RESULTS)))

    provider.search("python 3.14", limit=2)

    assert provider.fake_transport.calls[0][1]["max_results"] == 5


def test_api_key_is_not_in_repr(make_tavily) -> None:
    assert API_KEY not in repr(make_tavily())


def test_empty_results_are_zero_results_and_still_counted(make_tavily) -> None:
    provider = make_tavily(HttpResponse(200, {}, ok_body([])))

    response = provider.search("nothing", limit=5)

    assert response.outcome == "zero_results"
    assert provider.ledger.used("tavily", NOW) == 1


def test_usage_credits_from_response_are_recorded(make_tavily) -> None:
    provider = make_tavily(HttpResponse(200, {}, ok_body(RESULTS, credits=2)))
    provider.search("q", limit=5)

    assert provider.ledger.used("tavily", NOW) == 2


def test_missing_usage_falls_back_to_search_depth_cost(make_tavily) -> None:
    settings = TavilySettings(
        search_depth="advanced", monthly_credit_budget=10, freshness_reserve=0
    )
    provider = make_tavily(
        HttpResponse(200, {}, ok_body(RESULTS, credits=None)), settings=settings
    )
    provider.search("q", limit=5)

    assert provider.ledger.used("tavily", NOW) == 2


@pytest.mark.parametrize(
    ("status", "headers", "outcome", "error_code"),
    [
        (429, {"Retry-After": "30"}, "rate_limited", "http_429"),
        (432, {}, "quota_exhausted", "http_432"),
        (433, {}, "quota_exhausted", "http_433"),
        (434, {}, "unavailable", "http_434"),
        (401, {}, "unavailable", "http_401"),
        (400, {}, "provider_failure", "http_400"),
        (422, {}, "provider_failure", "http_422"),
        (500, {}, "provider_failure", "http_500"),
    ],
)
def test_http_errors_map_to_contract_outcomes(
    make_tavily, status, headers, outcome, error_code
) -> None:
    body = json.dumps({"detail": {"error": "explained"}}).encode()
    provider = make_tavily(HttpResponse(status, headers, body))

    response = provider.search("q", limit=5)

    assert response.outcome == outcome
    assert response.error_code == error_code
    assert response.message == "explained"
    assert provider.ledger.used("tavily", NOW) == 0


def test_rate_limit_passes_retry_after(make_tavily) -> None:
    provider = make_tavily(HttpResponse(429, {"retry-after": "45"}, b""))

    assert provider.search("q", limit=5).retry_after_seconds == 45


def test_plan_limit_suspends_until_next_month(make_tavily) -> None:
    provider = make_tavily(HttpResponse(432, {}, b"{}"))

    response = provider.search("q", limit=5)

    assert response.quota_reset_at == datetime(2027, 1, 1, tzinfo=timezone.utc)


def test_network_error_is_unavailable(make_tavily) -> None:
    provider = make_tavily(URLError("timed out"))

    response = provider.search("q", limit=5)

    assert response.outcome == "unavailable"
    assert response.error_code == "network_error"


def test_invalid_json_is_provider_failure_but_still_counted(make_tavily) -> None:
    provider = make_tavily(HttpResponse(200, {}, b"<html>"))

    assert provider.search("q", limit=5).error_code == "invalid_response"
    assert provider.ledger.used("tavily", NOW) == 1


def test_skip_without_api_key(make_tavily) -> None:
    provider = make_tavily(api_key=None)

    assert "TAVILY_API_KEY" in provider.skip_reason(freshness_critical=True)


def test_skip_when_disabled(make_tavily) -> None:
    provider = make_tavily(settings=TavilySettings(enabled=False))

    assert provider.skip_reason(freshness_critical=True) == "disabled"


def test_budget_reserve_is_kept_for_freshness_critical_queries(make_tavily) -> None:
    provider = make_tavily()
    provider.ledger.record("tavily", 7, NOW)

    # 3 credits remain and all 3 are reserved.
    assert "reserved" in provider.skip_reason(freshness_critical=False)
    assert provider.skip_reason(freshness_critical=True) is None


def test_reserve_boundary_allows_last_ordinary_search(make_tavily) -> None:
    provider = make_tavily()
    provider.ledger.record("tavily", 6, NOW)

    assert provider.skip_reason(freshness_critical=False) is None


def test_spent_budget_skips_even_freshness_critical(make_tavily) -> None:
    provider = make_tavily()
    provider.ledger.record("tavily", 10, NOW)

    assert "budget spent" in provider.skip_reason(freshness_critical=True)


def test_settings_validation() -> None:
    with pytest.raises(ValueError):
        TavilySettings(search_depth="deep")

    with pytest.raises(ValueError):
        TavilySettings(max_results=21)

    with pytest.raises(ValueError):
        TavilySettings(monthly_credit_budget=10, freshness_reserve=11)


def test_api_key_from_environment_wins(tmp_path: Path) -> None:
    key_file = tmp_path / "key"
    key_file.write_text("tvly-from-file\n", encoding="utf-8")

    assert tavily_api_key_get(key_file, {"TAVILY_API_KEY": " tvly-env "}) == "tvly-env"
    assert tavily_api_key_get(key_file, {}) == "tvly-from-file"
    assert tavily_api_key_get(tmp_path / "missing", {}) is None


def test_usage_ledger_counts_per_month(tmp_path: Path) -> None:
    ledger = ProviderUsageLedger(tmp_path / "usage.json")
    january = datetime(2027, 1, 2, tzinfo=timezone.utc)

    ledger.record("tavily", 2, NOW)
    ledger.record("tavily", 3, NOW)
    ledger.record("tavily", 1, january)

    assert ledger.used("tavily", NOW) == 5
    assert ledger.used("tavily", january) == 1
    assert ledger.used("other", NOW) == 0
    assert usage_period(NOW) == "2026-12"
    assert next_period_start(datetime(2026, 5, 31, tzinfo=timezone.utc)) == (
        datetime(2026, 6, 1, tzinfo=timezone.utc)
    )


def test_config_loading_and_default_order(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    config = tmp_path / "config.ini"
    config.write_text(
        "[retrieval]\nmin_results = 3\n\n"
        "[tavily]\nsearch_depth = advanced\nmonthly_credit_budget = 50\n"
        f"freshness_reserve = 5\nkey_file = {tmp_path / 'none'}\n\n"
        f"[exa]\nkey_file = {tmp_path / 'none'}\n",
        encoding="utf-8",
    )

    providers = default_providers_build(config, usage_path=tmp_path / "u.json")

    assert retrieval_settings_load(config).min_results == 3
    assert tavily_settings_load(config).search_depth == "advanced"
    assert [p.name for p in providers] == ["discovery", "wikipedia", "tavily", "exa"]
    assert providers[3].skip_reason(freshness_critical=False).startswith("no API key")
    assert providers[2].skip_reason(freshness_critical=True).startswith("no API key")


def test_config_sets_the_discovery_time_limit(tmp_path: Path, monkeypatch) -> None:
    import pytest

    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    config = tmp_path / "config.ini"
    config.write_text(
        f"[retrieval]\ndiscovery_max_seconds = 9.5\n\n[tavily]\nkey_file = {tmp_path / 'none'}\n",
        encoding="utf-8",
    )

    providers = default_providers_build(config, usage_path=tmp_path / "u.json")

    assert providers[0].policy.max_run_seconds == 9.5
    assert retrieval_settings_load(tmp_path / "missing.ini").discovery_max_seconds == 15.0

    config.write_text("[retrieval]\ndiscovery_max_seconds = 0\n", encoding="utf-8")

    with pytest.raises(ValueError, match="discovery_max_seconds"):
        retrieval_settings_load(config)


def test_api_key_in_config_is_rejected(tmp_path: Path) -> None:
    config = tmp_path / "config.ini"
    config.write_text("[tavily]\napi_key = tvly-oops\n", encoding="utf-8")

    with pytest.raises(ValueError, match="not allowed"):
        tavily_settings_load(config)


def test_repository_config_contains_no_api_key() -> None:
    repo_config = Path(__file__).resolve().parents[3] / "config.ini"

    assert "tvly-" not in repo_config.read_text(encoding="utf-8")
    tavily_settings_load(repo_config)  # raises if [tavily] has api_key


def test_request_sends_excluded_domains_and_language(make_tavily) -> None:
    settings = TavilySettings(
        monthly_credit_budget=10,
        freshness_reserve=3,
        exclude_domains=tuple(f"site{i}.test" for i in range(200)),
        language="en",
    )
    provider = make_tavily(HttpResponse(200, {}, ok_body(RESULTS)), settings=settings)

    provider.search("python 3.14", limit=5)

    _, body, _, _ = provider.fake_transport.calls[0]
    assert len(body["exclude_domains"]) == 150  # Tavily's maximum
    assert body["exclude_domains"][0] == "site0.test"
    assert body["language"] == "en"
    assert body["filter_by_language"] is True


def test_config_wires_excluded_domains_and_language(tmp_path: Path, monkeypatch) -> None:
    from local_search.result_filter import DEFAULT_EXCLUDED_DOMAINS

    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    config = tmp_path / "config.ini"
    config.write_text(
        "[retrieval]\nexcluded_domains = Instagram.com,\n  quora.com\n"
        "latin_script_only = false\n\n"
        f"[tavily]\nlanguage = EN\nkey_file = {tmp_path / 'none'}\n\n"
        f"[exa]\nkey_file = {tmp_path / 'none'}\n",
        encoding="utf-8",
    )

    settings = retrieval_settings_load(config)
    discovery, _wikipedia, tavily, exa = default_providers_build(
        config, usage_path=tmp_path / "u.json"
    )

    assert settings.excluded_domains == ("instagram.com", "quora.com")
    assert settings.latin_script_only is False
    assert discovery.excluded_domains == ("instagram.com", "quora.com")
    assert tavily.settings.exclude_domains == ("instagram.com", "quora.com")
    assert exa.settings.exclude_domains == ("instagram.com", "quora.com")
    assert tavily.settings.language == "en"

    # Without the option the built-in list applies; an empty value means none.
    config.write_text("[retrieval]\nmin_results = 2\n", encoding="utf-8")
    assert retrieval_settings_load(config).excluded_domains == DEFAULT_EXCLUDED_DOMAINS
    config.write_text("[retrieval]\nexcluded_domains =\n", encoding="utf-8")
    assert retrieval_settings_load(config).excluded_domains == ()


def test_result_filter_build_uses_configured_domains(tmp_path: Path) -> None:
    from local_search.provider_config import result_filter_build
    from local_search.provider_contract import SearchProviderResult

    config = tmp_path / "config.ini"
    config.write_text("[retrieval]\nexcluded_domains = blocked.test\n", encoding="utf-8")

    outcome = result_filter_build(config)(
        "python release",
        (
            SearchProviderResult("Python release", "https://blocked.test/", "Python release"),
            SearchProviderResult("Python release", "https://ok.test/", "Python release"),
        ),
    )

    assert [r.url for r in outcome.kept] == ["https://ok.test/"]
    assert outcome.dropped == (("excluded_domain", 1),)


def test_repository_config_excludes_social_media_and_answer_farms() -> None:
    repo_config = Path(__file__).resolve().parents[3] / "config.ini"
    settings = retrieval_settings_load(repo_config)

    assert {"instagram.com", "facebook.com", "brainly.com"} <= set(settings.excluded_domains)
    assert tavily_settings_load(repo_config).language == "en"
