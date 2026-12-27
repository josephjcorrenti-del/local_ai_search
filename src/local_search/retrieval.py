"""Retrieval shaping helpers for local_search."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from local_search.config import RETRIEVAL_VERSION
from local_search.artifacts import artifact_load
from local_search.provider_contract import SearchProviderResult, published_day
from local_search.result_filter import FilterOutcome
from local_search.wikis import WikiRules

def _text_cap(text: str, max_chars: int) -> str:
    """Return text bounded to max_chars."""
    if max_chars <= 0:
        return ""

    if len(text) <= max_chars:
        return text

    if max_chars <= 3:
        return text[:max_chars]

    return text[: max_chars - 3].rstrip() + "..."


# A later result is left out rather than given a snippet shorter than this,
# which would carry no usable evidence.
MIN_SNIPPET_CHARS = 40


def _results_refiltered(
    query: str,
    results: list[Any],
    result_filter: Callable[[str, Sequence[SearchProviderResult]], FilterOutcome],
) -> list[Any]:
    """The saved results that the current filter still keeps, in order."""
    candidates: list[SearchProviderResult | None] = []

    for item in results:
        try:
            candidates.append(
                SearchProviderResult(
                    title=str(item.get("title") or ""),
                    url=str(item.get("url") or ""),
                    snippet=str(item.get("snippet") or ""),
                )
            )
        except (AttributeError, ValueError):
            # Not a valid search result (no http(s) address): the filter
            # would never have kept it.
            candidates.append(None)

    # The filter returns the results it keeps, so identity tells which.
    kept = {
        id(result)
        for result in result_filter(
            query, [result for result in candidates if result is not None]
        ).kept
    }

    return [
        item
        for item, result in zip(results, candidates)
        if result is not None and id(result) in kept
    ]


def artifact_evidence_get(
    artifact_path: Path,
    *,
    limit: int = 5,
    max_chars: int = 4000,
    result_filter: Callable[[str, Sequence[SearchProviderResult]], FilterOutcome]
    | None = None,
    wiki_rules: WikiRules | None = None,
) -> dict[str, Any]:
    """Return an AI-ready evidence package from a saved web search artifact.

    With ``result_filter``, the saved results pass the current filter again
    (against the artifact's own query), so a site excluded or capped after
    the search was saved is not used: answers within the 24-hour cache
    still got four cgaa.org pages after cgaa.org was excluded.

    With ``wiki_rules``, ``answered_by_wiki`` says that one of the pages
    answers the question by itself, so a consumer need not look for more
    sources when there are few.
    """
    artifact = artifact_load(artifact_path)

    results = artifact.get("results")
    if not isinstance(results, list):
        results = []

    query = str(artifact.get("query") or "")

    dropped_by_filter = 0

    if result_filter is not None and query.strip() and results:
        saved_count = len(results)
        results = _results_refiltered(query, results, result_filter)
        dropped_by_filter = saved_count - len(results)

    evidence_results: list[dict[str, Any]] = []
    remaining_chars = max_chars

    for rank, result in enumerate(results[:limit], start=1):
        title = str(result.get("title") or "").strip()
        url = str(result.get("url") or "").strip()
        snippet = str(result.get("snippet") or "").strip()

        if not title and not url and not snippet:
            continue

        published = published_day(result.get("published"))

        # Title and URL are counted first, so the package never exceeds
        # max_chars: the consumer rejects an oversized package outright.
        snippet_budget = remaining_chars - len(title) - len(url)

        if snippet_budget < 0 or (
            evidence_results and snippet_budget < MIN_SNIPPET_CHARS
        ):
            break

        snippet = _text_cap(snippet, snippet_budget)

        evidence_results.append(
            {
                "rank": rank,
                "title": title,
                "url": url,
                "snippet": snippet,
                **({"published": published} if published else {}),
            }
        )

        remaining_chars -= len(title) + len(url) + len(snippet)

        if remaining_chars <= 0:
            break

    answered = wiki_rules is not None and wiki_rules.answer(
        query,
        [
            SearchProviderResult(title=item["title"], url=item["url"], snippet=item["snippet"])
            for item in evidence_results
            if item["url"].startswith(("http://", "https://"))
        ],
    ) is not None

    return {
        "retrieval_version": RETRIEVAL_VERSION,
        "artifact_type": artifact.get("artifact_type"),
        "query": artifact.get("query"),
        "provider": artifact.get("provider"),
        "fetched_at": artifact.get("fetched_at"),
        "results": evidence_results,
        # Saved results the current filter removed (see result_filter).
        "dropped_by_filter": dropped_by_filter,
        **({"answered_by_wiki": True} if answered else {}),
    }
