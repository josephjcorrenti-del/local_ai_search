"""Exa general-web search provider, paid like Tavily.

API: POST https://api.exa.ai/search with an ``x-api-key`` header. Exa
prices in dollars, not credits (2026-12): an ``auto`` search of up to 10
results is $0.007, and each page's highlights $0.001, so five results cost
about $0.012. The free plan resets to $10 on the first of each month.
Each response reports its cost (``costDollars.total``), which the local
ledger records in microdollars under ``exa``; when the monthly budget is
spent the provider is skipped without contacting Exa.

The retrieval chain makes at most one paid search per question. Exa and
Tavily take turns by the share of the monthly budget each has used
(``budget_used``), and each covers for the other when it is skipped or
fails.

The API key comes from ``EXA_API_KEY`` or a key file outside the
repository; it is never read from config.ini, logged, or stored.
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
from urllib.error import URLError

from local_search.log import log_event
from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
    published_day,
)
from local_search.provider_usage import ProviderUsageLedger, next_period_start
from local_search.tavily import (
    MAX_RESPONSE_BYTES,
    Transport,
    _error_message_get,
    _retry_after_get,
    _urllib_transport,
)

EXA_PROVIDER_NAME = "exa"
EXA_SEARCH_URL = "https://api.exa.ai/search"
EXA_API_KEY_ENV = "EXA_API_KEY"
DEFAULT_KEY_FILE = Path("~/.config/local_ai_search/exa_api_key")
# Exa accepts up to 1200 excludeDomains.
EXA_MAX_EXCLUDE_DOMAINS = 1200
# Results above 10 cost extra.
EXA_MAX_RESULTS = 10
MICRODOLLARS = 1_000_000

# Dollars per search by type, for up to 10 results (exa.ai/pricing,
# 2026-12), and per page of highlights. Used to check the budget before a
# search and when a response does not report its cost.
SEARCH_TYPE_DOLLARS = {"lite": 0.004, "instant": 0.004, "fast": 0.007, "auto": 0.007}
PAGE_CONTENT_DOLLARS = 0.001


@dataclass(frozen=True)
class ExaSettings:
    """Exa options from the [exa] section of config.ini."""

    enabled: bool = True
    search_type: str = "auto"
    max_results: int = 5
    # Characters of highlights kept per page.
    highlight_chars: int = 1200
    timeout_seconds: float = 20.0
    monthly_budget_dollars: float = 9.50
    # Exa's own limit; the budget above stays below it.
    plan_dollars: float = 10.0
    key_file: Path = DEFAULT_KEY_FILE
    # Set from [retrieval] excluded_domains, not from [exa].
    exclude_domains: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.search_type not in SEARCH_TYPE_DOLLARS:
            raise ValueError(f"unsupported Exa search_type: {self.search_type}")

        if not 1 <= self.max_results <= EXA_MAX_RESULTS:
            raise ValueError(f"Exa max_results must be between 1 and {EXA_MAX_RESULTS}")

        if self.monthly_budget_dollars < 0 or self.highlight_chars < 100:
            raise ValueError("Exa budget must be nonnegative and highlight_chars at least 100")

    def search_cost_estimate(self, results: int) -> float:
        return SEARCH_TYPE_DOLLARS[self.search_type] + results * PAGE_CONTENT_DOLLARS


def exa_api_key_get(
    key_file: Path = DEFAULT_KEY_FILE,
    environ: Mapping[str, str] | None = None,
) -> str | None:
    """Return the API key from the environment or the key file."""
    env = os.environ if environ is None else environ
    key = env.get(EXA_API_KEY_ENV, "").strip()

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
                "exa.key_file.permissions",
                level="WARNING",
                path=str(path),
                error_message="key file is readable by other users; run chmod 600 on it",
            )
    except OSError:
        pass

    return key or None


def exa_results_normalize(payload: Any, *, limit: int) -> tuple[SearchProviderResult, ...]:
    """Convert Exa results; the highlights become the snippet."""
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Exa response has no results list")

    results: list[SearchProviderResult] = []
    seen: set[str] = set()

    for item in payload["results"]:
        if not isinstance(item, dict):
            continue

        url = item.get("url")

        if not isinstance(url, str) or url in seen:
            continue

        highlights = item.get("highlights")
        parts = (
            [str(part).strip() for part in highlights if str(part).strip()]
            if isinstance(highlights, list)
            else []
        )
        snippet = " ... ".join(parts) or str(item.get("text") or "").strip()

        try:
            result = SearchProviderResult(
                title=str(item.get("title") or "").strip(),
                url=url.strip(),
                snippet=" ".join(snippet.split()),
                published=published_day(item.get("publishedDate")),
            )
        except ValueError:
            continue

        seen.add(url)
        results.append(result)

        if len(results) >= limit:
            break

    return tuple(results)


def _cost_microdollars(payload: Any, estimate: float) -> int:
    cost = payload.get("costDollars") if isinstance(payload, dict) else None
    total = cost.get("total") if isinstance(cost, dict) else None

    if isinstance(total, (int, float)) and not isinstance(total, bool) and total >= 0:
        return round(total * MICRODOLLARS)

    return round(estimate * MICRODOLLARS)


class ExaProvider:
    """General-web search through Exa, within a local dollar budget."""

    name = EXA_PROVIDER_NAME
    requires_network = True
    coverage = "general"
    paid = True

    def __init__(
        self,
        *,
        settings: ExaSettings,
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
        return f"ExaProvider(search_type={self.settings.search_type!r})"

    def spent_dollars(self) -> float:
        return self.ledger.used(self.name, self.clock()) / MICRODOLLARS

    def budget_used(self) -> float:
        """Share of this month's budget spent, 0 to 1 (see paid_order)."""
        budget = self.settings.monthly_budget_dollars
        return self.spent_dollars() / budget if budget > 0 else 1.0

    def searches_left(self) -> int:
        """Searches left this month to Exa's own limit (see search_budget).

        Counted at the price per search alone: every search so far was
        billed without the highlights (44 at $0.007, December 2026).
        """
        if not self.settings.enabled or not self._api_key:
            return 0

        price = round(SEARCH_TYPE_DOLLARS[self.settings.search_type] * MICRODOLLARS)
        left = round(self.settings.plan_dollars * MICRODOLLARS) - self.ledger.used(
            self.name, self.clock()
        )
        return max(left, 0) // price

    def skip_reason(self, *, freshness_critical: bool) -> str | None:
        del freshness_critical

        if not self.settings.enabled:
            return "disabled"

        if not self._api_key:
            return f"no API key: set {EXA_API_KEY_ENV} or create {self.settings.key_file}"

        spent = self.spent_dollars()
        estimate = self.settings.search_cost_estimate(self.settings.max_results)

        if spent + estimate > self.settings.monthly_budget_dollars:
            return (
                f"monthly budget spent (${spent:.2f}/"
                f"${self.settings.monthly_budget_dollars:.2f})"
            )

        return None

    def _response(self, query: str, outcome: str, **fields: Any) -> SearchProviderResponse:
        return SearchProviderResponse(provider=self.name, query=query, outcome=outcome, **fields)

    def search(self, query: str, *, limit: int) -> SearchProviderResponse:
        if not self._api_key:
            return self._response(
                query,
                "unavailable",
                error_code="not_configured",
                message=f"{EXA_API_KEY_ENV} is not set",
            )

        wanted = max(1, min(max(limit, self.settings.max_results), EXA_MAX_RESULTS))
        body = json.dumps(
            {
                "query": query,
                "type": self.settings.search_type,
                "numResults": wanted,
                "contents": {
                    # Passages that match the question, not the page's start
                    # (often navigation).
                    "highlights": {"maxCharacters": self.settings.highlight_chars},
                },
                **(
                    {"excludeDomains": list(self.settings.exclude_domains[:EXA_MAX_EXCLUDE_DOMAINS])}
                    if self.settings.exclude_domains
                    else {}
                ),
            }
        ).encode("utf-8")
        headers = {
            "x-api-key": self._api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "local_search/0.1",
        }

        try:
            http = self.transport(EXA_SEARCH_URL, body, headers, self.settings.timeout_seconds)
        except (URLError, socket.timeout, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            return self._response(
                query, "unavailable", error_code="network_error", message=f"cannot reach Exa: {reason}"
            )

        now = self.clock()
        message = _error_message_get(http.body)

        if http.status == 200:
            payload: Any = None

            try:
                payload = json.loads(http.body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass

            # Charged for any successful request, so recorded before parsing.
            self.ledger.record(
                self.name,
                _cost_microdollars(payload, self.settings.search_cost_estimate(wanted)),
                now,
            )

            if len(http.body) > MAX_RESPONSE_BYTES:
                return self._response(
                    query,
                    "provider_failure",
                    error_code="response_too_large",
                    message="Exa response exceeded the size limit",
                )

            try:
                results = exa_results_normalize(payload, limit=wanted)
            except ValueError as exc:
                return self._response(
                    query,
                    "provider_failure",
                    error_code="invalid_response",
                    message=f"cannot read Exa response: {exc}",
                )

            if not results:
                return self._response(query, "zero_results")

            return self._response(query, "results", results=results)

        if http.status == 429:
            return self._response(
                query,
                "rate_limited",
                error_code="http_429",
                message=message or "Exa rate limit reached",
                retry_after_seconds=_retry_after_get(http.headers),
            )

        if http.status == 402:
            return self._response(
                query,
                "quota_exhausted",
                error_code="http_402",
                message=message or "Exa credits are spent",
                quota_remaining=0,
                quota_reset_at=next_period_start(now),
            )

        if http.status in {401, 403}:
            return self._response(
                query,
                "unavailable",
                error_code=f"http_{http.status}",
                message=message or "Exa rejected the API key",
            )

        return self._response(
            query,
            "provider_failure",
            error_code=f"http_{http.status}",
            message=message or f"Exa returned HTTP {http.status}",
        )
