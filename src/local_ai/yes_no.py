"""Decide a yes/no question from a few sentences of web pages.

The model picks the sentence and says yes, no or "not said". It is then asked
again with that sentence alone: in the first look it said "no" from sentences
that show nothing ("Linux Mint can run programs designed for Microsoft", for
whether Microsoft makes it). Only when both agree is there a decision (2027-01-02).
"""

from __future__ import annotations

import json
from typing import Any

from local_ai.config import CONFIG
from local_ai.runtime import ollama_chat, ollama_ensure_running

_SEED = 42
_ANSWER = {"type": "string", "enum": ["yes", "no", "not said"]}


def _ask(prompt: str, properties: dict[str, Any], model: str) -> dict[str, Any]:
    result = ollama_chat(
        {
            "model": model,
            "stream": False,
            "format": {"type": "object", "properties": properties, "required": list(properties)},
            "options": {"temperature": 0, "seed": _SEED, "num_predict": 60},
            "messages": [{"role": "user", "content": prompt}],
        },
        task="yes_no",
    )

    try:
        answer = json.loads(result["message"]["content"])
    except ValueError:
        return {}

    return answer if isinstance(answer, dict) else {}


def yes_no_decide(
    question: str, sentences: list[tuple[str, str]], model_name: str | None = None
) -> dict[str, Any] | None:
    """{"answer": "yes" or "no", "sentence": index}, or None when they do not tell.

    ``sentences`` are (page title, sentence).
    """
    if not sentences:
        return None

    ollama_ensure_running()
    model = model_name or CONFIG.chat_model_name
    listed = "\n".join(f"{number}. ({title}) {text}" for number, (title, text) in enumerate(sentences, 1))
    first = _ask(
        f"Sentences from web pages:\n{listed}\n\nQuestion: {question}\n\n"
        "Which sentence answers the question, and is the answer yes or no? "
        'If no sentence tells, answer "not said".',
        {"sentence": {"type": "integer"}, "answer": _ANSWER},
        model,
    )
    number, answer = first.get("sentence"), first.get("answer")

    if answer not in ("yes", "no") or not isinstance(number, int) or not 1 <= number <= len(sentences):
        return None

    title, text = sentences[number - 1]
    # A "yes" it confirms too rarely when warned that the sentence may not tell
    # ("Ollama runs on llama.cpp"); a "no" it says too easily without.
    check = (
        f'"{text}" (from the web page "{title}")\n\nGoing by this alone: {question}\n\n'
        "Answer yes, no, or not said."
        if answer == "yes"
        else f'A web page called "{title}" says: "{text}"\n\nQuestion: {question}\n\n'
        "Does this sentence alone answer the question with yes or with no? "
        'If it does not tell, answer "not said".'
    )
    second = _ask(check, {"answer": _ANSWER}, model)
    return {"answer": answer, "sentence": number - 1} if second.get("answer") == answer else None
