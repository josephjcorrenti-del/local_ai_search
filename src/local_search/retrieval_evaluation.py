"""Retrieval-only evaluation over the fixed question set (Phase 2.3.2).

Runs each question in ``evaluation/questions.json`` through the configured
web retrieval chain and records what came back: status, provider,
coverage, warnings, how many results pass the relevance check, which
results come from good or bad example sources, and how many Tavily
credits were spent. No model is involved.

The run uses the same result filter as real searches (excluded domains,
script, relevance), so the results recorded are the ones a model would
get; what the filter removed is counted per reason in ``dropped``. Each
kept result is also scored with the chunk relevance rule on its title and
snippet, so runs made with different rules can be compared.
"""

from __future__ import annotations

import json
import re
import statistics
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from local_search.query_relevance import (
    best_passage_score,
    chunks_needed,
    query_chunks,
    score_relevant,
)
from local_search.outcome_cache import OutcomeCache
from local_search.paths import DATA_ROOT, REPO_ROOT
from local_search.provider_config import (
    PROVIDER_USAGE_PATH,
    default_providers_build,
    result_filter_build,
    retrieval_settings_load,
)
from local_search.provider_usage import ProviderUsageLedger
from local_search.retrieval_chain import RetrievalResult, retrieve
from local_search.search_provider import SearchProvider
from local_search.provider_contract import PAID_PROVIDER_NAMES
from local_search.tavily import TAVILY_PROVIDER_NAME

DEFAULT_QUESTIONS_PATH = REPO_ROOT / "evaluation" / "questions.json"
EVALUATION_DIR = DATA_ROOT / "evaluation"

# A full run of the question set needs at most one basic Tavily search per
# question, so this cap allows one complete fresh run and no more.
DEFAULT_MAX_CREDITS = 25

ProvidersBuild = Callable[..., list[SearchProvider]]
RetrieveFn = Callable[..., RetrievalResult]


@dataclass(frozen=True)
class EvaluationQuestion:
    id: str
    question: str
    categories: tuple[str, ...]
    freshness_critical: bool
    needs_web: bool
    good_sources: tuple[str, ...]
    bad_sources: tuple[str, ...]


def questions_load(path: Path = DEFAULT_QUESTIONS_PATH) -> list[EvaluationQuestion]:
    """Load the evaluation questions, or raise ValueError if malformed."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read evaluation questions {path}: {exc}") from exc

    raw_questions = data.get("questions") if isinstance(data, dict) else None

    if not isinstance(raw_questions, list):
        raise ValueError(f"{path} has no questions list")

    questions: list[EvaluationQuestion] = []

    for raw in raw_questions:
        try:
            questions.append(
                EvaluationQuestion(
                    id=str(raw["id"]),
                    question=str(raw["question"]),
                    categories=tuple(raw.get("categories", ())),
                    freshness_critical=bool(raw.get("freshness_critical", False)),
                    needs_web=bool(raw.get("needs_web", True)),
                    good_sources=tuple(raw.get("good_sources", ())),
                    bad_sources=tuple(raw.get("bad_sources", ())),
                )
            )
        except (KeyError, TypeError) as exc:
            raise ValueError(f"malformed evaluation question in {path}: {raw!r}") from exc

    return questions


def questions_select(
    questions: Sequence[EvaluationQuestion],
    only: Sequence[str] | None,
) -> list[EvaluationQuestion]:
    """Return the questions named in ``only``, in file order; all when empty."""
    if not only:
        return list(questions)

    known = {question.id for question in questions}
    unknown = [question_id for question_id in only if question_id not in known]

    if unknown:
        raise ValueError(f"unknown evaluation question id: {', '.join(unknown)}")

    wanted = set(only)
    return [question for question in questions if question.id in wanted]


def source_hints(descriptions: Sequence[str]) -> frozenset[str]:
    """Turn source examples into host hints.

    Domains written in a description ("FIFA (fifa.com)") are used as is.
    One-word names ("Instagram", "FDA") match a host label. Longer
    descriptions without a domain ("established news organizations") give
    no hint: they need a person to judge.
    """
    hints: set[str] = set()

    for description in descriptions:
        text = description.lower()
        domains = re.findall(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", text)
        hints.update(domains)
        words = description.split()

        if len(words) == 1 and not domains:
            name = re.sub(r"[^a-z0-9]", "", words[0].lower())

            if len(name) >= 3:
                hints.add(name)

    return frozenset(hints)


def host_matches(url: str, hints: frozenset[str]) -> bool:
    """Return True when the URL's host matches any source hint."""
    host = (urlsplit(url).hostname or "").lower()

    if not host:
        return False

    labels = set(re.split(r"[.-]", host))

    for hint in hints:
        if "." in hint:
            # A hint may include a path ("python.org/downloads"); the regex
            # in source_hints keeps only the domain part.
            if host == hint or host.endswith("." + hint):
                return True
        elif hint in labels:
            return True

    return False


