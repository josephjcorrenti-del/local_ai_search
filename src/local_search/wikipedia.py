"""Wikipedia search provider: free, no account, no credits.

API: GET https://<language>.wikipedia.org/w/api.php, a full-text search
(``generator=search``) that also returns each article's plain-text
introduction (``prop=extracts``), its URL, and whether it is a
disambiguation page, in one request.

It runs after discovery and before Tavily. Many evaluation questions are
encyclopedic ("Tell me about the uss enterprise", "what is sqlite?"), and
Wikipedia's introductions are reliable where content farms were not
(cgaa.org, newfounding.com). It is searched with the question's topic
words (``query_search_text``), and every result still passes the
relevance filter.

Wikimedia asks API clients to send a User-Agent that identifies them and,
ideally, a contact; ``[wikipedia] contact`` adds one. ``maxlag`` makes
the API refuse requests while its replicas lag, rather than add load.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
import json
import re
import time
from typing import Any
from urllib.parse import urlencode

from local_search.query_relevance import query_search_text
from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
)
from local_search.url_safety import UnsafeUrlError
from local_search.web_page import FetchedResource, WebFetchError, web_resource_fetch

WIKIPEDIA_PROVIDER_NAME = "wikipedia"
# Seconds of replica lag above which the API refuses the request.
MAXLAG_SECONDS = 5
MAX_RESPONSE_BYTES = 2_000_000
BUSY_ERROR = "cirrussearch-too-busy-error"
BUSY_RETRY_SECONDS = 2.0
# The API returns at most 20 introductions per request.
MAX_RESULTS = 20

Fetcher = Callable[..., FetchedResource]


@dataclass(frozen=True)
class WikipediaSettings:
    """Options from the [wikipedia] section of config.ini."""

    enabled: bool = True
    language: str = "en"
    max_results: int = 10
    timeout_seconds: float = 10.0
    # Characters of each article's introduction used as its snippet.
    extract_chars: int = 1200
    # Optional contact (a URL or email address) for the User-Agent.
    contact: str = ""
    # Look up names in the question that mean several things, so the
    # orchestrator can ask which one was meant (ambiguity.py).
    ask_ambiguous: bool = True
    # Free pictures from the articles an answer cites (pictures.py).
    pictures: bool = True

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z]{2,3}(-[a-z]+)?", self.language):
            raise ValueError("[wikipedia] language must be a code like en or pt")

        if not 1 <= self.max_results <= MAX_RESULTS:
            raise ValueError(f"[wikipedia] max_results must be 1-{MAX_RESULTS}")

        if self.timeout_seconds <= 0 or self.extract_chars < 100:
            raise ValueError("[wikipedia] timeout_seconds and extract_chars are too small")


def wikipedia_user_agent(contact: str) -> str:
    detail = f"personal research tool; {contact}" if contact else "personal research tool"
    return f"local_search/0.1 ({detail})"


def wikipedia_search_url(settings: WikipediaSettings, query: str, limit: int) -> str:
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": query,
        "gsrlimit": str(limit),
        "gsrnamespace": "0",
        "prop": "extracts|info|pageprops",
        "ppprop": "disambiguation",
        "exintro": "1",
        "explaintext": "1",
        "exlimit": "max",
        "exchars": str(settings.extract_chars),
        "inprop": "url",
        "redirects": "1",
        "maxlag": str(MAXLAG_SECONDS),
    }
    return f"https://{settings.language}.wikipedia.org/w/api.php?{urlencode(params)}"


def wikipedia_results_normalize(payload: Any, *, limit: int) -> tuple[SearchProviderResult, ...]:
    """Articles in search order, without disambiguation pages or empty intros."""
    if not isinstance(payload, dict):
        raise ValueError("Wikipedia response is not an object")

    query = payload.get("query")

    if query is None:
        # No "query" key: the search matched nothing.
        return ()

    pages = query.get("pages") if isinstance(query, dict) else None

    if not isinstance(pages, list):
        raise ValueError("Wikipedia response has no pages list")

    def order(page: dict[str, Any]) -> int:
        index = page.get("index")
        return index if isinstance(index, int) else MAX_RESULTS + 1

    results: list[SearchProviderResult] = []

    for page in sorted((p for p in pages if isinstance(p, dict)), key=order):
        pageprops = page.get("pageprops")

        if isinstance(pageprops, dict) and "disambiguation" in pageprops:
            continue

        extract = " ".join(str(page.get("extract") or "").split())
        url = page.get("fullurl")

        if not extract or not isinstance(url, str):
            continue

        try:
            results.append(
                SearchProviderResult(
                    title=str(page.get("title") or "").strip(),
                    url=url.strip(),
                    snippet=extract,
                )
            )
        except ValueError:
            continue

        if len(results) >= limit:
            break

    return tuple(results)


class WikipediaProvider:
    """Encyclopedia search through the Wikipedia API (no key, no credits)."""

    name = WIKIPEDIA_PROVIDER_NAME
    requires_network = True
    # Not the whole web, but not limited to sites local_search already
    # knows either: no "familiar" warning.
    coverage = "encyclopedia"

    def __init__(
        self,
        *,
        settings: WikipediaSettings | None = None,
        fetcher: Fetcher | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.sleep = sleep
        self.settings = settings or WikipediaSettings()
        self.fetcher = fetcher or partial(
            web_resource_fetch,
            user_agent=wikipedia_user_agent(self.settings.contact),
        )

    def _response(self, query: str, outcome: str, **fields: Any) -> SearchProviderResponse:
        return SearchProviderResponse(provider=self.name, query=query, outcome=outcome, **fields)

    def search(self, query: str, *, limit: int) -> SearchProviderResponse:
        response = self._search_once(query, limit=limit)

        if response.error_code == BUSY_ERROR:
            # Passes in seconds (2026-12-27); one retry, then the web.
            self.sleep(BUSY_RETRY_SECONDS)
            response = self._search_once(query, limit=limit)

        return response

    def _search_once(self, query: str, *, limit: int) -> SearchProviderResponse:
        # Free, so ask for max_results: the filter drops off-topic articles
        # and the chain cuts to its limit.
        wanted = max(1, min(max(limit, self.settings.max_results), MAX_RESULTS))

        try:
            resource = self.fetcher(
                # Topic words only: asking words become search words.
                wikipedia_search_url(self.settings, query_search_text(query), wanted),
                accept="application/json",
                allowed_media_types=frozenset({"application/json"}),
                max_bytes=MAX_RESPONSE_BYTES,
                timeout_seconds=self.settings.timeout_seconds,
            )
        except WebFetchError as exc:
            if exc.status == 429:
                return self._response(
                    query, "rate_limited", error_code="http_429", message=str(exc)
                )

            if exc.status is None:
                return self._response(
                    query,
                    "unavailable",
                    error_code="network_error",
                    message=f"cannot reach Wikipedia: {exc}",
                )

            return self._response(
                query, "provider_failure", error_code=f"http_{exc.status}", message=str(exc)
            )
        except (UnsafeUrlError, ValueError) as exc:
            return self._response(
                query, "provider_failure", error_code="invalid_request", message=str(exc)
            )

        try:
            payload = json.loads(resource.text())
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return self._response(
                query,
                "provider_failure",
                error_code="invalid_response",
                message=f"cannot read Wikipedia response: {exc}",
            )

        error = payload.get("error") if isinstance(payload, dict) else None

        if isinstance(error, dict):
            code = str(error.get("code") or "error")

            if code == "maxlag":
                return self._response(
                    query,
                    "rate_limited",
                    error_code="maxlag",
                    message="Wikipedia is busy (replica lag)",
                    retry_after_seconds=MAXLAG_SECONDS,
                )

            return self._response(
                query,
                "provider_failure",
                error_code=code,
                message=str(error.get("info") or code),
            )

        try:
            results = wikipedia_results_normalize(payload, limit=wanted)
        except ValueError as exc:
            return self._response(
                query, "provider_failure", error_code="invalid_response", message=str(exc)
            )

        if not results:
            return self._response(query, "zero_results")

        return self._response(query, "results", results=results)
