import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from local_search.exa import (
    EXA_SEARCH_URL,
    ExaProvider,
    ExaSettings,
    exa_api_key_get,
    exa_results_normalize,
)
from local_search.provider_usage import ProviderUsageLedger
from local_search.tavily import HttpResponse

NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)
API_KEY = "exa-test-key"


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append((url, json.loads(body), headers, timeout))
        response = self.responses.pop(0)

        if isinstance(response, Exception):
            raise response

        return response


def body(results, cost=0.012):
    payload = {"results": results, "requestId": "r1"}

    if cost is not None:
        payload["costDollars"] = {"total": cost}

    return json.dumps(payload).encode("utf-8")


RESULTS = [
    {"title": "Windows 11 market share", "url": "https://stats.test/w11",
     "highlights": ["Windows 11 ran on 73.8% of", "Windows PCs in November."]},
    {"title": "No highlights", "url": "https://text.test/a", "text": "Plain text."},
    {"title": "Duplicate", "url": "https://stats.test/w11", "highlights": ["dup"]},
    {"title": "Bad URL", "url": "ftp://bad.test/x", "highlights": ["x"]},
]


@pytest.fixture
def make_exa(tmp_path: Path):
    def build(*responses, settings=None, api_key=API_KEY):
        transport = FakeTransport(*responses)
        ledger = ProviderUsageLedger(tmp_path / "usage.json")
        provider = ExaProvider(
            settings=settings or ExaSettings(monthly_budget_dollars=0.05),
            ledger=ledger,
            api_key=api_key,
            transport=transport,
            clock=lambda: NOW,
        )
        provider.fake_transport = transport
        provider.fake_ledger = ledger
        return provider

    return build


def test_results_join_highlights_and_skip_duplicates_and_bad_urls():
    results = exa_results_normalize({"results": RESULTS}, limit=5)

    assert [(r.title, r.snippet) for r in results] == [
        ("Windows 11 market share", "Windows 11 ran on 73.8% of ... Windows PCs in November."),
        ("No highlights", "Plain text."),
    ]


def test_search_sends_key_highlights_and_excluded_domains_and_records_cost(make_exa):
    provider = make_exa(
        HttpResponse(200, {}, body(RESULTS)),
        settings=ExaSettings(monthly_budget_dollars=0.05, exclude_domains=("cgaa.org",)),
    )

    response = provider.search("are people converting to windows 11", limit=5)

    assert response.outcome == "results"
    url, sent, headers, _timeout = provider.fake_transport.calls[0]
    assert url == EXA_SEARCH_URL
    assert headers["x-api-key"] == API_KEY
    assert sent["type"] == "auto"
    assert sent["numResults"] == 5
    assert sent["contents"] == {"highlights": {"maxCharacters": 1200}}
    assert sent["excludeDomains"] == ["cgaa.org"]
    # $0.012, in microdollars.
    assert provider.fake_ledger.used("exa", NOW) == 12_000


def test_cost_is_estimated_when_the_response_omits_it(make_exa):
    provider = make_exa(HttpResponse(200, {}, body([], cost=None)))

    response = provider.search("q", limit=5)

    assert response.outcome == "zero_results"
    # auto ($0.007) + 5 pages of highlights ($0.005).
    assert provider.fake_ledger.used("exa", NOW) == 12_000


def test_budget_is_checked_before_searching(make_exa):
    provider = make_exa(settings=ExaSettings(monthly_budget_dollars=0.02))

    assert provider.skip_reason(freshness_critical=False) is None

    provider.fake_ledger.record("exa", 10_000, NOW)

    # $0.010 spent + $0.012 for the next search > $0.02.
    assert provider.skip_reason(freshness_critical=True).startswith("monthly budget spent")


def test_missing_key_skips_without_contacting_exa(make_exa):
    provider = make_exa(api_key=None)

    assert provider.skip_reason(freshness_critical=False).startswith("no API key")
    assert provider.search("q", limit=5).error_code == "not_configured"
    assert provider.fake_transport.calls == []


@pytest.mark.parametrize(
    ("status", "outcome"),
    [
        (429, "rate_limited"),
        (402, "quota_exhausted"),
        (401, "unavailable"),
        (500, "provider_failure"),
    ],
)
def test_http_errors_map_to_outcomes_and_cost_nothing(make_exa, status, outcome):
    provider = make_exa(HttpResponse(status, {"Retry-After": "7"}, b'{"error": "nope"}'))

    response = provider.search("q", limit=5)

    assert response.outcome == outcome
    assert provider.fake_ledger.used("exa", NOW) == 0

    if status == 429:
        assert response.retry_after_seconds == 7


def test_network_error_is_unavailable(make_exa):
    provider = make_exa(OSError("no route"))

    assert provider.search("q", limit=5).error_code == "network_error"


def test_key_never_appears_in_repr(make_exa):
    assert API_KEY not in repr(make_exa())


def test_key_comes_from_env_then_file(tmp_path: Path):
    key_file = tmp_path / "exa_api_key"
    key_file.write_text("from-file\n", encoding="utf-8")
    key_file.chmod(0o600)

    assert exa_api_key_get(key_file, environ={"EXA_API_KEY": "from-env"}) == "from-env"
    assert exa_api_key_get(key_file, environ={}) == "from-file"
    assert exa_api_key_get(tmp_path / "missing", environ={}) is None


def test_settings_are_validated():
    with pytest.raises(ValueError):
        ExaSettings(search_type="deep")

    with pytest.raises(ValueError):
        ExaSettings(max_results=25)


def test_api_key_in_config_is_rejected(tmp_path: Path):
    from local_search.provider_config import exa_settings_load

    config = tmp_path / "config.ini"
    config.write_text("[exa]\napi_key = oops\n", encoding="utf-8")

    with pytest.raises(ValueError, match="not allowed"):
        exa_settings_load(config)


def test_published_date_and_budget_share(make_exa):
    results = exa_results_normalize(
        {
            "results": [
                {"url": "https://a.test/", "title": "A", "publishedDate": "2024-05-31T00:00:00.000Z"},
                {"url": "https://b.test/", "title": "B", "publishedDate": "unknown"},
                {"url": "https://c.test/", "title": "C"},
            ]
        },
        limit=5,
    )

    assert [result.published for result in results] == ["2024-05-31", None, None]