def result_relevance(query: str, title: str, snippet: str) -> tuple[bool, int, int]:
    """Return (relevant, chunks covered, chunks needed) for one result."""
    chunks = query_chunks(query)
    score = best_passage_score(chunks, snippet, title=title)
    return (
        score_relevant(chunks, score, title=title),
        score.covered,
        chunks_needed(len(chunks)),
    )


class CreditCappedProvider:
    """Wrap a paid provider so it declines new searches past a run's cap.

    The retrieval chain checks the cache before ``skip_reason``, so cached
    outcomes from the wrapped provider are still used after the cap is
    reached; only new, paid searches are skipped.
    """

    def __init__(self, provider: SearchProvider, allowed: Callable[[], bool]) -> None:
        self._provider = provider
        self._allowed = allowed
        self.name = provider.name
        self.requires_network = getattr(provider, "requires_network", True)
        self.coverage = getattr(provider, "coverage", "general")

    def __getattr__(self, attribute: str) -> Any:
        return getattr(self._provider, attribute)

    def search(self, query: str, *, limit: int):
        return self._provider.search(query, limit=limit)

    def skip_reason(self, *, freshness_critical: bool) -> str | None:
        if not self._allowed():
            return "evaluation credit cap reached"

        inner = getattr(self._provider, "skip_reason", None)
        return inner(freshness_critical=freshness_critical) if callable(inner) else None


def _tavily_cost(providers: Sequence[SearchProvider]) -> int:
    for provider in providers:
        if provider.name == TAVILY_PROVIDER_NAME:
            return int(getattr(provider, "credits_per_search", 1))

    return 0


def question_evaluate(
    question: EvaluationQuestion,
    result: RetrievalResult,
    *,
    elapsed_ms: int,
    credits_used: int,
    tavily_allowed: bool,
) -> dict[str, Any]:
    """Describe one question's retrieval for the run record."""
    good_hints = source_hints(question.good_sources)
    bad_hints = source_hints(question.bad_sources)
    results: list[dict[str, Any]] = []

    for item in result.results:
        relevant, covered, needed = result_relevance(
            question.question, item.title, item.snippet
        )
        results.append(
            {
                "title": item.title,
                "url": item.url,
                "chunks_covered": covered,
                "chunks_needed": needed,
                "relevant": relevant,
                "good_source": host_matches(item.url, good_hints),
                "bad_source": host_matches(item.url, bad_hints),
            }
        )

    return {
        "id": question.id,
        "question": question.question,
        "categories": list(question.categories),
        "chunks": [list(chunk) for chunk in query_chunks(question.question)],
        "needs_web": question.needs_web,
        "freshness_critical": question.freshness_critical,
        "status": result.status,
        "provider": result.provider,
        "coverage": result.coverage,
        "fetched_at": result.fetched_at.isoformat() if result.fetched_at else None,
        "warnings": list(result.warnings),
        "dropped": dict(result.dropped),
        "attempts": [
            {
                "provider": attempt.provider,
                "outcome": attempt.outcome,
                "detail": attempt.detail,
            }
            for attempt in result.attempts
        ],
        "elapsed_ms": elapsed_ms,
        "credits_used": credits_used,
        "tavily_allowed": tavily_allowed,
        "result_count": len(results),
        "relevant_count": sum(1 for item in results if item["relevant"]),
        "good_source_count": sum(1 for item in results if item["good_source"]),
        "bad_source_count": sum(1 for item in results if item["bad_source"]),
        "results": results,
    }


def _error_entry(
    question: EvaluationQuestion,
    exc: Exception,
    *,
    elapsed_ms: int,
    credits_used: int,
    tavily_allowed: bool,
) -> dict[str, Any]:
    return {
        "id": question.id,
        "question": question.question,
        "categories": list(question.categories),
        "needs_web": question.needs_web,
        "freshness_critical": question.freshness_critical,
        "status": "error",
        "error": f"{type(exc).__name__}: {exc}",
        "dropped": {},
        "elapsed_ms": elapsed_ms,
        "credits_used": credits_used,
        "tavily_allowed": tavily_allowed,
        "result_count": 0,
        "relevant_count": 0,
        "good_source_count": 0,
        "bad_source_count": 0,
        "results": [],
    }


