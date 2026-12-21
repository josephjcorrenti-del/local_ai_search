"""Persistent provider health: cooldown, backoff, circuit breaker, quota."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
from typing import Any

from local_search.provider_contract import SearchProviderResponse


@dataclass(frozen=True)
class ProviderHealthPolicy:
    """Deterministic rules for suspending and resuming providers."""

    failure_threshold: int = 3
    circuit_open_seconds: int = 900
    backoff_base_seconds: int = 30
    backoff_max_seconds: int = 900
    quota_cooldown_seconds: int = 86_400


@dataclass(frozen=True)
class ProviderState:
    """Health of one provider, persisted between runs."""

    provider: str
    consecutive_failures: int = 0
    suspended_until: datetime | None = None
    suspension_reason: str | None = None
    last_outcome: str | None = None
    last_checked_at: datetime | None = None


def provider_suspension_get(
    state: ProviderState,
    now: datetime,
) -> str | None:
    """Return why the provider is suspended, or None when it may be called.

    Suspensions expire on their own, so a provider is retried
    automatically once its reset or cooldown time has passed.
    """
    if state.suspended_until is None:
        return None

    if now >= state.suspended_until:
        return None

    return state.suspension_reason or "suspended"


def _backoff_seconds(
    failures: int,
    policy: ProviderHealthPolicy,
) -> int:
    exponent = max(failures - 1, 0)
    delay = policy.backoff_base_seconds * (2 ** min(exponent, 30))
    return min(delay, policy.backoff_max_seconds)


def provider_state_update(
    state: ProviderState,
    response: SearchProviderResponse,
    now: datetime,
    policy: ProviderHealthPolicy,
) -> ProviderState:
    """Return the provider state after one request outcome."""
    outcome = response.outcome
    checked = replace(state, last_outcome=outcome, last_checked_at=now)

    if outcome in {"results", "zero_results"}:
        return replace(
            checked,
            consecutive_failures=0,
            suspended_until=None,
            suspension_reason=None,
        )

    if outcome == "quota_exhausted":
        reset_at = response.quota_reset_at

        if reset_at is None or reset_at <= now:
            reset_at = now + timedelta(seconds=policy.quota_cooldown_seconds)

        return replace(
            checked,
            suspended_until=reset_at,
            suspension_reason="quota_exhausted",
        )

    failures = state.consecutive_failures + 1

    if outcome == "rate_limited":
        if response.retry_after_seconds is not None:
            delay = response.retry_after_seconds
        else:
            delay = _backoff_seconds(failures, policy)

        return replace(
            checked,
            consecutive_failures=failures,
            suspended_until=now + timedelta(seconds=delay),
            suspension_reason="rate_limited",
        )

    # provider_failure and unavailable
    if failures >= policy.failure_threshold:
        return replace(
            checked,
            consecutive_failures=failures,
            suspended_until=now + timedelta(
                seconds=policy.circuit_open_seconds
            ),
            suspension_reason="circuit_open",
        )

    return replace(
        checked,
        consecutive_failures=failures,
        suspended_until=now + timedelta(
            seconds=_backoff_seconds(failures, policy)
        ),
        suspension_reason=outcome,
    )


def _datetime_dump(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _datetime_load(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None

    return parsed


def _state_dump(state: ProviderState) -> dict[str, Any]:
    return {
        "consecutive_failures": state.consecutive_failures,
        "suspended_until": _datetime_dump(state.suspended_until),
        "suspension_reason": state.suspension_reason,
        "last_outcome": state.last_outcome,
        "last_checked_at": _datetime_dump(state.last_checked_at),
    }


def _state_load(provider: str, data: Any) -> ProviderState:
    if not isinstance(data, dict):
        return ProviderState(provider=provider)

    failures = data.get("consecutive_failures")

    if isinstance(failures, bool) or not isinstance(failures, int):
        failures = 0

    reason = data.get("suspension_reason")
    last_outcome = data.get("last_outcome")

    return ProviderState(
        provider=provider,
        consecutive_failures=max(failures, 0),
        suspended_until=_datetime_load(data.get("suspended_until")),
        suspension_reason=reason if isinstance(reason, str) else None,
        last_outcome=last_outcome if isinstance(last_outcome, str) else None,
        last_checked_at=_datetime_load(data.get("last_checked_at")),
    )


def json_file_read(path: Path) -> dict[str, Any]:
    """Read a JSON object file, treating a missing or corrupt file as empty."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    return data if isinstance(data, dict) else {}


def json_file_write(path: Path, data: dict[str, Any]) -> None:
    """Write a JSON object file atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.tmp")
    temp_path.write_text(
        json.dumps(data, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(temp_path, path)


class ProviderStateStore:
    """JSON file holding the health of every provider."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self, provider: str) -> ProviderState:
        data = json_file_read(self.path)
        return _state_load(provider, data.get(provider))

    def save(self, state: ProviderState) -> None:
        data = json_file_read(self.path)
        data[state.provider] = _state_dump(state)
        json_file_write(self.path, data)
