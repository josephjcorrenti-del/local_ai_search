from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from local_ai_search.adapters.local_search import (
    LocalSearchAdapterError,
    get_evidence,
)
from local_ai_search.adapters import local_search
from local_ai_search.artifacts import (
    first_fresh_related_web_artifact,
    latest_fresh_web_artifact_for_query,
)
from local_ai_search.config import (
    EVIDENCE_CACHE_MAX_AGE_SECONDS,
    EVIDENCE_LIMIT,
    EVIDENCE_MAX_CHARS,
    SPELLING_FIX,
    SUB_QUESTION_MAX_SOURCES,
    SUB_QUESTION_MIN_SOURCES,
    SUB_QUESTIONS,
)
from local_ai_search.intent_gate import IntentDecision
from local_ai_search.last_sources import last_answer_evidence
from local_ai_search.logging import log_event
from local_ai_search.remarks import last_sources_get
from local_ai_search.session_evidence import build_session_evidence
from local_ai_search.source_dates import outdated_dropped
from local_ai_search.spelling import spelling_correct
from local_ai_search.sub_questions import sub_question_evidence
from local_ai_search.workspace_evidence import build_workspace_evidence
from local_ai_search.filesystem_evidence import build_filesystem_evidence

SUPPORTED_RETRIEVAL_VERSION = 1


class EvidenceError(Exception):
    pass


def evidence_char_count(evidence: dict[str, Any]) -> int:
    total = 0
    for result in evidence.get("results", []):
        total += len(str(result.get("title") or ""))
        total += len(str(result.get("url") or ""))
        total += len(str(result.get("snippet") or ""))
    return total


def load_evidence_from_local_search(
    path: Path,
    *,
    limit: int = EVIDENCE_LIMIT,
    max_chars: int = EVIDENCE_MAX_CHARS,
) -> dict[str, Any]:
    try:
        evidence = get_evidence(str(path), limit=limit, max_chars=max_chars)
    except LocalSearchAdapterError as exc:
        raise EvidenceError(str(exc)) from exc

    validate_evidence(evidence, max_chars=max_chars)
    # Where the evidence came from, so `trace` can find the search that
    # saved it.
    evidence.setdefault("artifact_path", str(path))
    return evidence


MIN_SAVED_RESULTS = 3


def _cached_evidence_load(
    path: Path,
    *,
    limit: int,
    max_chars: int,
) -> dict[str, Any]:
    """Load saved evidence, treating an empty or filter-thinned package as a miss.

    A related artifact can be a single fetched page whose package has no
    results. Using it answered "Linux Mint" and "ollama vs llama.cpp" with
    no evidence and stopped a fresh search.
    """
    evidence = load_evidence_from_local_search(path, limit=limit, max_chars=max_chars)
    results = evidence.get("results") or []

    if not results:
        raise EvidenceError(f"saved evidence has no results: {path}")

    # Saved before a filter change (a site excluded or capped): four
    # cgaa.org pages of five left one source, and "When is the longest day
    # of the year?" was answered from it. A new search (often from the
    # provider cache) does better.
    if evidence.get("dropped_by_filter") and len(results) < limit:
        raise EvidenceError(
            f"saved evidence lost {evidence['dropped_by_filter']} results to the "
            f"current filter and has {len(results)}: {path}"
        )

    # A search that found little is worth repeating: the filter may keep more
    # now. The provider cache answers it, so it rarely costs a paid search.
    # "what is the 4th dimension?" would have kept its two wrong pages for as
    # long as the file was fresh (2026-12-29).
    if len(results) < min(MIN_SAVED_RESULTS, limit):
        raise EvidenceError(f"saved evidence has only {len(results)} results: {path}")

    return evidence


