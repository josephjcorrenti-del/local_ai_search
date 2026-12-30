"""Replies to something said rather than asked (intent_gate.is_remark).

Four kinds (2026-12-29):

* a goodbye or "lol": one short sentence and no question. Asked to end with
  a question, the model kept on about "risk management".
* "so it's fine to hold it", about something that can harm, when no source
  calls it safe: code answers with the sources' figures (safety.py).
* another conclusion ("So they were invited by Penelope."): checked against
  the last answer's sources, as a question. As a remark the model agreed with
  whatever was said, and told to look for mistakes it found them everywhere.
* anything else: a friend's reply (conversation.REMARK_PROMPT).

The sources of the last answer are kept whole in one file per session: the
session itself has only the start of each, without the table that mattered.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from local_ai.memory import session_load
from local_ai_search.logging import log_event
from local_ai_search.paths import ensure_runtime_dirs

CLOSING_PROMPT = (
    "You are chatting with a friend, and the chat is winding down. Reply to what they "
    "just said with one short, warm sentence. Do not ask a question and do not bring up "
    "a topic."
)
CLOSING_FALLBACK = "Sounds good!"
# As for follow-ups (local_ai, followup_max_age_minutes).
_MAX_AGE_MINUTES = 120
_RECENT_MESSAGES = 8

# "So I finally finished the book" tells something; "so I can hold it" concludes.
_CONCLUSION = re.compile(
    r"^(?:(?:well|yeah|yes|ok|okay|oh|ah|hmm+|wow|haha|lol|right|and|but)[,.! ]+)*"
    r"(?:so|then|that means|which means|(?:i )?guess)\b[, ]*",
    re.IGNORECASE,
)
_OWN_STORY = re.compile(
    r"^(?:i|we|my)\b(?! (?:(?:don't|do not) need|need|can|can't|could|should|shouldn't)\b)",
    re.IGNORECASE,
)
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]*\s*|\n+")


def is_conclusion(remark: str) -> bool:
    """True for a remark that concludes something from the answer before it."""
    text = " ".join(remark.replace("\u2019", "'").split())
    start = _CONCLUSION.match(text)

    if start:
        return not _OWN_STORY.match(text[start.end():])

    return bool(re.search(r"\bthen[.!]*$", text, re.IGNORECASE))


def questions_removed(reply: str) -> str:
    """The reply without the sentences that ask something."""
    kept = [part for part in _SENTENCE.findall(reply) if not part.rstrip().endswith("?")]
    return "".join(kept).strip() or CLOSING_FALLBACK


def conclusion_question(question: str, remark: str) -> str:
    """The remark as a question that the sources can answer."""
    return (
        f'{question.strip()} I understood it like this: "{remark.strip()}" Is that right? '
        "Answer in two or three sentences."
    )


def _sources_path(session_name: str | None) -> Path:
    name = hashlib.sha256((session_name or "default").encode()).hexdigest()[:16]
    return ensure_runtime_dirs().evidence_dir / f"last_answer_{name}.json"


def last_sources_save(
    session_name: str | None, question: str, answer: str, evidence: dict[str, Any]
) -> None:
    """Keep an answer's sources for remarks about it. Never costs the answer."""
    try:
        _sources_path(session_name).write_text(
            json.dumps(
                {
                    "question": question,
                    "answer": answer,
                    "results": evidence.get("last_results") or evidence.get("results") or [],
                    "web_retrieval": evidence.get("web_retrieval"),
                }
            ),
            encoding="utf-8",
        )
    except (OSError, TypeError, ValueError) as exc:
        log_event(
            "answer.last_sources.error",
            level="ERROR",
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
        )


def last_sources_get(
    session_name: str | None, *, now: datetime | None = None
) -> dict[str, Any] | None:
    """The last answer with sources, if the conversation is still about it.

    It must be the last sourced answer among the recent messages: a cleared
    session or an answer from elsewhere leaves nothing to go by.
    """
    try:
        saved = json.loads(_sources_path(session_name).read_text(encoding="utf-8"))
        messages = session_load(session_name)["messages"][-_RECENT_MESSAGES:]
    except (OSError, RuntimeError, ValueError, KeyError):
        return None

    for item in reversed(messages):
        if item.get("role") != "assistant" or not (item.get("details") or {}).get("sources"):
            continue

        if not isinstance(saved, dict) or item.get("content") != saved.get("answer"):
            return None

        try:
            said = datetime.fromisoformat(item["timestamp_utc"])
            minutes = ((now or datetime.now(timezone.utc)) - said).total_seconds() / 60
        except (KeyError, TypeError, ValueError):
            return None

        return saved if saved.get("results") and minutes <= _MAX_AGE_MINUTES else None

    return None
