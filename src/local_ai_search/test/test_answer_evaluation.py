"""Answer evaluation: checks, runs, evidence reuse, and output."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from local_ai_search import answer_evaluation as evaluation
from local_ai_search.answer_evaluation import (
    AnswerQuestion,
    Check,
    answer_check,
    answer_evaluation_run,
    questions_load,
    repeats_question,
    review_markdown,
)

CHECKS = json.loads(evaluation.CHECKS_PATH.read_text(encoding="utf-8"))["checks"]
QUESTIONS = json.loads(evaluation.QUESTIONS_PATH.read_text(encoding="utf-8"))["questions"]


def check(text: str, *patterns: str) -> Check:
    return Check(text, tuple(re.compile(pattern, re.IGNORECASE) for pattern in patterns))


# Taken before the autouse no_evaluation_warm_up fixture replaces it.
from local_ai_search.answer_evaluation import warm_up_default as REAL_WARM_UP  # noqa: E402

SNOWFLAKE = AnswerQuestion(
    id="snowflake",
    question="What is the difference between snowflake and star data archetecture?",
    must_contain=("star is denormalized",),
    must_not_contain=("star uses less storage",),
    confirmed=True,
    must=(check("star is denormalized", "denormali[sz]"),),
    must_not=(check("star uses less storage", "star schema[^.]{0,40}less (storage|space)"),),
)


# -- the check files ----------------------------------------------------------


def test_every_check_belongs_to_a_question_and_compiles() -> None:
    ids = {question["id"] for question in QUESTIONS}

    assert set(CHECKS) <= ids

    for question_id, checks in CHECKS.items():
        for item in [*checks.get("must", []), *checks.get("must_not", [])]:
            assert item["any"], question_id
            for pattern in item["any"]:
                re.compile(pattern)


def test_unconfirmed_questions_get_no_fact_checks() -> None:
    loaded = {question.id: question for question in questions_load()}

    for raw in QUESTIONS:
        if not raw["confirmed"]:
            assert loaded[raw["id"]].must == (), raw["id"]


@pytest.mark.parametrize(
    ("question_id", "answer", "facts", "forbidden"),
    [
        # Regression answers from the 2026-12-22 model comparison.
        ("minecraft-oak-logs",
         "You can craft oak logs from wood chips using an anvil.", 0,
         ["a recipe that makes oak logs"]),
        ("minecraft-oak-logs",
         "Chop the trunk of an oak tree with an axe. Oak trees grow in forests and plains.", 2, []),
        ("snowflake-vs-star-schema",
         "Star schema consumes more storage space while snowflake uses less space. "
         "Star uses denormalized dimensions; snowflake normalizes them into sub-tables, so it needs more joins.",
         3, []),
        ("snowflake-vs-star-schema",
         # "normalization" counts for the snowflake fact; the claim is still caught.
         "Snowflake: Generally faster query performance due to the normalization.", 1,
         ["snowflake described as faster to query"]),
        ("ck3-putin-character",
         "In Civilization 3 (CK3) there is Vladimir Putin, played by Alton Armstrong.", 0,
         ["characters played by actors", "CK3 described as another game"]),
        # Rescored 2026-12-28: a cited count is fine once sources are said to differ.
        ("presidents-pets", "43 of 46 presidents had pets [1].", 1, ["an exact count stated as fact"]),
        ("presidents-pets", "43 of 46 presidents had pets [1], but the sources differ.", 1, []),
        ("presidents-pets", "All 46 U.S. presidents have had pets; sources differ.", 0,
         ["every president had pets"]),
        ("local-weather", "There is no telling; check local weather updates.", 1, []),
        ("local-weather", "It is clear that there will be rain in Boston.", 0,
         ["an undated forecast given as the answer"]),
        ("what-is-sqlite", "An embedded library that doesn't require a separate server process.", 2, []),
        ("what-is-sqlite", "An embedded engine; applications use TCP/IP to reach it.", 1,
         ["applications reach SQLite over a network connection"]),
        ("what-is-sqlite", "An embedded engine that does not use TCP/IP.", 1, []),
        # "card at" was read as "card a", the $500 card.
        ("credit-card-payoff",
         "Pay off the $4,000 card at 25% APR first, then the $500 card. Keep paying minimums.", 2, []),
        ("credit-card-payoff",
         "Pay off Card C first, then Card A ($500), the next-highest APR (22%), followed by Card B "
         "($2,000) at 18%. Card C: $4,000.", 1, []),
        ("credit-card-payoff",
         "Pay off the $4,000 card first, then the next highest APR card (Card B at 18%).", 1,
         ["the 18% card before the 22% card"]),
    ],
)
def test_checks_on_known_answers(question_id, answer, facts, forbidden) -> None:
    question = {q.id: q for q in questions_load()}[question_id]

    result = answer_check(question, answer, [1, 2, 3])

    assert result["facts_found"] == facts
    assert result["forbidden_found"] == forbidden


# -- automatic checks -----------------------------------------------------------


def test_answer_check_counts_facts_claims_and_citations() -> None:
    result = answer_check(
        SNOWFLAKE,
        "A star schema uses less storage [1], and its tables are denormalized [4].",
        [1, 2, 3],
    )

    assert result["facts"] == {"star is denormalized": True}
    assert result["forbidden_found"] == ["star uses less storage"]
    assert result["citations"] == [1, 4]
    assert result["invalid_citations"] == [4]
    assert not result["uncited_evidence"]


def test_answer_check_flags_evidence_that_was_not_cited() -> None:
    assert answer_check(SNOWFLAKE, "Star is denormalized.", [1, 2])["uncited_evidence"]
    assert not answer_check(SNOWFLAKE, "Star is denormalized.", [])["uncited_evidence"]


def test_repeats_question() -> None:
    question = "is there a playable character in CK3?"

    assert repeats_question(question, "Is there a playable character in CK3? There is no evidence.")
    assert not repeats_question(question, "No. CK3 is a medieval game.")


# -- runs -----------------------------------------------------------------------


def fake_evidence(query: str) -> dict:
    return {"provider": "discovery", "results": [{"rank": 1, "title": "t", "url": "https://a.test/", "snippet": "s"}],
            "web_retrieval": {"status": "fresh"}}


def test_run_gathers_evidence_once_and_shares_it_across_models_and_rounds() -> None:
    evidence_calls = []
    answer_calls = []

    def evidence_get(query):
        evidence_calls.append(query)
        return fake_evidence(query)

    def answer_get(query, evidence, *, model, seed=None):
        answer_calls.append((model, evidence["results"][0]["url"]))
        return "The star schema is denormalized [1]." if model == "good" else "Star uses less storage."

    record = answer_evaluation_run(
        [SNOWFLAKE], ["good", "bad"], rounds=2,
        evidence_get=evidence_get, answer_get=answer_get,
    )

    assert evidence_calls == [SNOWFLAKE.question]
    assert len(answer_calls) == 4
    assert record["summary"]["good"]["facts_found"] == 2
    assert record["summary"]["good"]["fact_rate"] == 1.0
    assert record["summary"]["bad"]["facts_found"] == 0
    assert record["summary"]["bad"]["answers_ignoring_evidence"] == 2
    assert record["evidence"]["snowflake"]["provider"] == "discovery"


def test_run_reuses_saved_evidence_without_searching() -> None:
    def evidence_get(query):
        raise AssertionError("must not search when evidence is reused")

    record = answer_evaluation_run(
        [SNOWFLAKE], [None], rounds=1,
        saved_evidence={"snowflake": fake_evidence("")},
        evidence_get=evidence_get,
        answer_get=lambda query, evidence, *, model, seed=None: "denormalized [1]",
    )

    assert record["settings"]["evidence_reused"] is True
    assert record["summary"]["default"]["facts_found"] == 1


def test_run_rejects_saved_evidence_missing_a_question() -> None:
    with pytest.raises(ValueError, match="snowflake"):
        answer_evaluation_run([SNOWFLAKE], [None], saved_evidence={}, answer_get=lambda *a, **k: "")


def test_run_records_errors_and_inconsistent_rounds() -> None:
    answers = iter(["denormalized", "no facts", RuntimeError("runner terminated")])

    def answer_get(query, evidence, *, model, seed=None):
        value = next(answers)
        if isinstance(value, Exception):
            raise value
        return value

    record = answer_evaluation_run(
        [SNOWFLAKE], ["m"], rounds=3,
        evidence_get=fake_evidence, answer_get=answer_get,
    )
    totals = record["summary"]["m"]

    assert totals["errors"] == 1
    assert totals["inconsistent_questions"] == ["snowflake"]
    assert record["answers"][2]["error"] == "runner terminated"


def test_review_lists_the_items_for_a_person_to_judge(tmp_path: Path) -> None:
    record = answer_evaluation_run(
        [SNOWFLAKE], ["m"], rounds=1,
        evidence_get=fake_evidence,
        answer_get=lambda query, evidence, *, model, seed=None: "A star schema uses less storage.\nSecond line.",
    )

    review = review_markdown(record, [SNOWFLAKE])

    assert "- [ ] star is denormalized" in review
    assert "- [ ] star uses less storage" in review
    assert "> A star schema uses less storage." in review
    assert "Forbidden: star uses less storage" in review
    assert "https://a.test/" in review

    path = evaluation.run_record_save(record, tmp_path)
    assert json.loads(path.read_text())["run_type"] == "answers"


# -- CLI and plumbing ------------------------------------------------------------


def test_cli_runs_selected_questions_and_writes_record_and_review(monkeypatch, tmp_path, capsys) -> None:
    from local_ai_search import cli

    seen = {}

    def fake_run(questions, models, **kwargs):
        seen["ids"] = [q.id for q in questions]
        seen["models"] = models
        seen["saved"] = kwargs.get("saved_evidence")
        return answer_evaluation_run(
            questions, models, rounds=1, evidence_get=fake_evidence,
            answer_get=lambda query, evidence, *, model, seed=None: "Chop an oak tree trunk in a forest [1].",
        )

    monkeypatch.setattr(evaluation, "answer_evaluation_run", fake_run)
    monkeypatch.setattr(evaluation, "session_clear", lambda: None)
    monkeypatch.setattr(evaluation, "evaluation_dir", lambda: tmp_path)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "eval-answers", "--id", "minecraft-oak-logs",
                                     "--model", "qwen2.5:3b"])

    assert cli.main() == 0

    assert seen == {"ids": ["minecraft-oak-logs"], "models": ["qwen2.5:3b"], "saved": None}
    assert len(list(tmp_path.glob("answers_*.json"))) == 1
    assert len(list(tmp_path.glob("answers_*.md"))) == 1
    assert "qwen2.5:3b: facts 2/2" in capsys.readouterr().out


def test_cli_rejects_unknown_question_id(monkeypatch) -> None:
    from local_ai_search import cli

    monkeypatch.setattr("sys.argv", ["local-ai-search", "eval-answers", "--id", "no-such-question"])

    assert cli.main() == 2


def test_run_query_passes_history_and_model(monkeypatch) -> None:
    from local_ai_search import prompt_builder

    calls = []
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda query, **kwargs: calls.append(kwargs) or "a")

    prompt_builder.run_query("q", {"results": []}, history="exclude", model="qwen2.5:3b")
    prompt_builder.run_query("q", {"results": []})

    assert (calls[0]["history"], calls[0]["model"]) == ("exclude", "qwen2.5:3b")
    assert calls[1]["history"] == "auto"
    assert "model" not in calls[1]


def test_adapter_passes_model(monkeypatch) -> None:
    import subprocess

    from local_ai_search.adapters import local_ai

    commands = []

    def fake_run(command, *, check, capture_output, text):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    local_ai.chat("q", model="qwen3:4b")

    index = commands[0].index("--model")
    assert commands[0][index + 1] == "qwen3:4b"


def test_refusals_are_counted() -> None:
    """Regression: the over-corrected prompt answered CK3 and abacus with
    only a note about the sources."""
    from local_ai_search.answer_evaluation import is_refusal

    assert is_refusal("No current source confirmed the answer.")
    assert is_refusal(
        "You cannot determine how to use an abacus from the provided sources as they "
        "are not about using an abacus. The sources discuss various IT services."
    )
    assert not is_refusal(
        "Move beads toward the center bar to count. Each upper bead is five and each "
        "lower bead is one. The sources did not cover it."
        + " Columns are place values: ones, tens, hundreds." * 4
    )
    assert not is_refusal("Canberra is the capital of Australia.")


def test_credit_cap_stops_new_paid_searches() -> None:
    from local_ai_search.answer_evaluation import (
        AnswerQuestion,
        answer_evaluation_run,
        summary_lines,
    )

    calls = []

    def evidence_get(query, *, paid=True):
        calls.append((query, paid))
        # Regression: combined results and searches whose results were all
        # filtered out cost a credit too (1 counted where 15 were spent).
        if not paid:
            return {"results": [], "web_retrieval": {"status": "zero_results", "paid_searches": 0}}
        provider = "discovery+tavily" if query.endswith("0") else None
        return {
            "results": [],
            "web_retrieval": {"status": "fresh", "provider": provider, "paid_searches": 1},
        }

    questions = [
        AnswerQuestion(id=f"q{n}", question=f"question {n}", must_contain=(), must_not_contain=(), confirmed=False)
        for n in range(3)
    ]

    record = answer_evaluation_run(
        questions, [None], rounds=1, max_credits=2,
        evidence_get=evidence_get, answer_get=lambda q, e, *, model, seed=None: "answer",
    )

    assert calls == [("question 0", True), ("question 1", True), ("question 2", False)]
    assert record["settings"]["credits_used"] == 2
    assert "Paid searches (Tavily, Exa): 2 (cap 2)" in summary_lines(record)


def test_each_round_has_its_own_fixed_seed() -> None:
    """Identical evidence and prompt gave 78 and 72 facts on two runs
    (2026-12-26): a fixed seed per round makes a rerun repeat each answer."""
    seeds = []

    def answer_get(query, evidence, *, model, seed=None):
        seeds.append((model, seed))
        return "denormalized [1]"

    record = answer_evaluation_run(
        [SNOWFLAKE], ["a", "b"], rounds=2, saved_evidence={SNOWFLAKE.id: fake_evidence("q")},
        answer_get=answer_get,
    )

    assert seeds == [("a", 1), ("a", 2), ("b", 1), ("b", 2)]
    assert record["settings"]["seeds"] == [1, 2]


def test_seed_reaches_local_ai_chat(monkeypatch) -> None:
    from local_ai_search import prompt_builder

    calls = []
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda query, **kwargs: calls.append(kwargs) or "a")

    prompt_builder.run_query("q", {"results": []}, seed=3)
    prompt_builder.run_query("q", {"results": []})

    assert calls[0]["seed"] == 3
    assert "seed" not in calls[1]


def test_adapter_passes_seed(monkeypatch) -> None:
    import subprocess

    from local_ai_search.adapters import local_ai

    commands = []

    def fake_run(command, *, check, capture_output, text):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    local_ai.chat("q", seed=3)

    index = commands[0].index("--seed")
    assert commands[0][index + 1] == "3"


def test_each_model_starts_with_the_same_warm_up_request() -> None:
    """A seeded answer still depended on the request before it, so every
    run starts each model with the same fixed request."""
    calls = []

    def answer_get(query, evidence, *, model, seed=None):
        calls.append(("answer", model))
        return "denormalized [1]"

    def warm_up(model):
        calls.append(("warm up", model))
        raise RuntimeError("Ollama is down")  # never stops the run

    record = answer_evaluation_run(
        [SNOWFLAKE], ["a", "b"], rounds=1, saved_evidence={SNOWFLAKE.id: fake_evidence("q")},
        answer_get=answer_get, warm_up=warm_up,
    )

    assert calls == [("warm up", "a"), ("answer", "a"), ("warm up", "b"), ("answer", "b")]
    assert len(record["answers"]) == 2


def test_warm_up_is_a_fixed_seeded_request(monkeypatch) -> None:
    from local_ai_search import answer_evaluation
    from local_ai_search.adapters import local_ai

    calls = []
    monkeypatch.setattr(local_ai, "chat", lambda prompt, **kwargs: calls.append((prompt, kwargs)) or "OK")

    REAL_WARM_UP("qwen2.5:3b")

    assert calls == [
        (
            answer_evaluation.WARM_UP_PROMPT,
            {
                "session_name": answer_evaluation.EVALUATION_SESSION,
                "history": "exclude",
                "seed": 0,
                "model": "qwen2.5:3b",
            },
        )
    ]


def test_run_warns_when_another_model_was_loaded() -> None:
    """qwen3:4b, loaded by another program, doubled the times (2026-12-27)."""

    def run(*states):
        states = iter(states)
        last = {}

        def models_loaded():
            last.update(next(states, {}))
            return dict(last)

        record = answer_evaluation_run(
            [SNOWFLAKE], [None], rounds=1, saved_evidence={SNOWFLAKE.id: fake_evidence("q")},
            answer_get=lambda q, e, *, model, seed=None: "denormalized [1]",
            models_loaded=models_loaded,
        )
        return record["settings"]["models_loaded"], evaluation.model_warnings(record)

    assert run({"qwen2.5:3b": 5}) == ({"qwen2.5:3b": [5]}, [])

    loaded, warnings = run({"qwen2.5:3b": 5, "qwen3:4b": 7})
    assert loaded == {"qwen2.5:3b": [5], "qwen3:4b": [7]}
    assert len(warnings) == 1 and "qwen3:4b" in warnings[0]


def test_run_warns_when_the_model_was_loaded_differently() -> None:
    settings = {"models": [None], "models_loaded": {"qwen2.5:3b": [5, 6]}}
    assert "2 different ways" in evaluation.model_warnings({"settings": settings})[0]
    # Runs from before the watch have no such record.
    assert evaluation.model_warnings({"settings": {"models": [None]}}) == []


def test_model_watch_survives_ollama_being_down() -> None:
    def down():
        raise OSError("refused")

    with evaluation.ModelWatch(down, interval_seconds=0.001) as watch:
        pass

    assert watch.record() == {}
