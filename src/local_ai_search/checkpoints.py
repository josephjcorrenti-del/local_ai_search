"""What each step did to an answer, kept to find where it went wrong.

For every answer the model wrote: the source text it was given, its own
words, the text after each correction that changed it, and how the result
compares with the sources (source_check.py). `trace "<question>"` shows one
answer, `checks` adds them up.

One file per answer in data/local_ai_search/checkpoints/. The log gets the
counts and the file's name. Evaluation runs keep their own records.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from local_ai_search.config import EVIDENCE_MAX_CHARS
from local_ai_search.logging import log_event, run_log_path
from local_ai_search.paths import get_paths
from local_ai_search.source_check import source_check
from local_ai_search.source_conflicts import list_lines
from local_ai_search.timing import events_get
from local_search.ranked_lists import asks_for_list

EVENT = "answer.check"
MODEL_STEP = "model"

STEP_TEXT = {
    "page text": "the text taken from the pages",
    "model": "the model, adding to its sources",
    "corrections": "our own corrections",
}


def checkpoints_dir() -> Path:
    return get_paths().data_root / "checkpoints"


def likely_step(
    question: str,
    results: list[dict[str, Any]],
    written: dict[str, Any],
    final: dict[str, Any],
) -> str | None:
    """The step that most likely put unsupported claims in an answer.

    A guess, for adding up: with little source text the model had to fill in
    from memory, which better page text can help. So it had when the question
    asks for a list and no list was read from the pages.
    """
    if not final["unsupported"]:
        return None

    if not set(final["unsupported"]) & set(written["unsupported"]):
        return "corrections"

    chars = sum(len(str(result.get("snippet") or "")) for result in results)
    listless = asks_for_list(question) and not list_lines(results, unnumbered=True)
    return "page text" if listless or chars < EVIDENCE_MAX_CHARS / 2 else "model"


class Checkpoints:
    """The steps of one answer."""

    def __init__(self, asked: str, question: str, session_name: str | None) -> None:
        self.asked = asked
        self.question = question
        self.session = session_name
        self.steps: list[dict[str, str]] = []

    def step(self, name: str, text: str) -> str:
        """Keep the text when this step changed it, and give it back."""
        if not self.steps or self.steps[-1]["text"] != text:
            self.steps.append({"step": name, "text": text})

        return text

    def save(self, evidence: dict[str, Any]) -> None:
        """Check and keep the answer. Never costs the answer."""
        try:
            self._save(evidence)
        except Exception as exc:  # noqa: BLE001 - only a record
            log_event(
                "answer.check.error",
                level="ERROR",
                event_outcome="failure",
                error_message=str(exc),
                error_type=type(exc).__name__,
            )

    def _save(self, evidence: dict[str, Any]) -> None:
        results = evidence.get("results") or []
        written = source_check(self.question, results, self.steps[0]["text"])
        final = source_check(self.question, results, self.steps[-1]["text"])
        now = datetime.now(timezone.utc)
        record = {
            "saved_at": now.isoformat(),
            "session": self.session,
            "asked": self.asked,
            "question": self.question,
            "sources": results,
            "artifact_path": evidence.get("artifact_path"),
            "steps": self.steps,
            "check": final,
            "model_check": written,
            "likely_step": likely_step(self.question, results, written, final),
        }
        directory = checkpoints_dir()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"answer_{now:%Y%m%d%H%M%S}_{uuid4().hex[:8]}.json"
        path.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
        log_event(
            EVENT,
            event_outcome="unsupported" if final["unsupported"] else "supported",
            details={
                "query": self.asked,
                "file": path.name,
                "claims": final["claims"],
                "unsupported": len(final["unsupported"]),
                "wrong_source": len(final["wrong_source"]),
                "uncited": final["uncited"],
                "cites_nothing": final["cites_nothing"],
                "missing": len(final["missing"]),
                "likely_step": record["likely_step"],
            },
        )


def _events(days: float, now: datetime | None = None) -> list[dict[str, Any]]:
    since = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    return events_get(run_log_path(), EVENT, since)


def checkpoint_get(query: str, *, not_before: str | None = None) -> dict[str, Any] | None:
    """The record of the last answer to a question, since ``not_before``."""
    key = " ".join(query.lower().split())

    for event in reversed(_events(3650)):
        if not_before is not None and event["ts"] < not_before:
            return None

        if " ".join(str(event["details"].get("query")).lower().split()) == key:
            try:
                path = checkpoints_dir() / Path(str(event["details"]["file"])).name
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, KeyError):
                return None

    return None


def checkpoint_lines(record: dict[str, Any]) -> list[str]:
    """One answer's steps and check as plain text."""
    check = record["check"]
    chars = sum(len(str(source.get("snippet") or "")) for source in record["sources"])
    lines = [
        "Checkpoints of the answer:",
        f"  source text given to the model: {chars} characters",
        *(
            f"    [{source.get('rank')}] {len(str(source.get('snippet') or ''))} characters"
            for source in record["sources"]
        ),
        "  changed after the model wrote it: "
        + (", ".join(step["step"] for step in record["steps"][1:]) or "nothing"),
        f"  names, quotes, amounts and numbers: {check['claims']}, {check['uncited']} without a citation",
        "  in no source: " + ("; ".join(check["unsupported"]) or "none"),
    ]

    # Not in records from before 2026-12-30, 9 am.
    if check.get("cites_nothing"):
        lines.append("  cites none of its sources: probably from the model's own memory")

    if check.get("missing"):
        lines.append(f"  used in the steps, not in the ingredients: {', '.join(check['missing'])}")

    for item in check["wrong_source"]:
        lines.append(
            f"  cited to the wrong source: {item['claim']} "
            f"(cites {item['cited']}, found in {item['found_in']})"
        )

    if record.get("likely_step"):
        lines.append(f"  likely cause: {STEP_TEXT[record['likely_step']]}")

    return lines


def summary_lines(*, days: float = 7, now: datetime | None = None) -> list[str]:
    """The checks of the last days added up, and the worst answers."""
    directory = checkpoints_dir()
    found = [
        event["details"]
        for event in _events(days, now)
        if (directory / Path(str(event["details"].get("file"))).name).is_file()
    ]
    lines = [f"Answers checked in the last {days:g} days: {len(found)}"]

    if not found:
        return lines

    claims = sum(item["claims"] for item in found)

    def share(key: str) -> str:
        total = sum(item[key] for item in found)
        return f"{total} of {claims}" + (f" ({100 * total / claims:.0f}%)" if claims else "")

    lines.extend(
        [
            f"  names, quotes, amounts and numbers in no source: {share('unsupported')}",
            f"  cited to the wrong source: {share('wrong_source')}",
            f"  without a citation: {share('uncited')}",
        ]
    )

    for key, text in (
        ("cites_nothing", "Answers that cite none of their sources"),
        ("missing", "Recipes with ingredients missing from their list"),
    ):
        queries = [str(item["query"]) for item in found if item.get(key)]

        if queries:
            lines.append(f"{text}: {len(queries)}")
            lines.extend(f"  {query}" for query in queries[-5:])

    bad = sorted((item for item in found if item["unsupported"]), key=lambda item: -item["unsupported"])

    if bad:
        lines.append(f"Answers with something in no source: {len(bad)}, by likely cause:")
        lines.extend(
            f"  {text}: {count}"
            for step, text in STEP_TEXT.items()
            if (count := sum(item["likely_step"] == step for item in bad))
        )
        lines.append("Worst answers (see each with `local-ai-search trace \"<question>\"`):")
        lines.extend(f"  {item['unsupported']:>3}  {item['query']}" for item in bad[:10])

    return lines
