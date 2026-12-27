import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from local_search.provider_config import default_providers_build, wikipedia_settings_load
from local_search.web_page import FetchedResource, WebFetchError
from local_search.wikipedia import (
    WikipediaProvider,
    WikipediaSettings,
    wikipedia_results_normalize,
    wikipedia_search_url,
    wikipedia_user_agent,
)


def page(index, title, extract="An article.", *, disambiguation=False, url=True):
    item = {"index": index, "title": title, "extract": extract}

    if url:
        item["fullurl"] = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"

    if disambiguation:
        item["pageprops"] = {"disambiguation": ""}

    return item


class FakeFetch:
    def __init__(self, body=None, error=None):
        self.body = body
        self.error = error
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))

        if self.error is not None:
            raise self.error

        text = self.body if isinstance(self.body, str) else json.dumps(self.body)
        return FetchedResource(
            url=url,
            content_type="application/json",
            media_type="application/json",
            body=text.encode("utf-8"),
        )


def test_search_url_asks_for_intros_urls_and_disambiguation_flags():
    url = wikipedia_search_url(WikipediaSettings(language="pt"), "uss enterprise", 10)
    parts = urlsplit(url)
    params = {key: values[0] for key, values in parse_qs(parts.query).items()}

    assert parts.netloc == "pt.wikipedia.org"
    assert params["gsrsearch"] == "uss enterprise"
    assert params["gsrlimit"] == "10"
    assert params["prop"] == "extracts|info|pageprops"
    assert params["exintro"] == params["explaintext"] == "1"
    assert params["maxlag"] == "5"


def test_user_agent_adds_the_contact_only_when_set():
    assert wikipedia_user_agent("") == "local_search/0.1 (personal research tool)"
    assert wikipedia_user_agent("https://example.org") == (
        "local_search/0.1 (personal research tool; https://example.org)"
    )


def test_results_follow_search_order_without_disambiguation_or_empty_pages():
    payload = {
        "query": {
            "pages": [
                page(3, "USS Enterprise (CVN-65)", "The first nuclear-powered\n\ncarrier."),
                page(1, "USS Enterprise", "USS Enterprise may refer to:", disambiguation=True),
                page(2, "USS Enterprise (CV-6)", "A Yorktown-class carrier."),
                page(4, "Empty", ""),
                page(5, "No URL", url=False),
            ]
        }
    }

    results = wikipedia_results_normalize(payload, limit=5)

    assert [result.title for result in results] == [
        "USS Enterprise (CV-6)",
        "USS Enterprise (CVN-65)",
    ]
    # Whitespace is collapsed.
    assert results[1].snippet == "The first nuclear-powered carrier."


def test_no_query_key_means_no_match():
    assert wikipedia_results_normalize({"batchcomplete": True}, limit=5) == ()


def test_search_returns_results_and_asks_for_max_results():
    fetch = FakeFetch({"query": {"pages": [page(1, "Winter Is Coming")]}})
    provider = WikipediaProvider(settings=WikipediaSettings(max_results=10), fetcher=fetch)

    response = provider.search("Tell me about winter is coming", limit=5)

    assert response.outcome == "results"
    assert response.results[0].url == "https://en.wikipedia.org/wiki/Winter_Is_Coming"
    url, kwargs = fetch.calls[0]
    params = {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}
    # Searched with the topic words: "tell me about" returned Star Trek pages.
    assert params["gsrsearch"] == "winter coming"
    assert params["gsrlimit"] == "10"
    assert kwargs["allowed_media_types"] == frozenset({"application/json"})


@pytest.mark.parametrize(
    ("fetch", "outcome", "code"),
    [
        (FakeFetch(error=WebFetchError("HTTP 429", status=429)), "rate_limited", "http_429"),
        (FakeFetch(error=WebFetchError("connection refused")), "unavailable", "network_error"),
        (FakeFetch(error=WebFetchError("HTTP 503", status=503)), "provider_failure", "http_503"),
        (FakeFetch({"error": {"code": "maxlag", "info": "lag"}}), "rate_limited", "maxlag"),
        (FakeFetch({"error": {"code": "badvalue", "info": "bad"}}), "provider_failure", "badvalue"),
        (FakeFetch("not json"), "provider_failure", "invalid_response"),
        (FakeFetch({"query": {"pages": "x"}}), "provider_failure", "invalid_response"),
    ],
)
def test_errors_map_to_provider_outcomes(fetch, outcome, code):
    response = WikipediaProvider(fetcher=fetch).search("q", limit=5)

    assert response.outcome == outcome
    assert response.error_code == code


def test_no_articles_is_zero_results():
    response = WikipediaProvider(fetcher=FakeFetch({"batchcomplete": True})).search("q", limit=5)

    assert response.outcome == "zero_results"


def test_settings_are_validated():
    with pytest.raises(ValueError):
        WikipediaSettings(language="en.evil.com")

    with pytest.raises(ValueError):
        WikipediaSettings(max_results=50)


def test_config_turns_wikipedia_off_and_sets_options(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    config = tmp_path / "config.ini"
    config.write_text(
        "[wikipedia]\nlanguage = DE\nmax_results = 4\ncontact = https://example.org\n\n"
        f"[tavily]\nkey_file = {tmp_path / 'none'}\n",
        encoding="utf-8",
    )

    settings = wikipedia_settings_load(config)
    assert (settings.language, settings.max_results, settings.contact) == (
        "de",
        4,
        "https://example.org",
    )

    config.write_text(
        f"[wikipedia]\nenabled = false\n\n[tavily]\nkey_file = {tmp_path / 'none'}\n\n"
        "[exa]\nenabled = false\n",
        encoding="utf-8",
    )
    names = [p.name for p in default_providers_build(config, usage_path=tmp_path / "u.json")]
    assert names == ["discovery", "tavily"]


def test_a_busy_search_is_tried_once_more():
    busy = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is too busy."}}
    waits = []

    fetch = FakeFetch(busy)
    response = WikipediaProvider(fetcher=fetch, sleep=waits.append).search("q", limit=5)
    assert (response.outcome, len(fetch.calls), len(waits)) == ("provider_failure", 2, 1)

    def then_ready(url, **kwargs):
        fetch.body = busy if not waits[1:] else {"query": {"pages": [page(1, "Q")]}}
        return fetch(url, **kwargs)

    response = WikipediaProvider(fetcher=then_ready, sleep=waits.append).search("q", limit=5)
    assert response.outcome == "results"
