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


# Questions about this assistant ("What ai model are you running?"). A web
# search found articles about other people's local models, and the model
# described them, inventing "Meta (now part of Apple)". The app knows the
# answer, so it is given from local-ai's settings (about_app.py). The
# question must end at "you" (or "you running", "you based on"), so "who
# made you laugh in sitcoms" and "what model are you buying" are searched.
_ABOUT_APP_PATTERN = re.compile(
    r"\b(what|which)\b[^?]{0,25}\b(model|llm|ai|language model)\b[^?]{0,20}"
    r"\b(are you|do you use|powers you|runs you|is running you)"
    r"( running| using| running on| based on| built on| on)?\W*$"
    r"|\bwhat are you running (on|with)\W*$"
    r"|\bwho (made|built|created|trained|wrote) you\W*$"
    r"|\bare you (chatgpt|gpt|claude|gemini|copilot|llama|qwen|an ai|a bot|a robot|a human)\W*$"
    r"|^what are you\W*$",
    re.IGNORECASE,
)


# Only the whole question: "what can you do with a biology degree" is searched.
_CAPABILITY_PATTERN = re.compile(
    r"^(so |hi |hello |hey )?(what (can|do) (you|this app|this program|this) (do|help( me)? with)"
    r"|what (is|does) this (app|program)( do| for)?"
    r"|how (do|does) (you|this app|this program) work"
    r"|what can i ask( you)?)\W*$",
    re.IGNORECASE,
)


def is_capability_question(query: str) -> bool:
    """True for "what can you do?": asked of the app, not of the web."""
    return bool(_CAPABILITY_PATTERN.search(" ".join(query.replace(",", " ").split())))


# Only the whole question: "what is today's bitcoin price" is searched.
_DATE_PATTERN = re.compile(
    r"^(what|which) (is|day is|date is|year is|month is) (it )?"
    r"(today|now|today's date|the date|the date today|the current date|today's day)?\W*$"
    r"|^what's (today|the date|the date today|today's date)\W*$"
    r"|^what (day|date|year|month) is (it|today)( today| now)?\W*$",
    re.IGNORECASE,
)


def is_date_question(query: str) -> bool:
    """True for a question that asks only for today's date."""
    normalized = " ".join(query.lower().replace("\u2019", "'").split())
    return bool(_DATE_PATTERN.search(normalized)) and normalized.rstrip("?!. ") not in (
        "what is", "which is", "what is it", "which is it",
    )


# Remarks: "I preferred Othello. I thought his interactions with Iago were
# very interesting" was searched whole and answered "found no pages", and "you
# have to take a shot to score a goal." with the rules of water polo
# (2026-12-29). A sentence that starts with a pronoun and asks nothing is said
# to someone; it is not a search.
_REMARK_START = re.compile(
    r"^(?:(?:well|yeah|yes|yep|no|nah|ok|okay|hmm+|haha|lol|wow|oh|ah|true|sure|honestly|"
    r"actually|personally|but|and|so|to me|for me)[,.! ]+)*"
    r"(?:(?:i|you|we|he|she|they)(?:'\w+)?\b"
    # Not "this week in history", nor "my laptop won't turn on" (wants help).
    r"|(?:it|that|this|those|these)(?:'\w+| (?:is|are|was|were|will|would|has|had|does|did|"
    r"makes?|made|sounds?|looks?|seems?|reminds?|really|just|must|might|could)\b)"
    r"|my (?:favou?rites?|guess|opinion|pick|choice|preference|bad)\b)",
    re.IGNORECASE,
)
_SMALL_TALK = re.compile(
    r"^(?:(?:ok|okay|yes|no|yeah|wow|haha|lol|cool|nice|great|awesome|interesting|good|"
    r"thanks|thank you|thx|hello|hi|hey|good (?:morning|afternoon|evening|night)|bye|"
    r"goodbye|very|so much|a lot|that|to know|one|point|job|answer|there)[,.! ]*)+$",
    re.IGNORECASE,
)
# "I want a recipe", "I'm looking for ...", "I need help with ...", "I meant the
# movie", "I get an error": these ask for something.
_REMARK_REQUEST = re.compile(
    r"\b(?:i|we)(?:'d| would|'m| am|'re| are|'ve| have)?(?: \w+ly| just| also| still| really)?"
    r" (?:want|need|meant|mean|wonder|wondering|like to|love to|looking|trying|curious|"
    r"interested|planning|thinking (?:of|about)|stuck|unsure|not sure|having|get|got|getting|"
    r"have to|have an?|can't|cannot|can not|don't (?:know|understand|get)|do not (?:know|understand)|"
    r"forgot|asked|was asking|was wondering|keep getting)\b"
    r"|\b(?:you|it|that|this) (?:should|could|can) (?:tell|show|give|explain|find|search|look|help|write)\b",
    re.IGNORECASE,
)
_ASKS = re.compile(
    r"^(?:(?:and|but|so|also|now|then|please|ok|okay)[, ]+)*"
    r"(?:who|what|when|where|which|why|how|whose|whom|is|are|was|were|am|do|does|did|can|could|"
    r"will|would|should|shall|may|might|has|have|had|tell|show|give|explain|describe|compare|"
    r"list|find|search|look up|look for|help|write|make|create|define|summarize|name|recommend|"
    r"suggest|convert|calculate|translate|let me know|please)(?:'s|'re)?\b",
    re.IGNORECASE,
)


