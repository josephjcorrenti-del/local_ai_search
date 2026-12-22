from __future__ import annotations

from typing import Callable

from local_ai.citations import (
    citation_validation_get,
    citations_clean,
)
from local_ai.config import CONFIG
from local_ai.log import log_event
from local_ai.memory import session_append, session_turns_get
from local_ai.session_relevance import session_history_decide

# include: always show recent turns (interactive chat, where a follow-up
# such as "now in javascript" has no words in common with the question
# before it). exclude: never. auto: only when the question looks related
# to recent turns (integrated answers, where an unrelated history can
# replace missing evidence).
HISTORY_MODES = ("include", "exclude", "auto")


def session_history_get(
    user_prompt: str,
    session_name: str | None,
    history: str,
) -> list[dict[str, str]]:
    """Return the recent turns to show the model, per the history mode."""
    if history not in HISTORY_MODES:
        raise ValueError(f"history must be one of {', '.join(HISTORY_MODES)}")

    if history == "exclude":
        return []

    turns = session_turns_get(session_name)

    if history == "include":
        return turns

    decision = session_history_decide(user_prompt, turns)
    log_event(
        "chat.history",
        session=session_name,
        event_outcome="included" if decision.include else "excluded",
        reason=decision.reason,
    )
    return turns if decision.include else []
from local_ai.runtime import (
    ollama_chat,
    ollama_chat_stream,
    ollama_ensure_running,
)


def chat_answer_get(
    user_prompt: str,
    session_name: str | None = None,
    model_name: str | None = None,
    stream: bool = False,
    stream_chunk_handler: Callable[[str], None] | None = None,
    *,
    orchestrator_context: str | None = None,
    citation_ranks: tuple[int, ...] | None = None,
    history: str = "include",
) -> str:
    """Run a session-aware chat request and return the answer.

    ``history`` chooses which recent session turns the model sees (see
    HISTORY_MODES). The new turn is saved to the session in every mode.

    ``citation_ranks`` lists the evidence ranks the answer may cite; any
    other [n] is removed. An empty tuple removes every [n] (the answer had
    no evidence). None leaves the answer as written.

    With ``orchestrator_context`` (an evidence-backed answer) that context
    is the only system message, and the answer uses the lower
    ``evidence_temperature``.
    """
    if stream and citation_ranks is not None:
        raise ValueError("citation validation does not support streaming")

    ollama_ensure_running()

    model = model_name or CONFIG.chat_model_name

    # Small models follow one short system prompt better than two.
    system_prompt = (
        orchestrator_context
        if orchestrator_context is not None
        else (
            "You are a concise local assistant. "
            "Help with general questions, coding, debugging, and technical reasoning. "
            "Be practical and direct."
        )
    )
    messages = [{"role": "system", "content": system_prompt}]

    messages.extend(session_history_get(user_prompt, session_name, history))
    messages.append({"role": "user", "content": user_prompt})

    payload = {
        "model": model,
        "stream": stream,
        "messages": messages,
    }

    if orchestrator_context is not None:
        payload["options"] = {"temperature": CONFIG.evidence_temperature}

    if stream:
        parts: list[str] = []

        for chunk in ollama_chat_stream(payload):
            if stream_chunk_handler is not None:
                stream_chunk_handler(chunk)

            parts.append(chunk)

        answer = "".join(parts)
    else:
        result = ollama_chat(payload)
        answer = result["message"]["content"]

        if citation_ranks is not None:
            validation = citation_validation_get(
                answer,
                citation_ranks,
                citation_required=bool(citation_ranks),
            )

            if not validation.valid:
                log_event(
                    "chat.citations.cleaned",
                    session=session_name,
                    model=model,
                    event_outcome="invalid" if validation.invalid_ranks else "missing",
                    reason=(
                        f"invalid={list(validation.invalid_ranks)} "
                        f"cited={len(validation.cited_ranks)}"
                    ),
                )

            answer = citations_clean(answer, citation_ranks)

    session_append("user", user_prompt, session_name)
    session_append("assistant", answer, session_name)

    return answer


def prompt_answer_get(
    prompt: str,
    model_name: str | None = None,
    *,
    session_name: str | None = None,
    user_content: str | None = None,
) -> str:
    """Run an orchestrator-supplied prompt and optionally persist the turn."""
    ollama_ensure_running()

    payload = {
        "model": model_name or CONFIG.chat_model_name,
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a concise local assistant. "
                    "Answer clearly and directly."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
    }

    result = ollama_chat(payload)
    answer = result["message"]["content"]

    if user_content is not None:
        session_append("user", user_content, session_name)
        session_append("assistant", answer, session_name)

    return answer