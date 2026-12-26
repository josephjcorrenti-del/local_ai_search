"""Ask which meaning was intended before answering about an ambiguous name.

"How far is Pittsburg from DC?" was answered for Pittsburg, Kansas, and
"Was Hamilton there?" for the musical. The 3B chat model picks one
meaning and never says there were others, so the question is asked
before any search or model call, with the likeliest meaning (the most
viewed on Wikipedia) suggested and a rewritten question to ask instead:

    Which "Pittsburg" do you mean? Most likely:
      Pittsburgh: Second-most populous city in Pennsylvania, U.S.
    Other meanings:
      Pittsburg, California: City in California, United States
      ...
    If you meant Pittsburgh, ask: How far is Pittsburgh from DC?

local_search finds the names (``local-search ambiguity``); see
local_search/ambiguity.py for what counts as one. The check is skipped
when the session already holds conversation, which may say which one was
meant.
"""

from __future__ import annotations

import re
from typing import Any

from local_ai_search.adapters import local_search
from local_ai_search.intent_gate import IntentDecision, session_context_available

def _meaning_line(meaning: dict[str, Any]) -> str:
    description = str(meaning.get("description") or "").strip()
    title = str(meaning.get("title") or "").strip()
    return f"  {title}: {description}" if description else f"  {title}"


def clarifying_question(query: str, names: list[dict[str, Any]]) -> str | None:
    """The question to print instead of an answer, or None to answer."""
    blocks: list[str] = []
    rewritten = query.strip()
    suggestions: list[str] = []

    for item in names:
        name = str(item.get("name") or "").strip()
        meanings = [m for m in item.get("meanings") or [] if isinstance(m, dict) and m.get("title")]

        if not name or len(meanings) < 2:
            continue

        # The full title: "USS Enterprise (CVN-65)", not "USS Enterprise",
        # which is itself ambiguous and was asked about again. A question
        # containing a meaning's title is answered (local_search).
        best = str(meanings[0]["title"]).strip()
        suggestions.append(best)
        rewritten = re.sub(
            rf"(?<!\w){re.escape(name)}(?!\w)", lambda _m: best, rewritten, count=1
        )
        blocks.append(
            "\n".join(
                [
                    f'Which "{name}" do you mean? Most likely:',
                    _meaning_line(meanings[0]),
                    "Other meanings:",
                    *(_meaning_line(m) for m in meanings[1:]),
                ]
            )
        )

    if not blocks:
        return None

    return "\n\n".join(blocks) + (
        f"\n\nIf you meant {' and '.join(suggestions)}, ask: {rewritten}"
    )


def clarification_needed(
    query: str,
    *,
    decision: IntentDecision,
    session_name: str | None,
) -> str | None:
    """A clarifying question for a web question about an ambiguous name."""
    if decision.route != "retrieve" or session_context_available(session_name):
        return None

    check = local_search.ambiguity(query)
    return clarifying_question(query, check.get("names") or [])
