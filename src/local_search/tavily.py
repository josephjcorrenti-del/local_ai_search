"""Tavily general-web search provider.

API: POST https://api.tavily.com/search with ``Authorization: Bearer``.
``basic`` searches cost 1 credit and ``advanced`` searches cost 2.

The API key is read from the ``TAVILY_API_KEY`` environment variable or
from a key file outside the repository; it is never read from config.ini,
logged, or stored in artifacts.

Usage is counted in a local monthly ledger. When the monthly budget is
spent the provider is skipped without contacting Tavily. The last
``freshness_reserve`` credits are kept for freshness-critical queries.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from local_search.log import log_event
from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
)
from local_search.provider_usage import ProviderUsageLedger, next_period_start


TAVILY_PROVIDER_NAME = "tavily"
# Tavily accepts at most this many exclude_domains.
TAVILY_MAX_EXCLUDE_DOMAINS = 150
TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_API_KEY_ENV = "TAVILY_API_KEY"
DEFAULT_KEY_FILE = Path("~/.config/local_ai_search/tavily_api_key")

SEARCH_DEPTH_CREDITS = {
    "ultra-fast": 1,
    "fast": 1,
    "basic": 1,
    "advanced": 2,
}

MAX_RESPONSE_BYTES = 2_000_000


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


Transport = Callable[[str, bytes, dict[str, str], float], HttpResponse]


@dataclass(frozen=True)
class TavilySettings:
    """Tavily options from the [tavily] section of config.ini."""

    enabled: bool = True
    search_depth: str = "basic"
    max_results: int = 5
    # Sent to Tavily so excluded sites do not take result slots. Set from
    # [retrieval] excluded_domains, not from [tavily].
    exclude_domains: tuple[str, ...] = ()
    # ISO 639-1 code such as "en". When set, Tavily drops results in other
    # languages (filter_by_language). Empty sends no language filter.
    language: str = ""
    timeout_seconds: float = 20.0
    monthly_credit_budget: int = 1_000
    # Tavily's own limit; the budget above stays below it.
    plan_credits: int = 1_000
    freshness_reserve: int = 100
    key_file: Path = DEFAULT_KEY_FILE

    def __post_init__(self) -> None:
        if self.search_depth not in SEARCH_DEPTH_CREDITS:
            raise ValueError(
                f"unsupported Tavily search_depth: {self.search_depth}"
            )

        if not 1 <= self.max_results <= 20:
            raise ValueError("Tavily max_results must be between 1 and 20")

        if self.monthly_credit_budget < 0 or self.freshness_reserve < 0:
            raise ValueError("Tavily budget values must be nonnegative")

        if self.freshness_reserve > self.monthly_credit_budget:
            raise ValueError(
                "Tavily freshness_reserve cannot exceed monthly_credit_budget"
            )


def tavily_api_key_get(
    key_file: Path = DEFAULT_KEY_FILE,
    environ: Mapping[str, str] | None = None,
) -> str | None:
    """Return the API key from the environment or the key file."""
    env = os.environ if environ is None else environ
    key = env.get(TAVILY_API_KEY_ENV, "").strip()

    if key:
        return key

    path = key_file.expanduser()

    try:
        key = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None

    try:
        if path.stat().st_mode & 0o077:
            log_event(
                "tavily.key_file.permissions",
                level="WARNING",
                path=str(path),
                error_message="key file is readable by other users; "
                "run chmod 600 on it",
            )
    except OSError:
        pass

    return key or None


def _urllib_transport(
    url: str,
    body: bytes,
    headers: dict[str, str],
    timeout: float,
) -> HttpResponse:
    request = Request(url, data=body, headers=headers, method="POST")

    try:
        with urlopen(request, timeout=timeout) as response:
            return HttpResponse(
                status=response.status,
                headers=dict(response.headers.items()),
                body=response.read(MAX_RESPONSE_BYTES + 1),
            )
    except HTTPError as exc:
        return HttpResponse(
            status=exc.code,
            headers=dict(exc.headers.items()) if exc.headers else {},
            body=exc.read(MAX_RESPONSE_BYTES + 1) if exc.fp else b"",
        )


def _retry_after_get(headers: Mapping[str, str]) -> int | None:
    for name, value in headers.items():
        if name.lower() != "retry-after":
            continue

        try:
            seconds = int(str(value).strip())
        except ValueError:
            return None

        return seconds if seconds >= 0 else None

    return None


def _error_message_get(body: bytes) -> str | None:
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None

    if isinstance(data, dict):
        detail = data.get("detail")

        if isinstance(detail, dict) and isinstance(detail.get("error"), str):
            return detail["error"]

        if isinstance(detail, str):
            return detail

        if isinstance(data.get("error"), str):
            return data["error"]

    return None


def tavily_results_normalize(
    payload: Any,
    *,
    limit: int,
) -> tuple[SearchProviderResult, ...]:
    """Convert Tavily results, dropping scores and invalid entries."""
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Tavily response has no results list")

    results: list[SearchProviderResult] = []
    seen: set[str] = set()

    for item in payload["results"]:
        if not isinstance(item, dict):
            continue

        url = item.get("url")

        if not isinstance(url, str) or url in seen:
            continue

        try:
            result = SearchProviderResult(
                title=str(item.get("title") or "").strip(),
                url=url.strip(),
                snippet=str(item.get("content") or "").strip(),
            )
        except ValueError:
            continue

        seen.add(url)
        results.append(result)

        if len(results) >= limit:
            break

    return tuple(results)


class TavilyProvider:
    """General-web search through Tavily, within a local credit budget."""

    name = TAVILY_PROVIDER_NAME
    requires_network = True
    coverage = "general"
    paid = True

    def __init__(
        self,
        *,
        settings: TavilySettings,
        ledger: ProviderUsageLedger,
        api_key: str | None,
        transport: Transport | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = settings
        self.ledger = ledger
        self._api_key = api_key
        self.transport = transport or _urllib_transport
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        # Never include the API key.
        return f"TavilyProvider(search_depth={self.settings.search_depth!r})"

    @property
    def credits_per_search(self) -> int:
        return SEARCH_DEPTH_CREDITS[self.settings.search_depth]

    def budget_used(self) -> float:
        """Share of this month's budget spent, 0 to 1 (see paid_order)."""
        budget = self.settings.monthly_credit_budget
        return self.ledger.used(self.name, self.clock()) / budget if budget > 0 else 1.0

    def searches_left(self) -> int:
        """Searches left this month to Tavily's own limit (see search_budget)."""
        if not self.settings.enabled or not self._api_key:
            return 0

        left = self.settings.plan_credits - self.ledger.used(self.name, self.clock())
        return max(left, 0) // self.credits_per_search

    def skip_reason(self, *, freshness_critical: bool) -> str | None:
        """Why this provider must not be called now, or None.

        A skip is not a provider failure: it does not count toward backoff
        or the circuit breaker.
        """
        if not self.settings.enabled:
            return "disabled"

        if not self._api_key:
            return (
                f"no API key: set {TAVILY_API_KEY_ENV} or create "
                f"{self.settings.key_file}"
            )

        used = self.ledger.used(self.name, self.clock())
        remaining = self.settings.monthly_credit_budget - used

        if remaining < self.credits_per_search:
            return (
                f"monthly budget spent ({used}/"
                f"{self.settings.monthly_credit_budget} credits)"
            )

        if (
            not freshness_critical
            and remaining - self.credits_per_search
            < self.settings.freshness_reserve
        ):
            return (
                f"remaining {remaining} credits are reserved for "
                "freshness-critical queries"
            )

        return None

    def _response(
        self,
        query: str,
        outcome: str,
        **fields: Any,
    ) -> SearchProviderResponse:
        return SearchProviderResponse(
            provider=self.name,
            query=query,
            outcome=outcome,
            **fields,
        )

    def search(self, query: str, *, limit: int) -> SearchProviderResponse:
        if not self._api_key:
            return self._response(
                query,
                "unavailable",
                error_code="not_configured",
                message=f"{TAVILY_API_KEY_ENV} is not set",
            )

        # Tavily charges per search, not per result: ask for max_results
        # (at least limit) so results dropped by the filter or the per-site
        # cap leave others to use; the retrieval chain cuts to its limit.
        max_results = max(1, min(max(limit, self.settings.max_results), 20))
        body = json.dumps(
            {
                "query": query,
                "search_depth": self.settings.search_depth,
                "max_results": max_results,
                "include_answer": False,
                "include_raw_content": False,
                **(
                    {
                        "exclude_domains": list(
                            self.settings.exclude_domains[:TAVILY_MAX_EXCLUDE_DOMAINS]
                        )
                    }
                    if self.settings.exclude_domains
                    else {}
                ),
                **(
                    {
                        "language": self.settings.language,
                        "filter_by_language": True,
                    }
                    if self.settings.language
                    else {}
                ),
                "include_images": False,
                "include_usage": True,
            }
        ).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "local_search/0.1",
        }

        try:
            http = self.transport(
                TAVILY_SEARCH_URL,
                body,
                headers,
                self.settings.timeout_seconds,
            )
        except (URLError, socket.timeout, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            return self._response(
                query,
                "unavailable",
                error_code="network_error",
                message=f"cannot reach Tavily: {reason}",
            )

        return self._http_response_map(query, http, max_results)

    def _http_response_map(
        self,
        query: str,
        http: HttpResponse,
        max_results: int,
    ) -> SearchProviderResponse:
        now = self.clock()
        message = _error_message_get(http.body)

        if http.status == 200:
            # Tavily charges for every successful request, even one whose
            # body cannot be read, so count it before parsing.
            credits = self.credits_per_search
            payload: Any = None

            try:
                payload = json.loads(http.body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass

            usage = payload.get("usage") if isinstance(payload, dict) else None

            if isinstance(usage, dict) and isinstance(usage.get("credits"), int):
                credits = usage["credits"]

            used = self.ledger.record(self.name, credits, now)
            remaining = max(self.settings.monthly_credit_budget - used, 0)

            if len(http.body) > MAX_RESPONSE_BYTES:
                return self._response(
                    query,
                    "provider_failure",
                    error_code="response_too_large",
                    message="Tavily response exceeded the size limit",
                )

            try:
                results = tavily_results_normalize(payload, limit=max_results)
            except ValueError as exc:
                return self._response(
                    query,
                    "provider_failure",
                    error_code="invalid_response",
                    message=f"cannot read Tavily response: {exc}",
                )

            if not results:
                return self._response(
                    query,
                    "zero_results",
                    quota_remaining=remaining,
                )

            return self._response(
                query,
                "results",
                results=results,
                quota_remaining=remaining,
            )

        if http.status == 429:
            return self._response(
                query,
                "rate_limited",
                error_code="http_429",
                message=message or "Tavily rate limit reached",
                retry_after_seconds=_retry_after_get(http.headers),
            )

        if http.status in {432, 433}:
            return self._response(
                query,
                "quota_exhausted",
                error_code=f"http_{http.status}",
                message=message or "Tavily plan or pay-as-you-go limit reached",
                quota_remaining=0,
                quota_reset_at=next_period_start(now),
            )

        if http.status in {401, 403}:
            return self._response(
                query,
                "unavailable",
                error_code=f"http_{http.status}",
                message=message or "Tavily rejected the API key",
            )

        if http.status == 434:
            return self._response(
                query,
                "unavailable",
                error_code="http_434",
                message=message or "Tavily capacity is temporarily exceeded",
            )

        return self._response(
            query,
            "provider_failure",
            error_code=f"http_{http.status}",
            message=message or f"Tavily returned HTTP {http.status}",
        )
