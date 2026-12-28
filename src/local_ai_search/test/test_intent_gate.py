from local_ai_search.intent_gate import decide_intent


def test_web_only_requires_retrieval():
    decision = decide_intent("anything", mode="web_only")
    assert decision.needs_retrieval is True


def test_ai_only_skips_retrieval():
    decision = decide_intent("anything", mode="ai_only")
    assert decision.needs_retrieval is False


def test_recent_query_requires_retrieval():
    decision = decide_intent(
        "what is the latest Apple release?",
        mode="integrated",
        session_name="api-test",
    )
    assert decision.needs_retrieval is True


def test_session_followup_skips_retrieval_when_session_present():
    decision = decide_intent(
        "what database did I just tell you I liked?",
        mode="integrated",
        session_name="api-test",
    )
    assert decision.needs_retrieval is False


def test_session_followup_without_session_is_insufficient_context():
    decision = decide_intent(
        "what database did I just tell you I liked?",
        mode="integrated",
        session_name=None,
    )

    assert decision.route == "insufficient_context"
    assert decision.needs_retrieval is False


def test_integrated_defaults_to_retrieval():
    decision = decide_intent("what is sqlite?", mode="integrated")
    assert decision.needs_retrieval is True


def test_session_followup_uses_available_turn_context(monkeypatch):
    from local_ai_search import intent_gate

    monkeypatch.setattr(
        intent_gate,
        "session_context_get",
        lambda session_name: {
            "session": session_name,
            "summary": None,
            "turns": [
                {
                    "role": "user",
                    "content": "My favorite database is SQLite.",
                }
            ],
            "available": True,
        },
    )

    decision = intent_gate.decide_intent(
        "what database did I just tell you I liked?",
        mode="integrated",
        session_name="api-test",
    )

    assert decision.route == "model_only"
    assert decision.needs_retrieval is False


def test_session_followup_uses_available_summary_context(monkeypatch):
    from local_ai_search import intent_gate

    monkeypatch.setattr(
        intent_gate,
        "session_context_get",
        lambda session_name: {
            "session": session_name,
            "summary": "The user said their favorite database is SQLite.",
            "turns": [],
            "available": True,
        },
    )

    decision = intent_gate.decide_intent(
        "what database did I just tell you I liked?",
        mode="integrated",
        session_name="api-test",
    )

    assert decision.route == "model_only"
    assert decision.needs_retrieval is False

import pytest

from local_ai_search.intent_gate import decide_intent as _decide


@pytest.mark.parametrize(
    "query",
    [
        "what did I eat for breakfast yesterday?",
        "where did I park my car?",
        "where are my keys?",
        "how much did I spend last week?",
        "what did i have for dinner",
    ],
)
def test_personal_questions_are_not_searched(query):
    """Regression: "yesterday" sent the breakfast question to web search."""
    assert _decide(query).route == "model_knowledge"


@pytest.mark.parametrize(
    "query",
    [
        "Can you write hello world in rust?",
        "write a python function that reverses a string",
        "generate a bash script to back up my home folder",
        "give me a regex for email addresses",
    ],
)
def test_code_requests_are_answered_by_the_model(query):
    assert _decide(query).route == "model_knowledge"


@pytest.mark.parametrize(
    "query",
    [
        "how do I create a python virtual environment?",
        "what is the latest stable python release?",
        "what did I tell you earlier?",
        "how high can a cat jump?",
        "who wrote pride and prejudice",
        "write a function using the latest react hooks api",
    ],
)
def test_other_questions_keep_their_route(query):
    assert _decide(query).route != "model_knowledge"


def test_model_knowledge_evidence_has_no_sources():
    from local_ai_search.evidence import resolve_evidence

    decision = _decide("Can you write hello world in rust?")
    evidence = resolve_evidence("Can you write hello world in rust?", decision=decision)

    assert evidence == {"artifact_type": "model_knowledge", "results": []}


def test_trace_explains_a_question_answered_without_search(monkeypatch, test_run_logs):
    from local_ai_search import trace
    from local_ai_search.evidence import resolve_evidence

    query = "what did I eat for breakfast yesterday?"
    resolve_evidence(query, decision=_decide(query))
    monkeypatch.setattr(trace.local_search, "trace", lambda q: "No web search")

    text = trace.trace_text(query)

    assert "route: model_knowledge (question about the user's own life" in text
    assert "evidence: none: the intent gate sent the question to the model" in text


def test_questions_about_the_assistant_skip_the_web():
    for question in (
        "What ai model are you running?",
        "which model are you using",
        "what LLM powers you?",
        "Which language model are you based on?",
        "who made you?",
        "are you chatgpt?",
        "what are you?",
    ):
        assert decide_intent(question).route == "about_app", question

    # Questions that only mention models or "you" are searched.
    for question in (
        "What ai model should I run on a 4 GB GPU?",
        "which ai model is best for coding?",
        "who made you laugh the most in sitcoms",
        "what model are you thinking of buying, a ford?",
    ):
        assert decide_intent(question).route == "retrieve", question


@pytest.mark.parametrize(
    "query",
    ["what is today?", "What's the date today?", "what day is it", "what is today's date?",
     "What year is it?", "what\u2019s today\u2019s date"],
)
def test_date_questions_are_answered_from_the_clock(query):
    from datetime import datetime

    from local_ai_search.about_app import about_answer

    assert decide_intent(query).route == "about_app"
    assert about_answer(query, now=datetime(2026, 12, 27)) == "Today is Sunday, 27 December 2026."


@pytest.mark.parametrize(
    "query",
    ["what is the price of bitcoin today", "what is it?", "what is", "what is today's weather",
     "what day is Easter", "what date is the final"],
)
def test_other_questions_are_not_date_questions(query):
    assert decide_intent(query).route != "about_app"


def test_questions_about_what_the_app_does_skip_the_web():
    """Regression: "what can you do?" was searched, with a paid search."""
    from local_ai_search.about_app import CAPABILITIES_ANSWER, about_answer

    for question in ("what can you do?", "Hi, what can you do?", "how does this app work?", "what does this app do"):
        assert decide_intent(question).route == "about_app", question
        assert about_answer(question) == CAPABILITIES_ANSWER

    for question in ("what can you do with a biology degree?", "what can you do in skyrim", "how do you work out tax"):
        assert decide_intent(question).route != "about_app", question
