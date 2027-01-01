from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import signal
import threading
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
# followup: the question was completed from the conversation (followup.py),
# so the last turns belong to it.
HISTORY_MODES = ("include", "exclude", "auto", "followup")

# With sources in the prompt, only this much conversation: the model's memory
# is 4096 tokens, the sources take about half, and a longer answer would push
# them out.
SOURCED_TURNS = 4
SOURCED_TURN_CHARS = 600


_SAVING = threading.Event()


@contextmanager
def stop_until_saving() -> Iterator[None]:
    """Let SIGTERM end the program until the answer is being saved.

    A question stopped in between would stay in the session without its
    answer. Main thread only, as Python's signals are.
    """
    def stop(signum: int, frame: object) -> None:
        if not _SAVING.is_set():
            raise SystemExit(128 + signum)

    _SAVING.clear()
    before = signal.signal(signal.SIGTERM, stop)

    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, before)
        _SAVING.clear()


def turns_shortened(turns: list[dict[str, str]]) -> list[dict[str, str]]:
    """The last turns, long ones cut, to fit beside sources."""
    return [
        turn
        if len(turn["content"]) <= SOURCED_TURN_CHARS
        else {**turn, "content": turn["content"][:SOURCED_TURN_CHARS].rstrip() + " ..."}
        for turn in turns[-SOURCED_TURNS:]
    ]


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

    if history == "followup":
        return turns_shortened(turns)

    decision = session_history_decide(user_prompt, turns)
    log_event(
        "chat.history",
        session=session_name,
        event_outcome="included" if decision.include else "excluded",
        reason=decision.reason,
    )
    return turns_shortened(turns) if decision.include else []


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
    seed: int | None = None,
    saved_prompt: str | None = None,
    draft_handler: Callable[[str], None] | None = None,
) -> str:
    """Run a session-aware chat request and return the answer.

    ``saved_prompt`` is what the user typed, saved in the session instead of
    ``user_prompt`` when a follow-up was completed.

    ``seed`` fixes Ollama's sampling, so the same prompt gives the same
    answer: the answer evaluation sets it, so that a change between runs
    is not the model's sampling (78 and 72 facts of 106 from identical
    evidence and prompt, 2026-12-26).

    ``history`` chooses which recent session turns the model sees (see
    HISTORY_MODES). The new turn is saved to the session in every mode.

    ``citation_ranks`` lists the evidence ranks the answer may cite; any
    other [n] is removed. An empty tuple removes every [n] (the answer had
    no evidence). None leaves the answer as written.

    ``draft_handler`` gets the answer piece by piece while the model writes,
    before its citations are checked. The answer returned and saved is the same
    as without it.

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

    options: dict[str, float | int] = {}

    if orchestrator_context is not None:
        options["temperature"] = CONFIG.evidence_temperature

    if seed is not None:
        options["seed"] = seed

        # The seed repeats an answer only on the same split between graphics
        # card and processor.
        if CONFIG.seeded_gpu_layers is not None:
            options["num_gpu"] = CONFIG.seeded_gpu_layers

    if options:
        payload["options"] = options

    if stream:
        parts: list[str] = []

        for chunk in ollama_chat_stream(payload, task="answer"):
            if stream_chunk_handler is not None:
                stream_chunk_handler(chunk)

            parts.append(chunk)

        answer = "".join(parts)
    else:
        if draft_handler is not None:
            pieces: list[str] = []

            for chunk in ollama_chat_stream(payload, task="answer"):
                pieces.append(chunk)
                draft_handler(chunk)

            answer = "".join(pieces)
        else:
            result = ollama_chat(payload, task="answer")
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

    # From here a stop is ignored (stop_until_saving).
    _SAVING.set()
    session_append("user", saved_prompt or user_prompt, session_name)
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


SPELLING_SCHEMA = {
    "type": "object",
    "properties": {"words": {"type": "array", "items": {"type": "string"}}},
    "required": ["words"],
}

_SPELLING_SYSTEM = (
    "You check the spelling of some words in a question. For each word, in "
    "order, return the word the writer meant: one of its suggestions if the "
    "word is a misspelling, or the word unchanged if it is spelled right or "
    "is a name, brand, product, game, software, abbreviation or slang word. "
    'Return JSON: {"words": [...]}, one entry per word.'
)

# Few-shot examples: qwen2.5:3b asked to find typos in a whole question
# found almost none, and rewrote "phi3" as "φ3". Asked about given
# words with suggestions, it fixed every typo tried and kept tech words.
_SPELLING_EXAMPLES = (
    (
        "how do i instal python in ollama",
        (("instal", ("install", "instar", "insta")), ("ollama", ("llama", "olla"))),
        ("install", "ollama"),
    ),
    (
        "best resturant in nyc",
        (("resturant", ("restaurant", "restraint")), ("nyc", ("nc", "nyx"))),
        ("restaurant", "nyc"),
    ),
)


def _spelling_prompt(question: str, words) -> str:
    lines = [f"Question: {question}", "Words:"]

    for word, suggestions in words:
        lines.append(f"- {word} (suggestions: {', '.join(suggestions) or 'none'})")

    return "\n".join(lines)


def spelling_choose(
    question: str,
    words: list[tuple[str, list[str]]],
    model_name: str | None = None,
) -> list[str]:
    """Return, for each word of ``question``, the word the writer meant.

    ``words`` pairs each word to check with its suggested spellings. The
    model only proposes: callers decide which answers to trust. An answer
    of the wrong length or shape returns the words unchanged.
    """
    import json

    unchanged = [word for word, _ in words]

    if not words:
        return unchanged

    ollama_ensure_running()

    messages = [{"role": "system", "content": _SPELLING_SYSTEM}]

    for example, example_words, example_answer in _SPELLING_EXAMPLES:
        messages.append({"role": "user", "content": _spelling_prompt(example, example_words)})
        messages.append(
            {"role": "assistant", "content": json.dumps({"words": list(example_answer)})}
        )

    messages.append({"role": "user", "content": _spelling_prompt(question, words)})

    result = ollama_chat(
        {
            "model": model_name or CONFIG.chat_model_name,
            "stream": False,
            "format": SPELLING_SCHEMA,
            "options": {"temperature": 0},
            "messages": messages,
        },
        task="spelling",
    )

    try:
        chosen = json.loads(result["message"]["content"])["words"]
    except (KeyError, TypeError, ValueError):
        return unchanged

    if (
        not isinstance(chosen, list)
        or len(chosen) != len(words)
        or not all(isinstance(item, str) for item in chosen)
    ):
        return unchanged

    return [item.strip() for item in chosen]


SEARCH_PLAN_SCHEMA = {
    "type": "object",
    "properties": {"searches": {"type": "array", "items": {"type": "string"}}},
    "required": ["searches"],
}

# Plans repeat only with a fixed seed: at temperature 0 alone the CK3
# question got two different plans on two runs.
SEARCH_PLAN_SEED = 42

_SEARCH_PLAN_SYSTEM = (
    "A web search for a question found too few pages. Write up to three "
    "short web searches (2 to 8 words each) that would find pages which "
    "together answer it. Use the words such pages would use, not the "
    "question's wording. Each search covers one part or one fact the answer "
    "needs. If the question joins two topics, search each topic on its own, "
    "with its names. If the question describes something without naming it, "
    "search for the well-known phrase or quote it describes. Copy every name, "
    "abbreviation, game, product and place exactly as the question writes "
    "it. Do not answer the question and do not assume its claims are true. "
    'Return JSON: {"searches": [...]}.'
)

# Few-shot examples, unrelated to the evaluation questions. The last two
# taught the riddle ("what franchise is concerned about winter coming"
# became "winter is coming game of thrones") and two joined topics
# (docs/sub-question-search.md, planner experiment).
_SEARCH_PLAN_EXAMPLES = (
    ("can my dog eat the food i buy for my cat?",
     ("can dogs eat cat food", "cat food vs dog food nutrition")),
    ("did the Dune movie leave out anything important from the book?",
     ("Dune 2021 movie differences from book", "Dune book scenes cut from film")),
    ("who was the first king of the moon kingdom?",
     ("moon kingdom history", "has any country claimed the moon")),
    ("did Tolkien's time in WW1 shape the battles in LOTR?",
     ("Tolkien WW1 Somme experience", "LOTR battles inspired by WW1")),
    ("which movie is worried about a box of chocolates",
     ("life is like a box of chocolates movie quote",)),
)


def search_plan(question: str, model_name: str | None = None) -> list[str]:
    """Propose up to three web searches that together answer ``question``.

    Used when one search for the question found too few sources. The model
    only proposes: callers check each search before running it. An answer
    of the wrong shape returns no searches.
    """
    import json

    ollama_ensure_running()

    messages = [{"role": "system", "content": _SEARCH_PLAN_SYSTEM}]

    for example, searches in _SEARCH_PLAN_EXAMPLES:
        messages.append({"role": "user", "content": example})
        messages.append(
            {"role": "assistant", "content": json.dumps({"searches": list(searches)})}
        )

    messages.append({"role": "user", "content": question})

    result = ollama_chat(
        {
            "model": model_name or CONFIG.chat_model_name,
            "stream": False,
            "format": SEARCH_PLAN_SCHEMA,
            "options": {"temperature": 0, "seed": SEARCH_PLAN_SEED},
            "messages": messages,
        },
        task="plan",
    )

    try:
        searches = json.loads(result["message"]["content"])["searches"]
    except (KeyError, TypeError, ValueError):
        return []

    if not isinstance(searches, list):
        return []

    return [item.strip() for item in searches if isinstance(item, str) and item.strip()]
