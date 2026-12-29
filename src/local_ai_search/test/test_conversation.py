"""Follow-ups in the whole app: search, prompt, session and timing."""

import json
from datetime import datetime, timezone

import pytest

from local_ai_search import conversation, prompt_builder
from local_ai_search.adapters import local_ai
from local_ai_search.intent_gate import decide_intent
from local_ai_search.timing import AnswerTiming, timing_lines

ASKED = "how many cities were burnt?"
MEANT = "how many cities were burnt during Sherman's March to the Sea?"
EVIDENCE = {
    "artifact_type": "web_search_results",
    "results": [{"rank": 1, "title": "March", "url": "https://a.test/", "snippet": "Atlanta burned."}],
}


def test_a_follow_up_is_completed_and_routed_again(monkeypatch) -> None:
    monkeypatch.setattr(local_ai, "followup_resolve", lambda q, s: "write hello world in rust")

    question, decision = conversation.question_resolve("now in rust", decide_intent("now in rust"), "s")

    assert question == "write hello world in rust"
    assert decision.route == "model_knowledge"


@pytest.mark.parametrize("query", ["what is today?", "what did I eat for breakfast?", "what can you do?"])
def test_questions_not_for_the_web_stay_as_written(monkeypatch, query) -> None:
    monkeypatch.setattr(local_ai, "followup_resolve", lambda q, s: pytest.fail("asked the model"))

    assert conversation.question_resolve(query, decide_intent(query), "s")[0] == query


def test_a_failed_rewrite_keeps_the_question(monkeypatch) -> None:
    def fail(question, session):
        raise RuntimeError("no model")

    monkeypatch.setattr(local_ai, "followup_resolve", fail)
    assert conversation.question_resolve(ASKED, decide_intent(ASKED), "s")[0] == ASKED


def test_the_order_of_authority_is_beside_a_follow_up_only() -> None:
    plain = prompt_builder.build_prompt(MEANT, EVIDENCE)
    follow_up = prompt_builder.build_prompt(MEANT, EVIDENCE, follow_up=True)

    assert conversation.FOLLOW_UP_NOTE not in plain
    end = follow_up[-600:]
    assert conversation.FOLLOW_UP_NOTE in end and conversation.FOLLOW_UP_SOURCES_NOTE in end
    no_sources = prompt_builder.build_prompt(MEANT, {"results": []}, follow_up=True)
    assert conversation.FOLLOW_UP_SOURCES_NOTE not in no_sources


def test_the_model_answers_what_was_meant_and_the_session_keeps_what_was_typed(monkeypatch) -> None:
    calls, saved = [], []
    monkeypatch.setattr(
        prompt_builder.local_ai, "chat", lambda q, **options: calls.append((q, options)) or "One [1]."
    )
    monkeypatch.setattr(prompt_builder, "answer_record", lambda s, **fields: saved.append(fields))

    prompt_builder.run_query(MEANT, EVIDENCE, session_name="s", asked=ASKED)
    prompt_builder.run_query(MEANT, EVIDENCE, session_name="s")

    assert calls[0][0] == MEANT
    assert (calls[0][1]["saved_prompt"], calls[0][1]["history"]) == (ASKED, "followup")
    assert saved[0]["evidence"]["understood_as"] == MEANT
    assert "saved_prompt" not in calls[1][1] and calls[1][1]["history"] == "auto"


def test_timings_report_real_answers_only(test_run_logs) -> None:
    timing = AnswerTiming()
    with timing.part("search"):
        pass
    timing.log(route="retrieve", evidence=EVIDENCE, follow_up=False)

    ai_log = test_run_logs / "ai.log"
    call = {"task": "answer", "seeded": False, "load_ms": 0, "read_ms": 1000,
            "read_tokens": 2000, "write_ms": 10_000, "write_tokens": 300}
    ts = datetime.now(timezone.utc).isoformat()
    ai_log.write_text("\n".join(
        json.dumps({"ts": ts, "event": "ollama.chat.ready", "details": {**call, **more}})
        for more in ({}, {"seeded": True, "write_ms": 90_000}, {"task": "plan"})
    ))
    text = "\n".join(timing_lines(search_log=test_run_logs / "local_ai_search.log", ai_log=ai_log))

    assert "Answers in the last 7 days: 1" in text
    assert "counts them: 1" in text
    assert "30.0 tok/s" in text
    assert "no answers" not in timing_lines(search_log=test_run_logs / "none", ai_log=ai_log)[0]


OTHELLO = (
    "I preferred Othello.  I thought his interactions with Iago were very interesting, "
    "but Desdamona and Emaila stole the show."
)


@pytest.mark.parametrize(
    "said",
    [
        OTHELLO,
        "you have to take a shot to score a goal.",
        "I saw the latest Dune movie today",
        "that was funny",
        "thanks, good to know!",
        "My favorite is still Hamlet.",
        "well, he was a complicated man",
    ],
)
def test_a_remark_is_answered_from_the_conversation(said) -> None:
    assert decide_intent(said).route == "conversation"


@pytest.mark.parametrize(
    "asked",
    [
        "I preferred Othello. who wrote it",
        "I like pie, what is the best kind",
        "I want a recipe for apple pie",
        "I'm looking for a good linux laptop",
        "I need help with my resume",
        "i'm trying to install python",
        "I meant during the march",
        "no, I meant the movie",
        "no, in Alabama",
        "I wonder how far the moon is",
        "you should tell me about whales",
        "it support salaries?",
        "linux mint vs ubuntu",
        "tell me about their cognitive functions.",
        "this week in history",
        "my laptop won't turn on",
        "the one in Alabama",
        "now in rust",
        "good pie recipes",
        "cool math games",
    ],
)
def test_a_request_is_not_a_remark(asked) -> None:
    assert decide_intent(asked).route != "conversation"


def test_remarks_do_not_change_the_other_modes() -> None:
    assert decide_intent(OTHELLO, mode="web_only").route == "retrieve"
    assert decide_intent(OTHELLO, mode="ai_only").route == "model_only"


def test_a_remark_is_neither_searched_nor_rewritten(monkeypatch) -> None:
    from local_ai_search import evidence

    monkeypatch.setattr(evidence, "_web_evidence_resolve", lambda *a, **k: pytest.fail("searched"))
    monkeypatch.setattr(local_ai, "followup_resolve", lambda q, s: pytest.fail("asked the model"))
    sent = []
    monkeypatch.setattr(
        prompt_builder.local_ai, "chat", lambda q, **options: sent.append((q, options)) or "Iago is."
    )
    monkeypatch.setattr(prompt_builder, "answer_record", lambda s, **fields: None)

    question, decision = conversation.question_resolve(OTHELLO, decide_intent(OTHELLO), "s")
    found = evidence.resolve_evidence(question, decision=decision, session_name="s")
    assert prompt_builder.run_query(question, found, session_name="s") == "Iago is."

    said, options = sent[0]
    assert said == OTHELLO
    assert options["history"] == "followup"
    assert options["orchestrator_context"] == conversation.REMARK_PROMPT
    assert options["citation_ranks"] == ()


def test_a_remark_with_an_opinion_word_gets_no_opinion_line(monkeypatch) -> None:
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda q, **options: "Iago is sly.")
    monkeypatch.setattr(prompt_builder, "answer_record", lambda s, **fields: None)
    evidence = {"artifact_type": "conversation", "results": []}

    assert prompt_builder.run_query("Othello is the best play.", evidence) == "Iago is sly."
