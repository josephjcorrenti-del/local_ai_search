import subprocess

from fastapi.testclient import TestClient

from local_ai_search import clarify
from local_ai_search.adapters import local_search
from local_ai_search.api.app import create_app
from local_ai_search.intent_gate import IntentDecision

# Taken before the autouse no_ambiguity_check fixture replaces it.
REAL_AMBIGUITY = local_search.ambiguity

RETRIEVE = IntentDecision("retrieve", "default integrated mode retrieves evidence")

PITTSBURG = {
    "name": "Pittsburg",
    "meanings": [
        {"title": "Pittsburgh", "description": "City in Pennsylvania", "views": 60000, "url": ""},
        {"title": "Pittsburg, California", "description": "City in California", "views": 2500, "url": ""},
        {"title": "Pittsburg, Kansas", "description": "", "views": 2100, "url": ""},
    ],
}


def names_found(monkeypatch, names, calls=None):
    def fake(query):
        if calls is not None:
            calls.append(query)
        return {"status": "checked", "names": names}

    monkeypatch.setattr(local_search, "ambiguity", fake)


def test_question_suggests_the_likeliest_meaning_and_a_question_to_ask():
    text = clarify.clarifying_question("How far is Pittsburg from DC?", [PITTSBURG])

    assert text == (
        'Which "Pittsburg" do you mean? Most likely:\n'
        "  Pittsburgh: City in Pennsylvania\n"
        "Other meanings:\n"
        "  Pittsburg, California: City in California\n"
        "  Pittsburg, Kansas\n"
        "\n"
        "If you meant Pittsburgh, ask: How far is Pittsburgh from DC?"
    )


def test_the_rewritten_question_uses_the_full_title():
    names = [
        {
            "name": "Enterprise",
            "meanings": [{"title": "USS Enterprise (CVN-65)"}, {"title": "Enterprise, Alabama"}],
        }
    ]

    text = clarify.clarifying_question("Tell me about the Enterprise?", names)

    assert text.endswith(
        "If you meant USS Enterprise (CVN-65), ask: Tell me about the USS Enterprise (CVN-65)?"
    )


def test_only_the_whole_name_is_replaced():
    names = [
        {
            "name": "Hamilton",
            "meanings": [{"title": "Lewis Hamilton"}, {"title": "Alexander Hamilton"}],
        }
    ]

    text = clarify.clarifying_question("Was Hamilton at Hamiltonville?", names)

    assert text.endswith("ask: Was Lewis Hamilton at Hamiltonville?")


def test_two_names_are_asked_about_together():
    mercury = {"name": "Mercury", "meanings": [{"title": "Mercury (planet)"}, {"title": "Mercury (element)"}]}

    text = clarify.clarifying_question("Is Pittsburg near Mercury?", [PITTSBURG, mercury])

    assert text.count("do you mean?") == 2
    assert text.endswith(
        "If you meant Pittsburgh and Mercury (planet), ask: Is Pittsburgh near Mercury (planet)?"
    )


def test_no_question_without_a_choice():
    assert clarify.clarifying_question("What is Zorp?", []) is None
    one = {"name": "Zorp", "meanings": [{"title": "Zorp Inc"}]}
    assert clarify.clarifying_question("What is Zorp?", [one]) is None


def test_only_web_questions_without_conversation_are_checked(monkeypatch):
    calls = []
    names_found(monkeypatch, [PITTSBURG], calls)
    monkeypatch.setattr(clarify, "session_context_available", lambda name: name == "trip")

    code = IntentDecision("model_knowledge", "code request")

    assert clarify.clarification_needed("How far is Pittsburg?", decision=code, session_name=None) is None
    assert clarify.clarification_needed("How far is Pittsburg?", decision=RETRIEVE, session_name="trip") is None
    assert calls == []

    text = clarify.clarification_needed("How far is Pittsburg?", decision=RETRIEVE, session_name=None)

    assert text.startswith('Which "Pittsburg" do you mean?')
    assert calls == ["How far is Pittsburg?"]


def test_adapter_runs_local_search_ambiguity(monkeypatch):
    calls = []

    def fake_run(command, *, check, capture_output, text):
        calls.append(command)
        return subprocess.CompletedProcess(
            command, 0, stdout='{"status": "checked", "names": []}', stderr=""
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert REAL_AMBIGUITY("Was Hamilton there?") == {"status": "checked", "names": []}
    assert calls == [["local-search", "ambiguity", "Was Hamilton there?"]]


def test_adapter_failures_find_no_names(monkeypatch):
    def failed(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="boom")

    monkeypatch.setattr(subprocess, "run", failed)
    assert REAL_AMBIGUITY("q") == {"status": "unavailable", "names": [], "error": "boom"}

    def garbage(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout="not json", stderr="")

    monkeypatch.setattr(subprocess, "run", garbage)
    assert REAL_AMBIGUITY("q")["names"] == []

    def missing(command, **kwargs):
        raise FileNotFoundError("local-search")

    monkeypatch.setattr(subprocess, "run", missing)
    assert REAL_AMBIGUITY("q")["status"] == "unavailable"


def test_cli_prints_the_question_and_does_not_search(monkeypatch, capsys):
    from local_ai_search import cli

    names_found(monkeypatch, [PITTSBURG])

    def no_search(*args, **kwargs):
        raise AssertionError("searched")

    monkeypatch.setattr(cli, "resolve_evidence", no_search)
    monkeypatch.setattr(cli.prompt_builder, "run_query", no_search)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "How far is Pittsburg from DC?"])

    assert cli.main() == 0

    out = capsys.readouterr().out
    assert out.startswith('Which "Pittsburg" do you mean?')
    assert "ask: How far is Pittsburgh from DC?" in out


def test_api_returns_the_question_as_the_answer(monkeypatch):
    from local_ai_search.api import routes

    names_found(monkeypatch, [PITTSBURG])
    monkeypatch.setattr(clarify, "session_context_available", lambda name: False)

    def no_search(*args, **kwargs):
        raise AssertionError("searched")

    monkeypatch.setattr(routes, "resolve_evidence", no_search)
    monkeypatch.setattr(routes.prompt_builder, "run_query", no_search)

    response = TestClient(create_app()).post(
        "/api/v1/query",
        json={"query": "How far is Pittsburg from DC?", "mode": "integrated"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"].startswith('Which "Pittsburg" do you mean?')
    assert body["evidence"] is None
    assert body["retrieval"]["status"] == "needs_clarification"


def test_no_meaning_is_suggested_when_views_are_incomplete():
    text = clarify.clarifying_question(
        "How far is Pittsburg from DC?", [{**PITTSBURG, "views_complete": False}]
    )

    assert text == (
        'Which "Pittsburg" do you mean? Some meanings:\n'
        "  Pittsburgh: City in Pennsylvania\n"
        "  Pittsburg, California: City in California\n"
        "  Pittsburg, Kansas\n"
        "\n"
        'Ask again with the full name in place of "Pittsburg".'
    )
