import json

import pytest

from local_ai_search import checkpoints, prompt_builder, trace
from local_ai_search.evidence import evidence_log
from local_ai_search.intent_gate import IntentDecision

LONG = "Wolf Hall was written by Hilary Mantel. " * 120


def evidence(text):
    return {
        "artifact_type": "web_search_results",
        "query": "q",
        "results": [{"rank": 1, "title": "Books", "url": "https://b.test/", "snippet": text}],
        "web_retrieval": {"status": "fresh", "source": "web"},
    }


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(prompt_builder, "answer_record", lambda *args, **kwargs: None)
    monkeypatch.setattr(prompt_builder, "last_sources_save", lambda *args: None)
    return tmp_path


def ask(monkeypatch, written, text=LONG, question="who wrote it", **options):
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda *args, **kwargs: written)
    package = evidence(text)
    evidence_log(question, IntentDecision("retrieve", "test"), package)
    return prompt_builder.run_query(question, package, **options)


def records(data):
    return [json.loads(path.read_text()) for path in sorted((data / "checkpoints").glob("*.json"))]


def test_an_answer_is_kept_with_its_steps_and_check(data, monkeypatch):
    written = "- Wolf Hall [1]\n- Wolf Hall [1]\n- by Matt Haig [1]"
    answer = ask(monkeypatch, written)
    (record,) = records(data)
    assert [step["step"] for step in record["steps"]] == ["model", "tidying"]
    assert (record["steps"][0]["text"], record["steps"][1]["text"]) == (written, answer)
    assert record["sources"][0]["snippet"] == LONG
    assert record["check"]["unsupported"] == ["Matt Haig"]
    assert record["likely_step"] == "model"


def test_little_source_text_is_the_likely_cause(data, monkeypatch):
    ask(monkeypatch, "It was Matt Haig [1].", text="A list of books.")
    assert records(data)[0]["likely_step"] == "page text"


def test_a_list_question_without_a_list_blames_the_page_text(data, monkeypatch):
    question = "what are some popular books?"
    ask(monkeypatch, "Try Matt Haig [1].", question=question)
    listed = f"[List on this page: Wolf Hall; Gilead] {LONG}"
    ask(monkeypatch, "Try Matt Haig [1].", question=question, text=listed)
    assert sorted(record["likely_step"] for record in records(data)) == ["model", "page text"]


def test_what_only_a_correction_added_is_blamed_on_it(data):
    steps = checkpoints.Checkpoints("q", "q", None)
    steps.step("model", "Nothing.")
    steps.step("safety", "Ask Matt Haig.")
    steps.save(evidence(LONG))
    assert records(data)[0]["likely_step"] == "corrections"


def test_the_evaluation_keeps_its_own_records(data, monkeypatch):
    ask(monkeypatch, "It was Matt Haig [1].", history="exclude")
    assert records(data) == []


def test_a_failed_record_never_costs_the_answer(data, monkeypatch):
    (data / "checkpoints").write_text("in the way")
    assert ask(monkeypatch, "Wolf Hall [1].") == "Wolf Hall [1]."


def test_trace_and_checks_show_it(data, monkeypatch):
    ask(monkeypatch, "It was Matt Haig [1].")
    monkeypatch.setattr(trace.local_search, "trace", lambda query: "the search")
    text = trace.trace_text("Who wrote  it")
    assert "in no source: Matt Haig" in text
    assert "likely cause: the model" in text

    summary = "\n".join(checkpoints.summary_lines())
    assert "Answers checked in the last 7 days: 1" in summary
    assert "in no source: 1 of 1 (100%)" in summary
    assert "  1  who wrote it" in summary


def test_an_answer_that_cites_nothing_and_a_gap_in_a_recipe_are_shown(data, monkeypatch):
    ask(monkeypatch, "### Ingredients\n- 1 egg\n### Steps\n1. Beat the butter.")
    monkeypatch.setattr(trace.local_search, "trace", lambda query: "the search")
    text = trace.trace_text("who wrote it")
    assert "cites none of its sources" in text
    assert "not in the ingredients: butter" in text
    summary = "\n".join(checkpoints.summary_lines())
    assert "Answers that cite none of their sources: 1\n  who wrote it" in summary
    assert "Recipes with ingredients missing from their list: 1" in summary


def test_trace_does_not_show_an_older_answer_s_checkpoints(data):
    assert checkpoints.checkpoint_get("who wrote it", not_before="9999-01-01T00:00:00Z") is None


def test_a_deleted_record_is_not_counted(data, monkeypatch):
    ask(monkeypatch, "It was Matt Haig [1].")
    next((data / "checkpoints").glob("*.json")).unlink()
    assert checkpoints.summary_lines() == ["Answers checked in the last 7 days: 0"]


def test_no_answers_yet(data):
    assert checkpoints.summary_lines(days=2) == ["Answers checked in the last 2 days: 0"]
