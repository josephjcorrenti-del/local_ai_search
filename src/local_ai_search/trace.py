"""Explain where the evidence for a question came from.

`local-ai-search trace "<question>"` reads this package's run.log for the
last answer to the question: how the intent gate routed it, whether the
evidence came from the exact cache, a related cached search, or a new web
search, and which results the model was given. It then asks local_search
to explain the search that produced that evidence. A cached answer can come
from a search for a different question; that search is the one explained.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from local_ai_search.adapters import local_search
from local_ai_search.adapters.local_search import LocalSearchAdapterError
from local_ai_search.checkpoints import checkpoint_get, checkpoint_lines
from local_ai_search import logging as run_log

_SOURCE_TEXT = {
    "local_cache": "saved evidence for this exact question (no new search)",
    "related_cache": "saved evidence from a related earlier search (no new search)",
    "web": "a new web search",
    "sub_questions": "too few sources; merged with the searches below",
    None: "none: the intent gate sent the question to the model without a search",
}


def _query_key(query: str) -> str:
    return " ".join(query.lower().split())


def answer_evidence_event(query: str, path: Path | None = None) -> dict[str, Any] | None:
    """Return the latest ``answer.evidence`` event for the question."""
    path = path or run_log.run_log_path()
    key = _query_key(query)
    latest = None

    try:
        handle = path.open(encoding="utf-8")
    except FileNotFoundError:
        return None

    with handle:
        for line in handle:
            if '"answer.evidence"' not in line:
                continue

            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            details = event.get("details") or {}

            if _query_key(str(details.get("query") or "")) == key:
                latest = event

    return latest


def evidence_lines(event: dict[str, Any]) -> list[str]:
    """Render an ``answer.evidence`` event as plain text lines."""
    details = event.get("details") or {}
    source = details.get("source")
    lines = [
        f'Question: "{details.get("query")}"',
        f"  when: {event.get('ts')}",
        f"  route: {details.get('route')} ({details.get('reason')})",
        f"  evidence: {_SOURCE_TEXT.get(source, source)}",
    ]

    if details.get("understood_as"):
        lines.append(f'  follow-up, understood as: "{details["understood_as"]}"')

    if details.get("searched_for"):
        lines.append(f'  spelling corrected, searched for: "{details["searched_for"]}"')

    sub_searches = details.get("sub_searches") or []

    if sub_searches:
        lines.append("  sub-question searches (proposed by the model):")

    for item in sub_searches:
        lines.append(
            f'    "{item.get("search")}": {item.get("result_count") or 0} sources '
            f'({_SOURCE_TEXT.get(item.get("source"), item.get("source"))})'
        )

    if source not in ("web", "sub_questions") and details.get("search_query"):
        lines.append(f'  saved by the search for: "{details.get("search_query")}"')

    if details.get("fetched_at"):
        lines.append(f"  fetched: {details.get('fetched_at')} by {details.get('provider')}")

    for warning in details.get("warnings") or []:
        lines.append(f"  warning: {warning}")

    results = details.get("results") or []
    lines.append("")
    lines.append(f"Sources given to the model ({len(results)}):")

    if not results:
        lines.append("  none: the model answered from its own knowledge")

    for result in results:
        lines.append(f"  [{result.get('rank')}] {result.get('title')}")
        lines.append(f"      {result.get('url')}")

        if result.get("search"):
            lines.append(f'      found by: "{result["search"]}"')

    return lines


def trace_text(query: str) -> str:
    """Return the full trace: evidence used, then the search that found it."""
    event = answer_evidence_event(query)
    lines: list[str] = []
    search_query = query

    if event is None:
        lines.append(
            f'No answer for "{query}" was logged with its evidence; showing the '
            "last web search for it."
        )
    else:
        lines.extend(evidence_lines(event))
        search_query = (event.get("details") or {}).get("search_query") or query
        # Not an older answer's: a stopped question has evidence but no answer.
        record = checkpoint_get(query, not_before=event.get("ts"))

        if record is not None:
            lines.extend(["", *checkpoint_lines(record)])

    lines.append("")

    try:
        lines.append(local_search.trace(search_query).rstrip())
    except LocalSearchAdapterError as exc:
        lines.append(f"The search could not be explained: {exc}")

    return "\n".join(lines)
