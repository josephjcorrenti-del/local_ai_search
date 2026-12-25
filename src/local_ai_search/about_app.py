"""Answers to questions about this assistant (the ``about_app`` route).

"What ai model are you running?" was searched on the web; the sources
were about other people's local models and the answer invented facts
about them. The settings hold the answer, so it is given without a
search or a model call.
"""

from __future__ import annotations

from local_ai_search.adapters import local_ai


def about_answer() -> str:
    """Describe the chat model and how answers are made."""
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