def validate_evidence(evidence: dict[str, Any], *, max_chars: int = 4000) -> None:
    required = [
        "retrieval_version",
        "artifact_type",
        "query",
        "provider",
        "fetched_at",
        "results",
    ]

    for field in required:
        if field not in evidence:
            raise EvidenceError(f"missing required evidence field: {field}")

    if evidence["retrieval_version"] != SUPPORTED_RETRIEVAL_VERSION:
        raise EvidenceError(
            f"unsupported retrieval_version: {evidence['retrieval_version']}"
        )

    if not isinstance(evidence["results"], list):
        raise EvidenceError("evidence results must be a list")

    for index, result in enumerate(evidence["results"], start=1):
        if not isinstance(result, dict):
            raise EvidenceError(f"evidence result {index} must be an object")

        for field in ["rank", "title", "url", "snippet"]:
            if field not in result:
                raise EvidenceError(f"evidence result {index} missing field: {field}")

    total_chars = evidence_char_count(evidence)
    if total_chars > max_chars:
        raise EvidenceError(
            f"evidence exceeds max chars: {total_chars} > {max_chars}"
        )


def format_evidence_preview(evidence: dict[str, Any]) -> str:
    lines: list[str] = []

    lines.append(f"query: {evidence.get('query')}")
    lines.append(f"provider: {evidence.get('provider')}")
    lines.append(f"retrieval_version: {evidence.get('retrieval_version')}")
    lines.append("")

    for result in evidence.get("results", []):
        lines.append(f"[{result.get('rank')}] {result.get('title')}")
        lines.append(str(result.get("url") or ""))
        lines.append(str(result.get("snippet") or ""))
        lines.append("")

    return "\n".join(lines).rstrip()

WEB_EVIDENCE_STATUSES = frozenset({"fresh", "cached", "stale"})