def run_summary(entries: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Totals a person can compare between runs."""
    elapsed = [entry["elapsed_ms"] for entry in entries]

    return {
        "questions": len(entries),
        "credits_used": sum(entry["credits_used"] for entry in entries),
        "statuses": dict(Counter(entry["status"] for entry in entries)),
        "providers": dict(
            Counter(entry.get("provider") or "none" for entry in entries)
        ),
        "results": sum(entry["result_count"] for entry in entries),
        "relevant_results": sum(entry["relevant_count"] for entry in entries),
        "bad_source_results": sum(entry["bad_source_count"] for entry in entries),
        "dropped_results": dict(
            sum(
                (Counter(entry.get("dropped") or {}) for entry in entries),
                Counter(),
            )
        ),
        "good_source_results": sum(entry["good_source_count"] for entry in entries),
        "needs_web_without_relevant": [
            entry["id"]
            for entry in entries
            if entry["needs_web"] and entry["relevant_count"] == 0
        ],
        "irrelevant_results_returned": [
            entry["id"]
            for entry in entries
            if entry["result_count"] > entry["relevant_count"]
        ],
        "median_elapsed_ms": int(statistics.median(elapsed)) if elapsed else 0,
    }


def retrieval_evaluation_run(
    questions: Sequence[EvaluationQuestion],
    *,
    max_credits: int = DEFAULT_MAX_CREDITS,
    use_cache: bool = True,
    limit: int = 5,
    config_path: Path | None = None,
    usage_path: Path = PROVIDER_USAGE_PATH,
    providers_build: ProvidersBuild = default_providers_build,
    retrieve_fn: RetrieveFn = retrieve,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    on_entry: Callable[[dict[str, Any]], None] | None = None,
    result_filter: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run every question through web retrieval and return the run record.

    Tavily declines new searches once another one would take the run past
    ``max_credits``; its cached results are still used. With ``use_cache``
    false, cached outcomes are ignored for this run (a throwaway cache is
    used), which can spend credits on every question.
    """
    if max_credits < 0:
        raise ValueError("max_credits cannot be negative")

    settings = retrieval_settings_load(config_path)
    result_filter = result_filter or result_filter_build(config_path)
    ledger = ProviderUsageLedger(usage_path)
    started_at = clock()
    entries: list[dict[str, Any]] = []
    spent = 0

    # Built once so discovery's per-host request spacing holds across
    # questions.
    all_providers = providers_build(config_path, usage_path=usage_path)
    cost = _tavily_cost(all_providers)
    cap_state = {"allowed": False}
    providers = [
        CreditCappedProvider(provider, lambda: cap_state["allowed"])
        if provider.name in PAID_PROVIDER_NAMES
        else provider
        for provider in all_providers
    ]

    with tempfile.TemporaryDirectory(prefix="retrieval-eval-") as temp_dir:
        cache = None if use_cache else OutcomeCache(Path(temp_dir) / "outcome_cache.json")

        for question in questions:
            tavily_allowed = cost > 0 and spent + cost <= max_credits
            cap_state["allowed"] = tavily_allowed

            before = ledger.used(TAVILY_PROVIDER_NAME, clock())
            timer = time.perf_counter()

            try:
                result = retrieve_fn(
                    question.question,
                    providers,
                    limit=limit,
                    min_results=settings.min_results,
                    max_per_site=settings.max_results_per_site,
                    demoted_domains=settings.demoted_domains,
                    freshness_critical=question.freshness_critical,
                    cache=cache,
                    result_filter=result_filter,
                )
                error: Exception | None = None
            except Exception as exc:  # one bad question must not end the run
                result = None
                error = exc

            elapsed_ms = int((time.perf_counter() - timer) * 1000)
            credits_used = max(0, ledger.used(TAVILY_PROVIDER_NAME, clock()) - before)

            if result is not None:
                # Exa is priced in dollars; each new Exa search counts as
                # one credit against the run's cap.
                credits_used += sum(
                    1
                    for attempt in result.attempts
                    if attempt.provider == "exa"
                    and not attempt.outcome.startswith(("cached_", "skipped_"))
                )
            spent += credits_used

            if result is None:
                entry = _error_entry(
                    question,
                    error,  # type: ignore[arg-type]
                    elapsed_ms=elapsed_ms,
                    credits_used=credits_used,
                    tavily_allowed=tavily_allowed,
                )
            else:
                entry = question_evaluate(
                    question,
                    result,
                    elapsed_ms=elapsed_ms,
                    credits_used=credits_used,
                    tavily_allowed=tavily_allowed,
                )

            entries.append(entry)

            if on_entry is not None:
                on_entry(entry)

    return {
        "run_type": "retrieval_evaluation",
        "started_at": started_at.isoformat(),
        "finished_at": clock().isoformat(),
        "settings": {
            "max_credits": max_credits,
            "use_cache": use_cache,
            "limit": limit,
            "min_results": settings.min_results,
        },
        "summary": run_summary(entries),
        "questions": entries,
    }


def run_record_save(record: dict[str, Any], directory: Path = EVALUATION_DIR) -> Path:
    """Write the run record as JSON and return its path."""
    directory.mkdir(parents=True, exist_ok=True)
    started = datetime.fromisoformat(record["started_at"])
    path = directory / f"retrieval_{started.strftime('%Y%m%d%H%M%S')}.json"
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path
