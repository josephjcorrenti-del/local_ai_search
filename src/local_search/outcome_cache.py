"""Time-bounded cache of provider outcomes per query."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
import re
from typing import Any

from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
    published_day,
)
from local_search.provider_state import json_file_read, json_file_write


@dataclass(frozen=True)
class OutcomeCachePolicy:
    """How long each kind of outcome is reused before asking again."""

    results_seconds: int = 86_400
    zero_results_seconds: int = 3_600
    failure_seconds: int = 300
    max_entries: int = 1_000


@dataclass(frozen=True)
class CachedOutcome:
    """A cached provider response and the artifact saved for it, if any."""

    response: SearchProviderResponse
    cached_at: datetime
    expires_at: datetime
    artifact_path: Path | None = None


def query_normalize(query: str) -> str:
    """Return the cache form of a query: lowercase, single-spaced."""
    return re.sub(r"\s+", " ", query.strip().lower())


def _cache_key(provider: str, query: str) -> str:
    return f"{provider}\n{query_normalize(query)}"


def _ttl_seconds(outcome: str, policy: OutcomeCachePolicy) -> int:
    if outcome == "results":
        return policy.results_seconds

    if outcome == "zero_results":
        return policy.zero_results_seconds

    return policy.failure_seconds


def response_dump(response: SearchProviderResponse) -> dict[str, Any]:
    """Serialize a provider response to JSON-safe values."""
    return {
        "provider": response.provider,
        "query": response.query,
        "outcome": response.outcome,
        "results": [
            {
                "title": result.title,
                "url": result.url,
                "snippet": result.snippet,
                **({"published": result.published} if result.published else {}),
            }
            for result in response.results
        ],
        "error_code": response.error_code,
        "message": response.message,
        "retry_after_seconds": response.retry_after_seconds,
        "quota_remaining": response.quota_remaining,
        "quota_reset_at": (
            response.quota_reset_at.isoformat()
            if response.quota_reset_at is not None
            else None
        ),
    }


def response_load(data: dict[str, Any]) -> SearchProviderResponse:
    """Rebuild a provider response; raises ValueError when invalid."""
    quota_reset_at = data.get("quota_reset_at")

    return SearchProviderResponse(
        provider=data["provider"],
        query=data["query"],
        outcome=data["outcome"],
        results=tuple(
            SearchProviderResult(
                title=item["title"],
                url=item["url"],
                snippet=item["snippet"],
                published=published_day(item.get("published")),
            )
            for item in data.get("results", [])
        ),
        error_code=data.get("error_code"),
        message=data.get("message"),
        retry_after_seconds=data.get("retry_after_seconds"),
        quota_remaining=data.get("quota_remaining"),
        quota_reset_at=(
            datetime.fromisoformat(quota_reset_at)
            if isinstance(quota_reset_at, str)
            else None
        ),
    )


def _entry_load(data: Any) -> CachedOutcome | None:
    if not isinstance(data, dict):
        return None

    try:
        response = response_load(data["response"])
        cached_at = datetime.fromisoformat(data["cached_at"])
        expires_at = datetime.fromisoformat(data["expires_at"])
    except (KeyError, TypeError, ValueError):
        return None

    if expires_at.tzinfo is None or cached_at.tzinfo is None:
        return None

    artifact_path = data.get("artifact_path")

    return CachedOutcome(
        response=response,
        cached_at=cached_at,
        expires_at=expires_at,
        artifact_path=(
            Path(artifact_path) if isinstance(artifact_path, str) else None
        ),
    )


class OutcomeCache:
    """JSON file of recent provider outcomes keyed by provider and query."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def get(
        self,
        provider: str,
        query: str,
        now: datetime,
    ) -> CachedOutcome | None:
        data = json_file_read(self.path)
        entry = _entry_load(data.get(_cache_key(provider, query)))

        if entry is None or now >= entry.expires_at:
            return None

        return entry

    def put(
        self,
        response: SearchProviderResponse,
        now: datetime,
        policy: OutcomeCachePolicy,
        *,
        artifact_path: Path | None = None,
    ) -> None:
        ttl = _ttl_seconds(response.outcome, policy)

        if ttl <= 0:
            return

        data = json_file_read(self.path)

        live_entries = {
            key: value
            for key, value in data.items()
            if (entry := _entry_load(value)) is not None
            and now < entry.expires_at
        }

        live_entries[_cache_key(response.provider, response.query)] = {
            "response": response_dump(response),
            "cached_at": now.isoformat(),
            "expires_at": (now + timedelta(seconds=ttl)).isoformat(),
            "artifact_path": (
                str(artifact_path) if artifact_path is not None else None
            ),
        }

        if len(live_entries) > policy.max_entries:
            newest = sorted(
                live_entries.items(),
                key=lambda item: item[1]["cached_at"],
                reverse=True,
            )[: policy.max_entries]
            live_entries = dict(newest)

        json_file_write(self.path, live_entries)
