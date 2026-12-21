"""Run configured web retrieval for one query."""

from __future__ import annotations

from pathlib import Path

from local_search.provider_config import (
    default_providers_build,
    retrieval_settings_load,
)
from local_search.retrieval_chain import RetrievalResult, retrieve


def web_search_run(
    query: str,
    *,
    limit: int = 5,
    freshness_critical: bool | None = None,
    config_path: Path | None = None,
) -> RetrievalResult:
    """Retrieve web results with the providers configured in config.ini."""
    settings = retrieval_settings_load(config_path)

    return retrieve(
        query,
        default_providers_build(config_path),
        limit=limit,
        min_results=settings.min_results,
        freshness_critical=freshness_critical,
    )
