"""Resilient external retrieval across an ordered list of providers.

The chain never asks the user what to do and never raises for provider
conditions. For each provider, in order, it:

1. skips the provider when the network is disabled or the provider is
   suspended (cooldown, backoff, open circuit, or exhausted quota)
2. reuses a cached outcome for the same query when one is still valid
3. otherwise calls the provider and records the outcome in provider
   health state and the outcome cache

The first provider that returns results wins. Its results are saved as a
web search artifact and then indexed; an indexing failure keeps the
artifact. When no provider succeeds, the newest older artifact for the
query is returned with a freshness warning. When nothing at all is
available, an ``unavailable`` result explains why.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import unquote, urlsplit
from typing import Any, Literal

from local_search.log import log_event
from local_search.outcome_cache import (
    CachedOutcome,
    OutcomeCache,
    OutcomeCachePolicy,
)
from local_search.paths import DATA_ROOT, WEB_ARTIFACTS_DIR
from local_search.query_relevance import query_chunks, result_rank_key
from local_search.provider_contract import (
    PAID_PROVIDER_NAMES,
    SearchProviderResponse,
    SearchProviderResult,
)
from local_search.result_filter import (
    DEFAULT_MAX_PER_SITE,
    FilterOutcome,
    domain_demoted,
    dropped_text,
    site_key,
)
from local_search.provider_state import (
    ProviderHealthPolicy,
    ProviderStateStore,
    provider_state_update,
    provider_suspension_get,
)
from local_search.search_budget import DISCOVERY, SearchBudget, discovery_last
from local_search.search_artifacts import (
    StoredSearchArtifact,
    latest_search_artifact_get,
    search_artifact_save,
)
from local_search.search_provider import SearchProvider
from local_search.title_spelling import query_corrected
from local_search.wikis import WikiRules


RETRIEVAL_STATE_DIR = DATA_ROOT / "retrieval"
PROVIDER_STATE_PATH = RETRIEVAL_STATE_DIR / "provider_state.json"
OUTCOME_CACHE_PATH = RETRIEVAL_STATE_DIR / "outcome_cache.json"

NETWORK_DISABLED_ENV = "LOCAL_SEARCH_DISABLE_NETWORK"

RetrievalStatus = Literal[
    "fresh",
    "cached",
    "stale",
    "zero_results",
    "unavailable",
]

Indexer = Callable[[Path], dict[str, Any]]
StaleLookup = Callable[[str], StoredSearchArtifact | None]


@dataclass(frozen=True)
class ProviderAttempt:
    """What happened with one provider during one retrieval."""

    provider: str
    outcome: str
    detail: str | None = None


@dataclass(frozen=True)
class RetrievalResult:
    """Outcome of one retrieval across every configured provider."""

    query: str
    status: RetrievalStatus
    provider: str | None = None
    results: tuple[SearchProviderResult, ...] = ()
    artifact_path: Path | None = None
    fetched_at: datetime | None = None
    index_status: str | None = None
    coverage: str | None = None
    warnings: tuple[str, ...] = ()
    attempts: tuple[ProviderAttempt, ...] = ()
    # (reason, count) of the chosen provider's results removed by the
    # result filter
    dropped: tuple[tuple[str, int], ...] = ()


ResultFilter = Callable[[str, Sequence[SearchProviderResult]], FilterOutcome]


_FRESHNESS_PATTERNS = (
    r"\b(today|tonight|tomorrow|yesterday|now|right now|currently|current|"
    r"latest|newest|recent|recently|breaking|this (week|month|year)|"
    r"price|prices|cost of|stock|stocks|exchange rate|weather|forecast|"
    r"score|scores|standings|schedule|election|news|release date|"
    r"released|outage|status of)\b",
)


def query_is_freshness_critical(query: str, *, now: datetime | None = None) -> bool:
    """Return True when an answer likely depends on very recent facts.

    This is a deterministic keyword rule. Callers that know better, such
    as an intent gate, should pass ``freshness_critical`` explicitly.
    """
    text = query.lower()

    if any(re.search(pattern, text) for pattern in _FRESHNESS_PATTERNS):
        return True

    year = (now or datetime.now(timezone.utc)).year
    return str(year) in text


def network_disabled() -> bool:
    """Return True when live network providers must not be called."""
    return os.environ.get(NETWORK_DISABLED_ENV) == "1"


def _now_utc(now: datetime | None) -> datetime:
    checked_at = now or datetime.now(timezone.utc)

    if checked_at.tzinfo is None or checked_at.utcoffset() is None:
        raise ValueError("now must include timezone information")

    return checked_at.astimezone(timezone.utc)


def _provider_call(
    provider: SearchProvider,
    query: str,
    limit: int,
) -> SearchProviderResponse:
    """Call a provider, turning unexpected errors into provider_failure."""
    try:
        response = provider.search(query, limit=limit)
    except Exception as exc:  # noqa: BLE001 - provider bugs must not break retrieval
        return SearchProviderResponse(
            provider=provider.name,
            query=query,
            outcome="provider_failure",
            error_code="exception",
            message=f"{type(exc).__name__}: {exc}",
        )

    if not isinstance(response, SearchProviderResponse):
        return SearchProviderResponse(
            provider=provider.name,
            query=query,
            outcome="provider_failure",
            error_code="invalid_response",
            message="provider did not return a SearchProviderResponse",
        )

    return response


def provider_coverage_get(provider: SearchProvider) -> str:
    """Return what a provider can reach; general when it does not say."""
    coverage = getattr(provider, "coverage", "general")
    return coverage if isinstance(coverage, str) and coverage else "general"


def coverage_warnings(coverage: str) -> tuple[str, ...]:
    """Warnings that tell the user results may be incomplete."""
    if coverage == "familiar":
        return (
            "results come only from sites already known to local_search; "
            "general web search was not used",
        )

    if coverage == "historical":
        return (
            "results come from a historical web archive and may be outdated",
        )

    return ()


def _failure_detail(response: SearchProviderResponse) -> str | None:
    return response.message or response.error_code


def _age_text(seconds: float) -> str:
    if seconds < 3_600:
        return f"{max(int(seconds // 60), 1)} minutes"

    if seconds < 172_800:
        return f"{int(seconds // 3_600)} hours"

    return f"{int(seconds // 86_400)} days"


_COVERAGE_ORDER = ("general", "encyclopedia", "familiar", "historical")


def _url_key(url: str) -> str:
    split = urlsplit(url)
    return f"{(split.hostname or '').lower()}{split.path.rstrip('/')}?{split.query}"


def _page_keys(item: SearchProviderResult) -> set[str]:
    """Keys under which two results are the same page.

    The same page often has two URLs on one site (fosspost.org served one
    article at /coding/... and at /...); the same site and title count as
    one page. Wikipedia mirrors copy the article path: owiki.org's
    /wiki/Turning_point_of_the_American_Civil_War took a slot beside
    Wikipedia's (2026-12-24), so one /wiki/ path counts as one page on any
    site.
    """
    keys = {
        _url_key(item.url),
        f"{site_key(item.url)}\n{' '.join(item.title.lower().split())}",
    }
    path = unquote(urlsplit(item.url).path).rstrip("/")

    if path.startswith("/wiki/") and len(path) > len("/wiki/"):
        keys.add(f"wiki\n{path.lower()}")

    return keys


def _deduplicated(
    results: Iterable[SearchProviderResult],
) -> tuple[SearchProviderResult, ...]:
    """The results without later copies of a page (see _page_keys)."""
    seen: set[str] = set()
    kept: list[SearchProviderResult] = []

    for item in results:
        keys = _page_keys(item)

        if not keys & seen:
            seen.update(keys)
            kept.append(item)

    return tuple(kept)


def results_combine(
    parts: Sequence[RetrievalResult],
    *,
    limit: int,
    max_per_site: int = DEFAULT_MAX_PER_SITE,
    demoted_domains: Sequence[str] = (),
    wiki_rules: WikiRules | None = None,
    wikis_win_ties: bool = True,
) -> RetrievalResult:
    """Combine the results of several providers into one result.

    A page found by two providers appears once (the earlier provider's
    copy). Results are ordered by how well they match the question
    (``result_rank_key``; ties keep provider order), then cut to
    ``limit``. Before, the chain used one provider's results: two results
    from discovery were "enough" and the model answered "popular linux
    distros for gaming" from one market-share page and a mobile-distro
    release note, and when combined, discovery's weak note still ranked
    above Tavily's gaming guides. At most ``max_per_site`` results come
    from one site, across providers.

    One provider's results keep its order and are only cut (Tavily is
    asked for more results than are used); a cut result is saved anew.

    Results from ``demoted_domains`` go after others that match the
    question as well (in one provider's results, after all others), so
    they are the first cut by ``limit`` and by the evidence length.

    With ``wiki_rules``, wiki pages about the question's subject go above
    all others, also within one provider's results: the per-site cap kept
    "Pride and Prejudice and Zombies" and cut "Pride and Prejudice".
    ``wikis_win_ties`` puts any encyclopedia article above equal matches;
    retrieve() turns it off with wiki rules, since it also led "bitcoin
    price today" with "Economics of bitcoin".
    """
    def demoted(item: SearchProviderResult) -> bool:
        return domain_demoted(item.url, demoted_domains)

    # Encyclopedia articles (Wikipedia) go before other pages that match
    # as well: spam titled "Who Won World War 2" outranked Wikipedia's
    # "World War II" on title words (2026-12-25).
    encyclopedic = {
        item.url
        for part in parts
        if part.coverage == "encyclopedia"
        for item in part.results
    }

    def subject_page(item: SearchProviderResult) -> bool:
        return wiki_rules is not None and wiki_rules.subject_page(parts[0].query, item)

    if len(parts) == 1:
        part = parts[0]
        # sorted() is stable: only demoted results move.
        ordered = _deduplicated(
            sorted(part.results, key=lambda item: (not subject_page(item), demoted(item)))
        )
        results = _site_capped(ordered, max_per_site)[:limit]

        if results == part.results:
            return part

        return replace(part, results=results, artifact_path=None)

    results = list(_deduplicated(item for part in parts for item in part.results))

    chunks = query_chunks(parts[0].query)
    # sorted() is stable, so equal matches keep provider order.
    results = _site_capped(
        tuple(
            sorted(
                results,
                key=lambda item: (
                    subject_page(item),
                    _rank_with_demotion(
                        result_rank_key(chunks, item.snippet, title=item.title),
                        demoted(item),
                        encyclopedic=wikis_win_ties and item.url in encyclopedic,
                    ),
                ),
                reverse=True,
            )
        ),
        max_per_site,
    )[:limit]

    coverages = [part.coverage or "general" for part in parts]
    coverage = min(coverages, key=lambda value: (
        _COVERAGE_ORDER.index(value) if value in _COVERAGE_ORDER else len(_COVERAGE_ORDER)
    ))
    part_coverage_warnings = {
        warning for part in parts for warning in coverage_warnings(part.coverage or "general")
    }
    warnings = list(coverage_warnings(coverage))

    for part in parts:
        for warning in part.warnings:
            if warning not in part_coverage_warnings and warning not in warnings:
                warnings.append(warning)

    dropped: Counter[str] = Counter()

    for part in parts:
        dropped.update(dict(part.dropped))

    fetched = [part.fetched_at for part in parts if part.fetched_at is not None]

    return RetrievalResult(
        query=parts[0].query,
        status="fresh" if any(part.status == "fresh" for part in parts) else "cached",
        provider="+".join(dict.fromkeys(part.provider or "unknown" for part in parts)),
        results=tuple(results),
        # The oldest part, so freshness is never overstated.
        fetched_at=min(fetched) if fetched else None,
        coverage=coverage,
        warnings=tuple(warnings),
        dropped=tuple(sorted(dropped.items())),
    )


def _rank_with_demotion(
    rank: tuple[int, int, int, int],
    demoted: bool,
    *,
    encyclopedic: bool = False,
) -> tuple[int, int, int, int, int, int]:
    """Rank key with demotion and encyclopedia preference after match quality.

    Match quality (names, chunks covered) comes first: a demoted page
    that covers the question still ranks above one that misses a chunk,
    and an encyclopedia article that misses a chunk stays below one that
    covers it. Among equal matches, demoted pages go last and encyclopedia
    articles first, before title words.
    """
    keys, covered, title_matched, matched = rank
    return (keys, covered, int(not demoted), int(encyclopedic), title_matched, matched)


def _site_capped(
    results: tuple[SearchProviderResult, ...],
    max_per_site: int,
) -> tuple[SearchProviderResult, ...]:
    """The results, keeping at most ``max_per_site`` from any one site."""
    per_site: Counter[str] = Counter()
    kept: list[SearchProviderResult] = []

    for item in results:
        site = site_key(item.url)

        if per_site[site] < max_per_site:
            per_site[site] += 1
            kept.append(item)

    return tuple(kept)


def _saved_as(path: Path | None, results: Sequence[SearchProviderResult]) -> bool:
    """True when the file holds these results.

    Filtering a cached search with newer rules can keep other results than
    the file saved with the older ones. The answer was then written from the
    file: one page on "the fastest 8k ever run" instead of four (2026-12-28).
    """
    if path is None:
        return False

    try:
        saved = json.loads(path.read_text(encoding="utf-8"))["results"]
        return [item["url"] for item in saved] == [item.url for item in results]
    except (OSError, ValueError, KeyError, TypeError):
        return False


def combined_persist(
    result: RetrievalResult,
    *,
    artifact_dir: Path,
) -> RetrievalResult:
    """Save a combined result so evidence can load it.

    Each provider's own results were already saved and indexed; the
    combined artifact is not indexed again, so the index holds no copies.
    """
    if result.artifact_path is not None or not result.results:
        return result

    artifact_path, _, warnings = _results_persist(
        SearchProviderResponse(
            provider=result.provider or "combined",
            query=result.query,
            outcome="results",
            results=result.results,
        ),
        fetched_at=result.fetched_at or datetime.now(timezone.utc),
        artifact_dir=artifact_dir,
        indexer=lambda path: {"status": "not_indexed_combined"},
    )

    return replace(
        result,
        artifact_path=artifact_path,
        index_status="not_indexed_combined",
        warnings=result.warnings + tuple(warnings),
    )


def _results_persist(
    response: SearchProviderResponse,
    *,
    fetched_at: datetime,
    artifact_dir: Path,
    indexer: Indexer,
) -> tuple[Path | None, str | None, list[str]]:
    """Save then index results; keep the artifact when indexing fails."""
    warnings: list[str] = []

    try:
        artifact_path = search_artifact_save(
            response,
            directory=artifact_dir,
            fetched_at=fetched_at,
        )
    except OSError as exc:
        log_event(
            "retrieval.artifact.save_error",
            level="WARNING",
            query=response.query,
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
        )
        warnings.append(f"search results could not be saved: {exc}")
        return None, None, warnings

    try:
        index_result = indexer(artifact_path)
        index_status = str(index_result.get("status", "unknown"))
    except Exception as exc:  # noqa: BLE001 - keep the artifact on any indexing error
        log_event(
            "retrieval.artifact.index_error",
            level="WARNING",
            path=str(artifact_path),
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
        )
        warnings.append(
            "search results were saved but could not be indexed; "
            "the artifact was kept"
        )
        index_status = "failed"

    return artifact_path, index_status, warnings


def _default_indexer(path: Path) -> dict[str, Any]:
    from local_search.ingest import web_artifact_index
    from local_search.storage import schema_init

    schema_init()
    return web_artifact_index(path)


def paid_order(
    providers: Sequence[SearchProvider],
    query: str,
    *,
    cache: OutcomeCache,
    now: datetime,
) -> list[SearchProvider]:
    """The providers with the paid ones reordered to share the cost.

    A paid provider that already answered this query (cached) goes first,
    so nothing is bought twice. Then the one that has used the smaller
    share of its monthly budget, so both budgets last the month. Free
    providers keep their places; equal shares keep the given order.
    """

    def key(provider: SearchProvider) -> tuple[bool, float]:
        cached = cache.get(provider.name, query, now)
        answered = cached is not None and cached.response.outcome in ("results", "zero_results")
        budget_used = getattr(provider, "budget_used", None)
        return (not answered, budget_used() if callable(budget_used) else 0.0)

    paid = iter(sorted((p for p in providers if p.name in PAID_PROVIDER_NAMES), key=key))
    return [next(paid) if p.name in PAID_PROVIDER_NAMES else p for p in providers]


def retrieve(
    query: str,
    providers: Sequence[SearchProvider],
    *,
    limit: int = 5,
    now: datetime | None = None,
    state_store: ProviderStateStore | None = None,
    cache: OutcomeCache | None = None,
    health_policy: ProviderHealthPolicy | None = None,
    cache_policy: OutcomeCachePolicy | None = None,
    artifact_dir: Path | None = None,
    indexer: Indexer | None = None,
    stale_lookup: StaleLookup | None = None,
    min_results: int = 1,
    max_per_site: int = DEFAULT_MAX_PER_SITE,
    demoted_domains: Sequence[str] = (),
    freshness_critical: bool | None = None,
    result_filter: ResultFilter | None = None,
    balance_paid: bool = False,
    wiki_rules: WikiRules | None = None,
    budget: SearchBudget | None = None,
    enough_after_paid: int | None = None,
) -> RetrievalResult:
    """Retrieve web results for a query with automatic fallback.

    A provider that returns fewer than ``min_results`` results does not end
    the search: later providers are tried, and the partial results are used
    only when no later provider does better. ``freshness_critical`` lets
    budgeted providers spend their reserve; when None it is inferred from
    the query. ``result_filter`` removes results that may not be used as
    evidence; only kept results count toward ``min_results``, and a
    provider whose results are all removed counts as finding none. The
    cache keeps the provider's unfiltered response, so filter changes also
    apply to cached outcomes; saved artifacts hold only kept results.
    ``balance_paid`` shares paid searches between providers (paid_order).

    When every result of a provider is dropped over a misspelled name, the
    spelling in their titles is used instead (title_spelling.py): the
    result's ``query`` is then the corrected question.

    ``wiki_rules`` ends the search at a wiki page that answers the question
    by itself, whatever ``min_results`` says, and puts wiki pages about the
    question's subject above web pages. Neither applies to
    freshness-critical questions, where wikis lag behind.

    With a ``budget`` in fast mode, the paid search goes before discovery,
    and discovery is skipped once a paid search has answered and there are
    ``enough_after_paid`` results: one or two more sources are not worth its
    13 seconds.
    """
    if not query.strip():
        raise ValueError("query must be a non-empty string")

    if min_results < 1:
        raise ValueError("min_results must be at least 1")

    checked_at = _now_utc(now)
    state_store = state_store or ProviderStateStore(PROVIDER_STATE_PATH)
    cache = cache or OutcomeCache(OUTCOME_CACHE_PATH)
    health_policy = health_policy or ProviderHealthPolicy()
    cache_policy = cache_policy or OutcomeCachePolicy()
    artifact_dir = artifact_dir or WEB_ARTIFACTS_DIR
    indexer = indexer or _default_indexer

    if stale_lookup is None:
        def stale_lookup(lookup_query: str) -> StoredSearchArtifact | None:
            return latest_search_artifact_get(
                lookup_query,
                directory=artifact_dir,
            )

    if freshness_critical is None:
        freshness_critical = query_is_freshness_critical(query, now=checked_at)

    wikis_win_ties = wiki_rules is None

    if freshness_critical:
        wiki_rules = None

    started = time.perf_counter()
    log_event("retrieval.start", query=query)

    attempts: list[ProviderAttempt] = []
    saw_zero_results = False
    best_partial: RetrievalResult | None = None
    collected: list[RetrievalResult] = []

    def sufficient(candidate: RetrievalResult) -> RetrievalResult | None:
        """Return the result to use now, or hold it as a partial answer.

        Results from every provider so far are combined, so a later
        provider adds to an earlier one's partial results.
        """
        nonlocal best_partial

        collected.append(candidate)
        combined = results_combine(
            collected,
            limit=limit,
            max_per_site=max_per_site,
            demoted_domains=demoted_domains,
            wiki_rules=wiki_rules,
            wikis_win_ties=wikis_win_ties,
        )
        answer = wiki_rules.answer(query, combined.results) if wiki_rules is not None else None

        if answer is not None:
            log_event("retrieval.answered_by_wiki", query=query, url=answer.url)
            # The only source; the effect on answers is still open
            # (decisions.md, 2026-12-27).
            combined = replace(combined, results=(answer,), artifact_path=None)

        if answer is not None or len(combined.results) >= min_results:
            return combined_persist(
                replace(combined, attempts=tuple(attempts)),
                artifact_dir=artifact_dir,
            )

        best_partial = combined
        return None

    def results_filtered(
        results: tuple[SearchProviderResult, ...],
    ) -> tuple[tuple[SearchProviderResult, ...], tuple[tuple[str, int], ...]]:
        nonlocal query

        if result_filter is None:
            return results, ()

        outcome = result_filter(query, results)

        if results and not outcome.kept:
            corrected = query_corrected(query, results)
            again = result_filter(corrected, results) if corrected is not None else None

            if again is not None and again.kept:
                log_event(
                    "retrieval.spelling",
                    query=query,
                    event_outcome="corrected",
                    details={"corrected": corrected},
                )
                query, outcome = corrected, again

        if outcome.dropped_urls:
            log_event(
                "retrieval.filter",
                query=query,
                result_count=len(outcome.kept),
                details={
                    "dropped": [
                        {"url": url, "reason": reason}
                        for url, reason in outcome.dropped_urls
                    ],
                },
            )

        return outcome.kept, outcome.dropped

    def attempt_note(dropped: tuple[tuple[str, int], ...]) -> None:
        note = dropped_text(dropped)

        if note is not None:
            last = attempts[-1]
            detail = f"{last.detail}; {note}" if last.detail else note
            attempts[-1] = replace(last, detail=detail)

    # At most one paid search per retrieval: once a paid provider has
    # answered this query (new or cached), later ones are skipped. The
    # second covers the first one's outages and spent budget; it does not
    # add a second charge to every thin search.
    paid_answered: str | None = None

    if balance_paid:
        providers = paid_order(providers, query, cache=cache, now=checked_at)

    fast = budget is not None and budget.fast

    if budget is not None:
        log_event(
            "retrieval.mode",
            query=query,
            details={"mode": budget.mode, "text": budget.text()},
        )

    if fast:
        providers = discovery_last(providers)

    for provider in providers:
        handles = getattr(provider, "handles", None)

        if callable(handles) and not handles(query):
            # A topic wiki the question is not about.
            continue

        paid = provider.name in PAID_PROVIDER_NAMES

        if paid and paid_answered is not None:
            attempts.append(
                ProviderAttempt(
                    provider.name,
                    "skipped_paid_answered",
                    f"{paid_answered} already searched for this question",
                )
            )
            continue

        found = len(best_partial.results) if best_partial is not None else 0

        if (
            fast
            and provider.name == DISCOVERY
            and paid_answered is not None
            and enough_after_paid is not None
            and found >= enough_after_paid
        ):
            attempts.append(
                ProviderAttempt(
                    provider.name,
                    "skipped_enough_results",
                    f"{found} results after the paid search",
                )
            )
            continue

        if provider.requires_network and network_disabled():
            attempts.append(
                ProviderAttempt(provider.name, "skipped_network_disabled")
            )
            continue

        state = state_store.load(provider.name)
        suspension = provider_suspension_get(state, checked_at)

        if suspension is not None:
            attempts.append(
                ProviderAttempt(
                    provider.name,
                    "skipped_suspended",
                    f"{suspension} until {state.suspended_until.isoformat()}",
                )
            )
            continue

        cached: CachedOutcome | None = cache.get(
            provider.name,
            query,
            checked_at,
        )

        if cached is not None:
            outcome = cached.response.outcome
            attempts.append(
                ProviderAttempt(provider.name, f"cached_{outcome}")
            )

            if paid and outcome in ("results", "zero_results"):
                paid_answered = provider.name

            if outcome == "results":
                kept, dropped = results_filtered(cached.response.results)
                attempt_note(dropped)

                if not kept:
                    saw_zero_results = True
                    continue

                coverage = provider_coverage_get(provider)
                result = sufficient(
                    RetrievalResult(
                        query=query,
                        status="cached",
                        provider=provider.name,
                        results=kept,
                        artifact_path=(
                            cached.artifact_path
                            if _saved_as(cached.artifact_path, kept)
                            else None
                        ),
                        fetched_at=cached.cached_at,
                        coverage=coverage,
                        warnings=coverage_warnings(coverage),
                        dropped=dropped,
                    )
                )

                if result is not None:
                    _retrieval_done_log(result, started)
                    return result

            if outcome == "zero_results":
                saw_zero_results = True

            continue

        skip_reason_get = getattr(provider, "skip_reason", None)
        skip_reason = (
            skip_reason_get(freshness_critical=freshness_critical)
            if callable(skip_reason_get)
            else None
        )

        if skip_reason is not None:
            attempts.append(
                ProviderAttempt(provider.name, "skipped_by_provider", skip_reason)
            )
            continue

        response = _provider_call(provider, query, limit)
        state_store.save(
            provider_state_update(
                state,
                response,
                checked_at,
                health_policy,
            )
        )

        attempts.append(
            ProviderAttempt(
                provider.name,
                response.outcome,
                None if response.outcome == "results"
                else _failure_detail(response),
            )
        )

        if paid and response.outcome in ("results", "zero_results"):
            paid_answered = provider.name

        log_event(
            "retrieval.provider.done",
            query=query,
            event_outcome=response.outcome,
            result_count=len(response.results),
        )

        if response.outcome != "results":
            cache.put(response, checked_at, cache_policy)

            if response.outcome == "zero_results":
                saw_zero_results = True

            continue

        kept, dropped = results_filtered(response.results)
        attempt_note(dropped)

        if not kept:
            # Cache the unfiltered response so filter changes apply later,
            # but save no artifact: nothing in it may be used.
            cache.put(response, checked_at, cache_policy)
            saw_zero_results = True
            continue

        artifact_path, index_status, warnings = _results_persist(
            # Saved under the question as corrected, which it answers.
            replace(response, query=query, results=kept),
            fetched_at=checked_at,
            artifact_dir=artifact_dir,
            indexer=indexer,
        )
        cache.put(
            response,
            checked_at,
            cache_policy,
            artifact_path=artifact_path,
        )

        coverage = provider_coverage_get(provider)
        result = sufficient(
            RetrievalResult(
                query=query,
                status="fresh",
                provider=provider.name,
                results=kept,
                artifact_path=artifact_path,
                fetched_at=checked_at,
                index_status=index_status,
                coverage=coverage,
                warnings=coverage_warnings(coverage) + tuple(warnings),
                dropped=dropped,
            )
        )

        if result is not None:
            _retrieval_done_log(result, started)
            return result

    if best_partial is not None:
        count = len(best_partial.results)
        best_partial = combined_persist(best_partial, artifact_dir=artifact_dir)
        result = replace(
            best_partial,
            attempts=tuple(attempts),
            warnings=best_partial.warnings + (
                f"only {count} result{'s' if count != 1 else ''} found; "
                f"{min_results} were wanted",
            ),
        )
        _retrieval_done_log(result, started)
        return result

    if saw_zero_results:
        skipped = [
            f"{attempt.provider} was skipped"
            + (f": {attempt.detail}" if attempt.detail else "")
            for attempt in attempts
            if attempt.outcome.startswith("skipped_")
        ]
        result = RetrievalResult(
            query=query,
            status="zero_results",
            warnings=("no provider found results for this query", *skipped),
            attempts=tuple(attempts),
        )
        _retrieval_done_log(result, started)
        return result

    stale = stale_lookup(query)

    if stale is not None:
        age_seconds = (checked_at - stale.fetched_at).total_seconds()
        result = RetrievalResult(
            query=query,
            status="stale",
            artifact_path=stale.path,
            fetched_at=stale.fetched_at,
            coverage="cached",
            warnings=(
                "fresh retrieval failed; using cached results from "
                f"{_age_text(max(age_seconds, 0))} ago "
                f"({stale.fetched_at.isoformat()})",
            ),
            attempts=tuple(attempts),
        )
        _retrieval_done_log(result, started)
        return result

    if attempts:
        reasons = "; ".join(
            f"{attempt.provider}: {attempt.outcome}"
            + (f" ({attempt.detail})" if attempt.detail else "")
            for attempt in attempts
        )
        warning = f"no retrieval source is available: {reasons}"
    else:
        warning = "no retrieval source is configured"

    result = RetrievalResult(
        query=query,
        status="unavailable",
        warnings=(warning,),
        attempts=tuple(attempts),
    )
    _retrieval_done_log(result, started)
    return result


def _retrieval_done_log(result: RetrievalResult, started: float) -> None:
    log_event(
        "retrieval.done",
        query=result.query,
        event_outcome=result.status,
        result_count=len(result.results),
        elapsed_ms=int((time.perf_counter() - started) * 1000),
        details={
            "provider": result.provider,
            # Each provider tried or skipped, in order, and why.
            "attempts": [
                {
                    "provider": attempt.provider,
                    "outcome": attempt.outcome,
                    "detail": attempt.detail,
                }
                for attempt in result.attempts
            ],
            "results": [
                {"title": item.title, "url": item.url} for item in result.results
            ],
        },
    )


def paid_searches_count(result: RetrievalResult) -> int:
    """New paid (Tavily, Exa) searches this retrieval made.

    Every paid attempt that was not answered from the cache or skipped
    counts: the providers charge for any successful request, results or
    not. Evaluation caps use it; the provider name alone undercounted
    ("discovery+tavily" results and filtered-out searches counted 1 of 15).
    """
    return sum(
        1
        for attempt in result.attempts
        if attempt.provider in PAID_PROVIDER_NAMES
        and not attempt.outcome.startswith(("cached_", "skipped_"))
    )


def retrieval_result_dump(result: RetrievalResult) -> dict[str, Any]:
    """Return a JSON-safe description of a retrieval result."""
    return {
        "paid_searches": paid_searches_count(result),
        "query": result.query,
        "status": result.status,
        "provider": result.provider,
        "coverage": result.coverage,
        "fetched_at": (
            result.fetched_at.isoformat() if result.fetched_at else None
        ),
        "artifact_path": (
            str(result.artifact_path) if result.artifact_path else None
        ),
        "index_status": result.index_status,
        "warnings": list(result.warnings),
        "dropped": dict(result.dropped),
        "results": [
            {
                "title": item.title,
                "url": item.url,
                "snippet": item.snippet,
            }
            for item in result.results
        ],
        "attempts": [
            {
                "provider": attempt.provider,
                "outcome": attempt.outcome,
                "detail": attempt.detail,
            }
            for attempt in result.attempts
        ],
    }
