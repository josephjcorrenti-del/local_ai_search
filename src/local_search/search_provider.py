"""Interface implemented by every external search provider."""

from __future__ import annotations

from typing import Protocol

from local_search.provider_contract import SearchProviderResponse


class SearchProvider(Protocol):
    """One external search source used by the retrieval chain.

    Providers must return a normalized ``SearchProviderResponse`` for
    expected conditions such as rate limiting or quota exhaustion. The
    retrieval chain converts unexpected exceptions into
    ``provider_failure`` outcomes, so a provider bug cannot break retrieval.
    """

    name: str
    requires_network: bool

    # What the provider can reach: "general" for a general-web search
    # service, "familiar" when it only expands from already known sources,
    # "historical" for archived corpora. Optional; "general" when missing.
    coverage: str

    def search(
        self,
        query: str,
        *,
        limit: int,
    ) -> SearchProviderResponse: ...
