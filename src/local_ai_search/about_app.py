"""Answers the app gives itself, without a search or a model call.

The date ("what is today?") comes from the clock: a search answered it with
bitcoin prices, then with definitions of the word "today".

Questions about this assistant (also the ``about_app`` route):

"What ai model are you running?" was searched on the web; the sources
were about other people's local models and the answer invented facts
about them. The settings hold the answer, so it is given without a
search or a model call.
"""

from __future__ import annotations

from datetime import datetime

from local_ai_search.adapters import local_ai
from local_ai_search.intent_gate import is_capability_question, is_date_question


CAPABILITIES_ANSWER = """I answer questions with a small AI model that runs on this computer.

- Questions about facts: I search the web first, and list the pages I used so you can check them.
- Matters of opinion: I give the main views and who holds them.
- Coding and general questions: I answer from the model's own knowledge.
- Follow-up questions: I use the earlier messages of the same session.

I can be wrong, so check the sources for anything that matters."""


def about_answer(query: str = "", *, now: datetime | None = None) -> str:
    """Today's date, or the chat model and how answers are made."""
    if is_date_question(query):
        today = now or datetime.now()
        return f"Today is {today:%A}, {today.day} {today:%B %Y}."

    if is_capability_question(query):
        return CAPABILITIES_ANSWER

    try:
        info = local_ai.about()
    except RuntimeError as exc:
        return f"I could not read my model settings: {exc}"

    model = info["chat_model"]
    runtime = info.get("runtime", "Ollama")
    return (
        f"I'm a local assistant. My answers are written by the {model} model, "
        f"running on this computer through {runtime}. When a question needs "
        "facts from outside, I search the web first and list the pages I used "
        "as sources."
    )
