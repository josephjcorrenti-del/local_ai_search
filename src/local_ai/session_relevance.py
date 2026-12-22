"""Decide whether a session's recent turns relate to a new question.

Recent turns help a follow-up ("and which one saves more interest?") and
hurt a new topic: with no evidence, a small model may answer the previous
question again ("snowflake vs star schema" after two debt snowball
questions got the debt answer). Turns are included only when the new
question looks related:

* it shares a topic word with a recent user question (topic words come
  from the chunk rule in ``local_search.query_relevance``)
* it is short and refers back ("it", "that one", "the same"), or starts
  with a continuation ("and", "but", "what about")
* it has no topic of its own ("why?", "tell me more")

A question that repeats a recent one (same topic words) is answered fresh,
without history: asking again suggests the earlier answer was not good
enough, and showing it would invite the model to repeat it.

Otherwise the question is treated as a new topic. The turn is still saved
to the session either way; only what the model sees changes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from local_search.query_relevance import query_chunks, text_words

# Words that point back at something said earlier.
REFERRING_WORDS = frozenset(
    {
        "it", "its", "they", "them", "their", "this", "that", "these",
        "those", "he", "him", "his", "she", "her", "one", "ones", "same",
        "above", "earlier", "previous", "again", "instead", "else", "more",
        "also", "too", "former", "latter",
    }
)

# Openings that continue the conversation.
CONTINUATION_STARTS = (
    ("and",),
    ("but",),
    ("so",),
    ("or",),
    ("also",),
    ("then",),
    ("what", "about"),
    ("how", "about"),
    ("what", "if"),
    ("why", "not"),
)

# Referring words only signal a follow-up in short questions; a long
# question that happens to contain "that" usually stands on its own.
SHORT_QUESTION_WORDS = 8

# How many recent user questions to compare against.
RECENT_USER_TURNS = 3


@dataclass(frozen=True)
class HistoryDecision:
    include: bool
    reason: str


def _topic_words(text: str) -> set[str]:
    return {word for chunk in query_chunks(text) for word in chunk}


def session_history_decide(
    question: str,
    turns: Sequence[dict[str, str]],
) -> HistoryDecision:
    """Return whether recent turns should be shown with this question."""
    if not turns:
        return HistoryDecision(False, "no_history")

    words = text_words(question)

    if any(tuple(words[: len(start)]) == start for start in CONTINUATION_STARTS):
        return HistoryDecision(True, "continuation")

    if len(words) <= SHORT_QUESTION_WORDS and REFERRING_WORDS.intersection(words):
        return HistoryDecision(True, "refers_back")

    topic = _topic_words(question)

    if not topic:
        return HistoryDecision(True, "no_topic")

    recent_questions = [
        turn.get("content", "")
        for turn in turns
        if turn.get("role") == "user"
    ][-RECENT_USER_TURNS:]
    recent_topic: set[str] = set()

    for text in recent_questions:
        recent_topic |= _topic_words(text)

    if any(topic == _topic_words(text) for text in recent_questions):
        return HistoryDecision(False, "repeated_question")

    if topic & recent_topic:
        return HistoryDecision(True, "shared_topic")

    return HistoryDecision(False, "new_topic")