# "That's all i can think of" was asked about "risk management" (2026-12-29).
_GREETING = re.compile(r"\b(?:hello|hi|hey|good (?:morning|afternoon|evening))\b", re.IGNORECASE)
_CLOSING = re.compile(
    r"^(?:(?:ok|okay|well|no|nope|nah|yeah|yes|lol|haha|thanks|thank you|alright|great|cool|"
    r"good to know)[,.! ]+)*"
    r"(?:(?:that's|that is|that'll be|that will be) (?:all|it|everything)"
    r"(?: (?:for (?:now|today|tonight|me)|thanks|(?:that )?i(?:'ve got| can| have| had| need| needed| wanted)\b[^,;]{0,30}))?"
    r"|(?:thanks|thank you|thx)(?: so much| very much| a lot)? for [^,;]{1,40}"
    r"|(?:i'm|i am) (?:done|good|all set)(?: (?:for )?(?:now|today|tonight|thanks))?"
    r"|(?:no more|no other|no further) questions[^,;]{0,20}|nothing else[^;]{0,20}"
    r"|(?:i )?(?:gotta|got to|have to|need to) (?:go|run)(?: now)?"
    r"|(?:talk|see) (?:to )?(?:you|ya)(?: later| soon| tomorrow)?)[.! ]*$",
    re.IGNORECASE,
)


def is_closing(query: str) -> bool:
    """True for small talk that ends an exchange: "lol", "thanks", "that's all"."""
    text = " ".join(query.replace("\u2019", "'").split())

    if not text or "?" in text or _GREETING.search(text):
        return False

    return bool(_CLOSING.match(text) or _SMALL_TALK.match(text))


def is_remark(query: str) -> bool:
    """True for something said rather than asked ("I preferred Othello.").

    Any doubt means a question: a remark that is searched gets a poor
    answer, a question that is not searched gets a guess.
    """
    text = " ".join(query.replace("\u2019", "'").split())

    if not text or "?" in text:
        return False

    if _SMALL_TALK.match(text) or is_closing(text):
        return True

    if not _REMARK_START.match(text) or _REMARK_REQUEST.search(text):
        return False

    return len(text.split()) >= 3 and not any(
        _ASKS.match(part.strip()) for part in re.split(r"[.!;,\n]+", text) if part.strip()
    )


IntentRoute = Literal[
    "model_only",
    "model_knowledge",
    "retrieve",
    "insufficient_context",
    "about_app",
    "conversation",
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

    if _ABOUT_APP_PATTERN.search(normalized) or is_capability_question(query):
        return IntentDecision(
            "about_app",
            "question about this assistant; answered from its settings",
        )

    if is_date_question(query):
        return IntentDecision("about_app", "asks for today's date; answered from the clock")

    if _PERSONAL_PATTERN.search(normalized):
        # The session may hold the answer ("I had eggs"); its history
        # still reaches the model.
        return IntentDecision(
            "model_knowledge",
            "question about the user's own life; the web cannot answer it",
        )

    if is_remark(query) and not _CODE_PATTERN.search(normalized):
        # Before the freshness words: "I saw the new Dune movie today."
        return IntentDecision(
            "conversation",
            "a remark, not a question; answered from the conversation",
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
