"""Save a shown answer in its session, with the sources it was shown with.

The chat model's words are saved by local_ai as it answers. What the reader
saw can differ (answer_tidy.py), and its [2] means nothing without the
sources, so both are added to the session afterwards.
"""

from __future__ import annotations

from typing import Any

from local_ai.memory import session_answer_update, session_display_append
from local_ai_search import question_run
from local_ai_search.logging import log_event

# Enough to recognize a source; whole excerpts would be 8000 characters an answer.
EXCERPT_CHARS = 600
_SOURCE_FIELDS = ("rank", "title", "url", "published", "source_type", "path")
_RETRIEVAL_FIELDS = ("status", "fetched_at", "searched_for", "warnings")


def answer_details(evidence: dict[str, Any] | None, *, route: str | None = None) -> dict[str, Any]:
    """The sources and how they were found, as saved with an answer."""
    evidence = evidence or {}
    sources = []

    for result in evidence.get("results") or []:
        source = {key: result[key] for key in _SOURCE_FIELDS if result.get(key) is not None}
        text = str(result.get("snippet") or "")
        source["snippet"] = text if len(text) <= EXCERPT_CHARS else text[:EXCERPT_CHARS].rstrip() + " ..."
        sources.append(source)

    web = evidence.get("web_retrieval")
    details: dict[str, Any] = {"sources": sources}

    if isinstance(web, dict):
        details["web"] = {key: web[key] for key in _RETRIEVAL_FIELDS if web.get(key)}

    if evidence.get("pictures"):
        details["pictures"] = evidence["pictures"]

    if evidence.get("understood_as"):
        details["understood_as"] = evidence["understood_as"]

    if route or evidence.get("route"):
        details["route"] = route or evidence["route"]

    return details


def _saved(save, session_name: str | None) -> None:
    """Saving is an extra: the answer is shown even when it fails."""
    try:
        save()
    except (OSError, RuntimeError, ValueError) as exc:
        log_event(
            "answer.record.error",
            level="ERROR",
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            details={"session": session_name},
        )


def answer_record(
    session_name: str | None,
    *,
    written: str,
    answer: str,
    evidence: dict[str, Any] | None,
) -> None:
    """Save the corrected answer over the one the model wrote."""
    _saved(
        lambda: session_answer_update(
            session_name, written=written, answer=answer, details=answer_details(evidence)
        ),
        session_name,
    )


def fixed_answer_record(
    session_name: str | None,
    query: str,
    answer: str,
    *,
    evidence: dict[str, Any] | None = None,
    route: str | None = None,
) -> None:
    """Save a reply that the app gave itself; the model does not see it later."""
    question_run.check()
    _saved(
        lambda: session_display_append(
            query, answer, session_name, details=answer_details(evidence, route=route)
        ),
        session_name,
    )
