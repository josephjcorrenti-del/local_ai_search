"""Explain the last web search for a question, from run.log.

`local-search trace "<question>"` finds the most recent retrieval for the
question and prints what happened in plain text: the words looked up in the
local index, the seed sites discovery started from, every page it fetched
and why each was kept or rejected, results the filter removed, and which
providers ran and why the search stopped.

It only reads the log, so it costs no requests and changes nothing.
Searches made before these details were logged show only what was logged
then.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
import json
from pathlib import Path
from typing import Any

from local_search import log as run_log


def _events_read(path: Path) -> Iterator[dict[str, Any]]:
    try:
        handle = path.open(encoding="utf-8")
    except FileNotFoundError:
        return

    with handle:
        for line in handle:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            if isinstance(event, dict):
                yield event


def _query_key(query: str) -> str:
    return " ".join(query.lower().split())


def _event_query(event: dict[str, Any]) -> str | None:
    params = event.get("params")
    return params.get("query") if isinstance(params, dict) else None


def search_events(query: str, path: Path | None = None) -> list[dict[str, Any]]:
    """Return the events of the latest retrieval for the query, in order.

    A retrieval runs in one process, so its events share a run_id; they run
    from ``retrieval.start`` to ``retrieval.done``.
    """
    path = path or run_log.RUN_LOG
    key = _query_key(query)
    latest: list[dict[str, Any]] = []
    current: list[dict[str, Any]] | None = None
    run_id = None

    for event in _events_read(path):
        name = event.get("event")

        if name == "retrieval.start":
            event_query = _event_query(event)

            if event_query is not None and _query_key(event_query) == key:
                current = [event]
                run_id = event.get("run_id")
            else:
                current = None

            continue

        if current is None or event.get("run_id") != run_id:
            continue

        current.append(event)

        if name == "retrieval.done":
            latest = current
            current = None

    return latest


def _short(url: str, width: int = 90) -> str:
    url = url.removeprefix("https://").removeprefix("http://")
    return url if len(url) <= width else url[: width - 1] + "…"


def _chunks_text(chunks: Iterable[Iterable[str]]) -> str:
    return " ".join(f"[{' '.join(chunk)}]" for chunk in chunks)


def _seconds(event: dict[str, Any]) -> str:
    elapsed = event.get("elapsed_ms")
    return f", {elapsed / 1000:.1f} s" if isinstance(elapsed, int) else ""


def trace_lines(query: str, events: list[dict[str, Any]]) -> list[str]:
    """Render a retrieval's events as plain text lines."""
    if not events:
        return [f'No web search for "{query}" was found in {run_log.RUN_LOG}.']

    start = events[0]
    done = events[-1]
    lines = [f'Web search: "{_event_query(start) or query}"']
    lines.append(f"  when: {start.get('ts')}{_seconds(done)}")


    for event in events:
        if event.get("event") == "retrieval.mode":
            lines.append(f"  mode: {(event.get('details') or {}).get('text')}")

    seeds = [event for event in events if event.get("event") == "discovery.seeds"]
    pages = [event for event in events if event.get("event") == "discovery.page"]
    fetch_errors = [
        event for event in events if event.get("event") == "discovery.fetch.error"
    ]
    filters = [event for event in events if event.get("event") == "retrieval.filter"]

    if seeds:
        details = seeds[-1].get("details") or {}
        lines.append("")
        lines.append("Discovery: looked up in the local index (pages from earlier searches)")
        lines.append(f"  words: {', '.join(details.get('words_looked_up') or [])}")
        lines.append(
            f"  topic groups: {_chunks_text(details.get('chunks') or [])}"
            f" (a seed must cover {details.get('chunks_needed')})"
        )
        group_count = len(details.get("chunks") or [])
        candidates = details.get("candidates") or []

        if not candidates:
            lines.append("  no indexed page matched: discovery had nowhere to start")

        for candidate in candidates:
            mark = "seed " if candidate.get("seed") else "skip "
            lines.append(
                f"  {mark} {_short(str(candidate.get('url')))}"
                f" (covers {candidate.get('chunks_covered')} of {group_count})"
            )
    elif pages or fetch_errors:
        lines.append("")
        lines.append("Discovery: seed sites were not logged for this search")

    if pages or fetch_errors:
        lines.append("")
        lines.append("Pages fetched:")

        for event in events:
            name = event.get("event")

            if name == "discovery.fetch.error":
                params = event.get("params") or {}
                url = str(params.get("url"))
                # The message ends with the URL, which is already shown.
                message = str(event.get("error_message")).removesuffix(f": {url}")
                lines.append(f"  failed   {_short(url)} ({message})")
            elif name == "discovery.page":
                params = event.get("params") or {}
                details = event.get("details") or {}
                outcome = str(event.get("event_outcome"))
                label = {"kept": "kept", "not_relevant": "rejected"}.get(
                    outcome, outcome
                )
                lines.append(f"  {label:<8} {_short(str(params.get('url')))}")
                lines.append(
                    f"           found: {', '.join(details.get('words_found') or []) or '-'}"
                    f"; missing: {', '.join(details.get('words_missing') or []) or '-'}"
                    f"; groups {details.get('chunks_covered')}/{details.get('chunks_needed')}"
                )

    for event in filters:
        dropped = (event.get("details") or {}).get("dropped") or []
        lines.append("")
        lines.append("Removed by the result filter:")

        for item in dropped:
            lines.append(f"  {item.get('reason')}: {_short(str(item.get('url')))}")

    done_details = done.get("details") if done.get("event") == "retrieval.done" else None

    if done_details:
        attempts = done_details.get("attempts") or []
        lines.append("")
        lines.append("Providers, in order:")

        for attempt in attempts:
            detail = f" ({attempt['detail']})" if attempt.get("detail") else ""
            lines.append(f"  {attempt.get('provider')}: {attempt.get('outcome')}{detail}")

        provider = done_details.get("provider")

        if provider and attempts and attempts[-1].get("provider") == provider:
            lines.append(
                f"  later providers were not tried: {provider} returned enough results"
            )

        results = done_details.get("results") or []
        lines.append("")
        lines.append(f"Results ({done.get('event_outcome')}, {len(results)}):")

        for index, result in enumerate(results, start=1):
            lines.append(f"  [{index}] {result.get('title')}")
            lines.append(f"      {_short(str(result.get('url')))}")
    else:
        lines.append("")
        lines.append(
            f"Result: {done.get('event_outcome')}, {done.get('result_count')} results"
            " (providers and results were not logged for this search)"
        )

    return lines


def trace_command(query: str) -> int:
    for line in trace_lines(query, search_events(query)):
        print(line)

    return 0
