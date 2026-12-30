"""Run configured web retrieval for one query."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from local_search.provider_config import (
    default_providers_build,
    result_filter_build,
    retrieval_settings_load,
    search_budget_load,
    wiki_rules_build,
)
from local_search.paths import WEB_ARTIFACTS_DIR
from local_search.ranked_lists import ranked_lists_add
from local_search.recipes import recipe_add
from local_search.retrieval_chain import (
    RetrievalResult,
    combined_persist,
    network_disabled,
    retrieve,
)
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
    budget = search_budget_load(providers, config_path)

    if not paid:
        from local_search.retrieval_evaluation import CreditCappedProvider

        providers = [
            CreditCappedProvider(provider, lambda: False)
            if provider.name in PAID_PROVIDER_NAMES
            else provider
            for provider in providers
        ]

    def search(words: str) -> RetrievalResult:
        return retrieve(
            words,
            providers,
            limit=limit,
            min_results=settings.min_results,
            max_per_site=settings.max_results_per_site,
            demoted_domains=settings.demoted_domains,
            freshness_critical=freshness_critical,
            result_filter=result_filter_build(config_path),
            balance_paid=settings.balance_paid,
            wiki_rules=wiki_rules_build(config_path),
            budget=budget,
            enough_after_paid=settings.enough_after_paid,
        )

    result = search(query)

    if network_disabled():
        return result

    results = recipe_add(
        query, ranked_lists_add(query, result.results), search=lambda words: search(words).results
    )

    if results == result.results:
        return result

    # Saved anew, so the evidence and its 24-hour cache have the lists
    # and the recipe.
    return combined_persist(
        replace(result, results=results, artifact_path=None), artifact_dir=WEB_ARTIFACTS_DIR
    )
