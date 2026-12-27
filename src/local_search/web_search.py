"""Run configured web retrieval for one query."""

from __future__ import annotations

from pathlib import Path

from local_search.provider_config import (
    default_providers_build,
    result_filter_build,
    retrieval_settings_load,
    wiki_rules_build,
)
from local_search.retrieval_chain import RetrievalResult, retrieve
from local_search.provider_contract import PAID_PROVIDER_NAMES


def web_search_run(
    query: str,
    *,
    limit: int = 5,
    freshness_critical: bool | None = None,
    config_path: Path | None = None,
    paid: bool = True,
) -> RetrievalResult:
    """Retrieve web results with the providers configured in config.ini.

    With ``paid`` False, paid providers make no new searches; their cached
    results are still used. Evaluation runs use this to stay within a
    credit cap.
    """
    settings = retrieval_settings_load(config_path)
    providers = default_providers_build(config_path)

    if not paid:
        from local_search.retrieval_evaluation import CreditCappedProvider

        providers = [
            CreditCappedProvider(provider, lambda: False)
            if provider.name in PAID_PROVIDER_NAMES
            else provider
            for provider in providers
        ]

    return retrieve(
        query,
        providers,
        limit=limit,
        min_results=settings.min_results,
        max_per_site=settings.max_results_per_site,
        demoted_domains=settings.demoted_domains,
        freshness_critical=freshness_critical,
        result_filter=result_filter_build(config_path),
        balance_paid=settings.balance_paid,
        wiki_rules=wiki_rules_build(config_path),
    )