def web_retrieval_info(
    status: str,
    *,
    source: str,
    provider: str | None = None,
    coverage: str | None = None,
    fetched_at: str | None = None,
    warnings: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Describe where web evidence came from and how current it is."""
    return {
        "status": status,
        "source": source,
        "provider": provider,
        "coverage": coverage,
        "fetched_at": fetched_at,
        "warnings": list(warnings),
    }


def _no_web_evidence(query: str, info: dict[str, Any]) -> dict[str, Any]:
    """An empty evidence package that still says why retrieval found nothing."""
    return {
        "retrieval_version": SUPPORTED_RETRIEVAL_VERSION,
        "artifact_type": "web_search_results",
        "query": query,
        "provider": None,
        "fetched_at": None,
        "results": [],
        "web_retrieval": info,
    }


def _web_evidence_retrieve(
    query: str,
    *,
    limit: int,
    max_chars: int,
    paid: bool = True,
) -> dict[str, Any]:
    """Run web retrieval and load its saved results as evidence."""
    try:
        payload = local_search.web_retrieve(
            query, limit=limit, **({} if paid else {"paid": False})
        )
    except LocalSearchAdapterError as exc:
        return _no_web_evidence(
            query,
            web_retrieval_info(
                "unavailable",
                source="web",
                warnings=[f"web retrieval failed: {exc}"],
            ),
        )

    warnings = [str(item) for item in payload.get("warnings") or []]
    info = web_retrieval_info(
        payload["status"],
        source="web",
        provider=payload.get("provider"),
        coverage=payload.get("coverage"),
        fetched_at=payload.get("fetched_at"),
        warnings=warnings,
    )
    # New paid (Tavily) searches local_search made for this question.
    info["paid_searches"] = int(payload.get("paid_searches") or 0)
    artifact_path = payload.get("artifact_path")
    searched = str(payload.get("query") or query)

    if searched.split() != query.split():
        # A misspelled name, corrected from the titles of the pages found.
        info["searched_for"] = searched

    if payload["status"] not in WEB_EVIDENCE_STATUSES or not artifact_path:
        return _no_web_evidence(query, info)

    try:
        evidence = load_evidence_from_local_search(
            Path(artifact_path),
            limit=limit,
            max_chars=max_chars,
        )
    except EvidenceError as exc:
        info["warnings"].append(f"saved web results could not be loaded: {exc}")
        return _no_web_evidence(query, info)

    evidence["web_retrieval"] = info
    return evidence


def resolve_evidence(
        query: str,
        *,
        decision: IntentDecision,
        session_name: str | None = None,
        workspace_name: str | None = None,
        filesystem_root: str | None = None,
        filesystem_files: list[str] | None = None,
        limit: int | None = None,
        max_chars: int | None = None,
        paid: bool = True,
        asked: str | None = None,
    ) -> dict[str, Any] | None:
    """Return evidence for a query.

    ``asked`` is what the user typed, for the log, when ``query`` was
    completed from the conversation.

    A follow-up that the last answer's sources already answer is not
    searched (last_sources.py).

    With ``paid`` False, a web search makes no new paid (Tavily) search.

    Web evidence carries a ``web_retrieval`` description. When web
    retrieval finds nothing, an evidence package with no results is
    returned so callers can still report why and answer without it.
    """
    if decision.needs_retrieval:
        if asked is not None and asked != query:
            evidence = last_answer_evidence(query, last_sources_get(session_name))

            if evidence is not None:
                evidence_log(query, decision, evidence, asked=asked)
                return evidence

        evidence = _web_evidence_resolve(
            query,
            limit=limit,
            max_chars=max_chars,
            paid=paid,
            **({"typed": asked} if asked is not None else {}),
        )

        if SUB_QUESTIONS:
            evidence = _sub_question_evidence(
                query, evidence, limit=limit, max_chars=max_chars, paid=paid
            )

        evidence = outdated_dropped(query, evidence, date.today())
        evidence_log(query, decision, evidence, asked=asked)
        return evidence

    if decision.route == "model_knowledge":
        # Answered from the model with no sources (code requests, the
        # user's own life). Session evidence would present old chat turns
        # as numbered sources.
        evidence = {"artifact_type": "model_knowledge", "results": []}
        evidence_log(query, decision, evidence, asked=asked)
        return evidence

    if decision.route == "conversation":
        evidence = {"artifact_type": "conversation", "results": []}
        evidence_log(query, decision, evidence, asked=asked)
        return evidence

    if filesystem_root and filesystem_files:
        return build_filesystem_evidence(
            filesystem_root,
            files=filesystem_files,
            max_chars_per_file=max_chars or EVIDENCE_MAX_CHARS,
        )

    if workspace_name:
        return build_workspace_evidence(workspace_name)

    return build_session_evidence(session_name)


def _sub_question_evidence(
    query: str,
    evidence: dict[str, Any],
    *,
    limit: int | None,
    max_chars: int | None,
    paid: bool,
) -> dict[str, Any]:
    """Split a question whose search found too few sources (sub_questions.py)."""
    evidence_limit = limit or EVIDENCE_LIMIT
    evidence_max_chars = max_chars or EVIDENCE_MAX_CHARS

    def fetch(search: str) -> dict[str, Any]:
        # Saved evidence first, as for any question: a repeated
        # sub-search costs nothing.
        found = _exact_cached_evidence(
            search, limit=evidence_limit, max_chars=evidence_max_chars
        )

        if found is not None:
            return found

        return _related_or_searched_evidence(
            search, limit=evidence_limit, max_chars=evidence_max_chars, paid=paid
        )

    return sub_question_evidence(
        query,
        evidence,
        fetch=fetch,
        min_sources=SUB_QUESTION_MIN_SOURCES,
        max_sources=SUB_QUESTION_MAX_SOURCES,
        max_chars=evidence_max_chars,
    )


def evidence_log(
    query: str,
    decision: IntentDecision,
    evidence: dict[str, Any],
    *,
    asked: str | None = None,
) -> None:
    """Record which evidence a question used, for `trace`."""
    info = evidence.get("web_retrieval") or {}
    results = evidence.get("results") or []

    log_event(
        "answer.evidence",
        event_outcome=info.get("status"),
        result_count=len(results),
        details={
            "query": asked or query,
            "understood_as": query if asked and asked != query else None,
            "route": decision.route,
            "reason": decision.reason,
            # local_cache, related_cache, or web
            "source": info.get("source"),
            "provider": info.get("provider"),
            "fetched_at": info.get("fetched_at"),
            # The search that first saved this evidence; for a cached
            # answer it differs from the question asked.
            "search_query": evidence.get("query"),
            # The question with spelling corrected, when it was.
            "searched_for": info.get("searched_for"),
            # Searches the model proposed when this one found too few
            # sources: search, source, status, result_count.
            "sub_searches": info.get("sub_searches") or [],
            "artifact_path": evidence.get("artifact_path"),
            "warnings": info.get("warnings") or [],
            # Sources too old for a question about now (source_dates.py).
            "outdated": evidence.get("outdated") or [],
            "results": [
                {
                    "rank": result.get("rank"),
                    "title": result.get("title"),
                    "url": result.get("url"),
                    **({"search": result["search"]} if result.get("search") else {}),
                }
                for result in results
            ],
        },
    )


def _exact_cached_evidence(
    query: str,
    *,
    limit: int,
    max_chars: int,
) -> dict[str, Any] | None:
    """Saved web evidence for exactly this query, if fresh."""
    try:
        artifact_path = latest_fresh_web_artifact_for_query(
            query,
            max_age_seconds=EVIDENCE_CACHE_MAX_AGE_SECONDS,
        )
        evidence = _cached_evidence_load(
            artifact_path,
            limit=limit,
            max_chars=max_chars,
        )
    except (LocalSearchAdapterError, EvidenceError):
        return None

    evidence["web_retrieval"] = web_retrieval_info(
        "cached",
        source="local_cache",
        provider=evidence.get("provider"),
        fetched_at=evidence.get("fetched_at"),
    )
    return evidence


def _web_evidence_resolve(
    query: str,
    *,
    limit: int | None,
    max_chars: int | None,
    paid: bool = True,
    typed: str | None = None,
) -> dict[str, Any]:
    """Return web evidence: exact cache, then related cache, then a search.

    After an exact-cache miss, misspelled words are corrected and the
    corrected question is looked up and searched; ``web_retrieval``
    then names it as ``searched_for``.
    """
    evidence_limit = limit or EVIDENCE_LIMIT
    evidence_max_chars = max_chars or EVIDENCE_MAX_CHARS

    evidence = _exact_cached_evidence(
        query, limit=evidence_limit, max_chars=evidence_max_chars
    )

    if evidence is not None:
        return evidence

    typed_only = {"typed": typed} if typed is not None else {}
    search_query = spelling_correct(query, **typed_only) if SPELLING_FIX else query

    if search_query != query:
        evidence = _exact_cached_evidence(
            search_query, limit=evidence_limit, max_chars=evidence_max_chars
        )
    else:
        evidence = None

    if evidence is None:
        evidence = _related_or_searched_evidence(
            search_query,
            limit=evidence_limit,
            max_chars=evidence_max_chars,
            paid=paid,
        )

    if search_query != query:
        evidence["web_retrieval"].setdefault("searched_for", search_query)

    return evidence


def _related_or_searched_evidence(
    query: str,
    *,
    limit: int,
    max_chars: int,
    paid: bool,
) -> dict[str, Any]:
    """Evidence saved for the same question in other words, else a new search."""
    try:
        related_results = local_search.search_results(
            query,
            limit=max(limit, 10),
        )
        artifact_path = first_fresh_related_web_artifact(
            related_results,
            query=query,
            max_age_seconds=EVIDENCE_CACHE_MAX_AGE_SECONDS,
        )

        evidence = _cached_evidence_load(
            artifact_path,
            limit=limit,
            max_chars=max_chars,
        )
        evidence["web_retrieval"] = web_retrieval_info(
            "cached",
            source="related_cache",
            provider=evidence.get("provider"),
            fetched_at=evidence.get("fetched_at"),
        )
        return evidence
    except (LocalSearchAdapterError, EvidenceError):
        pass

    return _web_evidence_retrieve(
        query,
        limit=limit,
        max_chars=max_chars,
        paid=paid,
    )
