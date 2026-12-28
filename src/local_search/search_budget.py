"""When to spend a paid search before the slow free one.

Page discovery takes about 13 s and the paid providers about 1 s. While
more paid searches are left this month than ``[retrieval]
paid_search_reserve``, one of them runs before discovery (fast mode); after
that, discovery runs first and saves them (saving mode). Decided
2026-12-28 (decisions.md, "Search budget").
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from local_search.provider_contract import PAID_PROVIDER_NAMES
from local_search.provider_state import ProviderStateStore, provider_suspension_get
from local_search.search_provider import SearchProvider

DISCOVERY = "discovery"


@dataclass(frozen=True)
class SearchBudget:
    """Paid searches left this month, all providers together."""

    # Counted to the providers' real limits, so the reserve includes the
    # buffer below them that is never spent.
    left: int
    reserve: int

    @property
    def fast(self) -> bool:
        return self.left > self.reserve

    @property
    def mode(self) -> str:
        return "fast" if self.fast else "saving"

    def text(self) -> str:
        order = "a paid search before discovery" if self.fast else "discovery before a paid search"
        return (
            f"{self.mode}, {order} (about {self.left:,} paid searches left this month; "
            f"saving mode starts at {self.reserve:,})"
        )


def search_budget_get(
    providers: Sequence[SearchProvider],
    *,
    reserve: int,
    state_store: ProviderStateStore,
    now: datetime,
) -> SearchBudget:
    """Add up what the paid providers have left.

    A provider that reported its quota as spent has none, whatever the local
    count says. An outage does not change the count: it ends by itself.
    """
    left = 0

    for provider in providers:
        searches_left = getattr(provider, "searches_left", None)

        if provider.name not in PAID_PROVIDER_NAMES or not callable(searches_left):
            continue

        if provider_suspension_get(state_store.load(provider.name), now) != "quota_exhausted":
            left += searches_left()

    return SearchBudget(left=left, reserve=reserve)


def discovery_last(providers: Sequence[SearchProvider]) -> list[SearchProvider]:
    """The providers with discovery moved behind the paid ones."""
    return sorted(providers, key=lambda provider: provider.name == DISCOVERY)
