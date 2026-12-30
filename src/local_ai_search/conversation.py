"""What a question means in its conversation, and what outranks what.

The order when they disagree (decisions.md, 2026-08-17 and 2026-12-29):

1. the user's newest message, corrections included
2. the sources, for facts
3. the conversation, for what the question is about
4. the model's own knowledge, for what the others leave open

The model follows notes beside the question, not general rules, so a
follow-up gets this order there. Other questions carry no conversation, and
their prompt does not change.
"""

from __future__ import annotations

from local_ai_search.adapters import local_ai
from local_ai_search.intent_gate import IntentDecision, decide_intent
from local_ai_search.last_sources import answering_passages, kind_added
from local_ai_search.logging import log_event
from local_ai_search.remarks import last_sources_get
from local_ai_search.safety import temperature_named
from local_ai_search.temperatures import temperatures_answer

FOLLOW_UP_NOTE = (
    "This question continues the conversation above, which shows what it is "
    "about. If the user corrects something, the user is right about what they "
    "meant."
)
FOLLOW_UP_SOURCES_NOTE = (
    "Take facts from the sources, not from earlier answers: where they differ, "
    "the sources are right, and say that the earlier answer was wrong."
)


# The whole prompt for a remark (intent_gate.is_remark): the rules for answers
# would have the model explain the remark as if it had been a question. Asked
# for "one thought of your own", the 3B model praised every play in turn; asked
# to pick one thing and given an example, it answers what was said. It does not
# understand sayings, with or without a rule for them (2026-12-29).
REMARK_PROMPT = "\n".join(
    [
        "You are chatting with a friend who just made a remark. Reply in two or "
        "three sentences.",
        "",
        "- Pick one particular thing they said, name it, and say what you think "
        "about it and why.",
        "- Then ask one short question about it.",
        "- If they say you were wrong, do not defend the answer and do not make up "
        "a new one: say which part may be wrong.",
        "- State only facts you are sure of. No lists, no headings, no numbers in "
        "brackets.",
        "",
        "Example. Friend: I liked the lighthouse best, the hotel was dull. You: The "
        "lighthouse sounds like the better memory, since a view like that is hard to "
        "forget and a dull hotel is not. Did you climb to the top?",
    ]
)


def follow_up_notes(*, sources: bool) -> list[str]:
    return [FOLLOW_UP_NOTE, *([FOLLOW_UP_SOURCES_NOTE] if sources else [])]


def question_resolve(
    query: str,
    decision: IntentDecision,
    session_name: str | None,
) -> tuple[str, IntentDecision]:
    """The question with its subject named, and how to answer that.

    Only questions that would be searched: the others are about the app, the
    session or the user, and are answered as written. A failure here must not
    cost the user an answer.
    """
    if decision.route not in ("retrieve", "conversation"):
        return query, decision

    last = last_sources_get(session_name)

    if last and temperatures_answer(query, str(last["answer"])):
        return query, IntentDecision("conversation", "asks for another unit of temperature")

    if decision.route != "retrieve":
        return query, decision

    named = temperature_named(query, str(last["answer"])) if last else None

    if named is not None:
        return named, decide_intent(named, session_name=session_name)

    try:
        resolved = local_ai.followup_resolve(query, session_name)
    except (RuntimeError, OSError) as exc:
        log_event(
            "answer.followup.error",
            level="ERROR",
            event_outcome="failure",
            error_message=str(exc)[-2000:],
            error_type=type(exc).__name__,
        )
        return query, decision

    if resolved == query:
        return query, decision

    if last and not answering_passages(resolved, last["results"]):
        resolved = kind_added(resolved, last)

    return resolved, decide_intent(resolved, session_name=session_name)
