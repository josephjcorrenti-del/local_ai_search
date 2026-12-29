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
