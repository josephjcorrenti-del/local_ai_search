"""Local ledger of paid-provider usage per calendar month (UTC)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from local_search.provider_state import json_file_read, json_file_write


def usage_period(now: datetime) -> str:
    """Return the UTC billing month for a time, such as 2026-12."""
    return now.astimezone(timezone.utc).strftime("%Y-%m")


def next_period_start(now: datetime) -> datetime:
    """Return midnight UTC on the first day of the next month."""
    current = now.astimezone(timezone.utc)

    if current.month == 12:
        return datetime(current.year + 1, 1, 1, tzinfo=timezone.utc)

    return datetime(current.year, current.month + 1, 1, tzinfo=timezone.utc)


class ProviderUsageLedger:
    """JSON file of credits used per provider per month.

    Tavily's usage endpoint reports totals but no reset date, so the budget
    is enforced locally by calendar month.
    """

    def __init__(self, path: Path) -> None:
        self.path = path

    def used(self, provider: str, now: datetime) -> int:
        data = json_file_read(self.path)
        provider_usage = data.get(provider)

        if not isinstance(provider_usage, dict):
            return 0

        value = provider_usage.get(usage_period(now), 0)

        if isinstance(value, bool) or not isinstance(value, int):
            return 0

        return max(value, 0)

    def record(self, provider: str, credits: int, now: datetime) -> int:
        """Add credits for this month and return the new monthly total."""
        if credits <= 0:
            return self.used(provider, now)

        data = json_file_read(self.path)
        provider_usage = data.get(provider)

        if not isinstance(provider_usage, dict):
            provider_usage = {}

        period = usage_period(now)
        total = self.used(provider, now) + credits
        provider_usage[period] = total

        # Keep the last 12 months for inspection.
        for old_period in sorted(provider_usage)[:-12]:
            del provider_usage[old_period]

        data[provider] = provider_usage
        json_file_write(self.path, data)
        return total
