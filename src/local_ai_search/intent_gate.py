from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal

from local_ai.memory import session_context_get


_SESSION_CONTEXT_PATTERNS = (
    "what did i just",
    "what did i tell you",
    "did i just tell you",
    "did i tell you",
    "what did we just",
    "what did we say",
    "what was my",
    "what is my",
    "remind me what",
    "earlier",
    "above",
    "previous",
)

_CURRENT_PATTERNS = (
    "latest",
    "recent",
    "current",
    "today",
    "yesterday",
    "this week",
    "this month",
    "new release",
    "released",
    "announced",
)


# Questions about the user's own life ("what did I eat for breakfast
# yesterday?"). The web cannot answer them: a search returned forum posts
# about other people's meals, and the model presented one as the user's
# breakfast. Checked before the freshness words, which include "yesterday".
_PERSONAL_PATTERN = re.compile(
    r"\b(what|where|when|who|how much|how many|why)\b[^?]{0,20}"
    r"\b(did|do|have|had|was|were|am) i\b[^?]{0,15}\b("
    r"eat|ate|have for|drink|drank|wear|wore|buy|bought|spend|spent|pay|paid|"
    r"leave|left|put|park|parked|sleep|slept|go|went|meet|met|see|saw|"
    r"forget|forgot|lose|lost|do|"
    r"breakfast|lunch|dinner)\b"
    r"|\bwhere (is|are) my\b"
    r"|\bwhere did i (put|leave|park)\b",
    re.IGNORECASE,
)

# Requests to write code. The model answers them directly: a web search
# added irrelevant sources, and the answer opened by describing one
# ("Can you write hello world in rust?").
_LANGUAGES = (
    r"python|rust|go|golang|java|javascript|typescript|c|c\+\+|c#|bash|shell|"
    r"powershell|sql|ruby|php|kotlin|swift|lua|perl|haskell|html|css"
)
_CODE_PATTERN = re.compile(
    r"\b(write|generate|implement|code up|give me|show me|create|make)\b[^?]{0,40}"
    r"\b(code|function|script|program|class|method|snippet|regex|hello world|one-liner)\b"
    r"|\b(write|generate|implement)\b[^?]{0,40}\b(in|using) (" + _LANGUAGES + r")\b",
    re.IGNORECASE,
)


IntentRoute = Literal[
    "model_only",
    "model_knowledge",
    "retrieve",
    "insufficient_context",
]


@dataclass(frozen=True)
class IntentDecision:
    route: IntentRoute
    reason: str

    @property
    def needs_retrieval(self) -> bool:
        return self.route == "retrieve"


def session_context_available(session_name: str | None) -> bool:
    if not session_name:
        return False

    context = session_context_get(session_name)
    return bool(context["available"])


def decide_intent(
    query: str,
    *,
    mode: str = "integrated",
    session_name: str | None = None,
) -> IntentDecision:
    normalized = " ".join(query.lower().split())

    if mode == "web_only":
        return IntentDecision("retrieve", "web_only mode requires retrieval")

    if mode == "ai_only":
        return IntentDecision("model_only", "ai_only mode skips retrieval")

    if _PERSONAL_PATTERN.search(normalized):
        # The session may hold the answer ("I had eggs"); its history
        # still reaches the model.
        return IntentDecision(
            "model_knowledge",
            "question about the user's own life; the web cannot answer it",
        )

    if any(pattern in normalized for pattern in _CURRENT_PATTERNS):
        return IntentDecision("retrieve", "query appears freshness-sensitive")

    if _CODE_PATTERN.search(normalized):
        return IntentDecision(
            "model_knowledge",
            "code request; the model writes code without web sources",
        )

    if any(pattern in normalized for pattern in _SESSION_CONTEXT_PATTERNS):
        if session_context_available(session_name):
            return IntentDecision(
                "model_only",
                "query appears answerable from session context",
            )

        return IntentDecision(
            "insufficient_context",
            "query refers to conversation context but no usable session context is available",
        )

    return IntentDecision("retrieve", "default integrated mode retrieves evidence")
