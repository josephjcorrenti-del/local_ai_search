"""How long each part of an answer took: logged, and reported by ``timings``."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from statistics import median
import time
from typing import Any

from local_ai_search.logging import log_event, run_log_path

PARTS = ("followup", "search", "answer")


class AnswerTiming:
    """Times the parts of one answer. No question text is logged."""

    def __init__(self) -> None:
        self.started = time.perf_counter()
        self.parts: dict[str, int] = {}

    @contextmanager
    def part(self, name: str) -> Iterator[None]:
        started = time.perf_counter()

        try:
            yield
        finally:
            self.parts[f"{name}_ms"] = int((time.perf_counter() - started) * 1000)

    def log(self, *, route: str, evidence: dict[str, Any] | None, follow_up: bool) -> None:
        evidence = evidence or {}
        log_event(
            "answer.timing",
            elapsed_ms=int((time.perf_counter() - self.started) * 1000),
            details={
                **self.parts,
                "route": route,
                "follow_up": follow_up,
                # web, local_cache, related_cache or sub_questions
                "source": (evidence.get("web_retrieval") or {}).get("source"),
            },
        )


def events_get(path: Path, name: str, since: datetime) -> list[dict[str, Any]]:
    found = []

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return found

    for line in lines:
        if f'"{name}"' not in line:
            continue

        try:
            event = json.loads(line)
            recent = datetime.fromisoformat(event["ts"].replace("Z", "+00:00")) >= since
        except (KeyError, ValueError):
            continue

        if recent and event.get("event") == name and event.get("details"):
            found.append(event)

    return found


def _row(label: str, values: list[float], unit: str = "s") -> str:
    ordered = sorted(values)
    slow = ordered[int(0.9 * (len(ordered) - 1))]
    return f"  {label:<34}{median(ordered):>7.1f} {unit:<4}{slow:>7.1f} {unit}"


def timing_lines(
    *,
    days: float = 7,
    now: datetime | None = None,
    search_log: Path | None = None,
    ai_log: Path | None = None,
) -> list[str]:
    """Median and slow (90th percentile) times from the logs."""
    if ai_log is None:
        from local_ai.paths import paths_get

        ai_log = paths_get().run_log_path

    since = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    answers = events_get(search_log or run_log_path(), "answer.timing", since)
    calls = [
        event["details"]
        for event in events_get(ai_log, "ollama.chat.ready", since)
        # Evaluation runs are seeded and do not count as use.
        if event["details"].get("task") == "answer" and not event["details"].get("seeded")
    ]
    lines = [f"Answers in the last {days:g} days: {len(answers)}{'':<14}median    slow"]

    if answers:
        lines.append(_row("whole answer", [event["elapsed_ms"] / 1000 for event in answers]))

        for part, label in zip(PARTS, ("understanding a follow-up", "finding sources", "model answer")):
            values = [
                event["details"][f"{part}_ms"] / 1000
                for event in answers
                if f"{part}_ms" in event["details"]
            ]

            if values:
                lines.append(_row(f"- {label} ({len(values)})", values))

    lines.append(f"Model answers, as Ollama counts them: {len(calls)}")

    if calls:
        lines.append(_row("loading the model", [call["load_ms"] / 1000 for call in calls]))
        lines.append(_row("reading the prompt", [call["read_ms"] / 1000 for call in calls]))
        lines.append(_row("writing the answer", [call["write_ms"] / 1000 for call in calls]))
        lines.append(_row("prompt length", [call["read_tokens"] for call in calls], "tok"))
        lines.append(_row("answer length", [call["write_tokens"] for call in calls], "tok"))
        speeds = [
            call["write_tokens"] / (call["write_ms"] / 1000) for call in calls if call["write_ms"]
        ]

        if speeds:
            lines.append(f"  {'writing speed':<34}{median(speeds):>7.1f} tok/s")

    return lines
