from __future__ import annotations

import subprocess

from local_ai_search.adapters import local_ai


def test_ask_runs_local_ai_prompt(monkeypatch):
    calls = []

    def fake_run(command, *, check, capture_output, text):
        calls.append(
            {
                "command": command,
                "check": check,
                "capture_output": capture_output,
                "text": text,
            }
        )
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="answer text\n",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert local_ai.ask("question text") == "answer text"
    assert calls == [
        {
            "command": ["local-ai", "prompt", "question text"],
            "check": False,
            "capture_output": True,
            "text": True,
        }
    ]


def test_ask_raises_on_failure(monkeypatch):
    def fake_run(command, *, check, capture_output, text):
        return subprocess.CompletedProcess(
            args=command,
            returncode=1,
            stdout="",
            stderr="model failed\n",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    try:
        local_ai.ask("question text")
    except RuntimeError as exc:
        assert str(exc) == "model failed"
    else:
        raise AssertionError("expected RuntimeError")


def test_ask_passes_session_persistence_metadata(monkeypatch):
    calls = []

    def fake_run(command, *, check, capture_output, text):
        calls.append(command)
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="answer text\n",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    answer = local_ai.ask(
        "evidence-aware prompt",
        session_name="api-test-session",
        user_content="question text",
    )

    assert answer == "answer text"
    assert calls == [
        [
            "local-ai",
            "prompt",
            "evidence-aware prompt",
            "--session",
            "api-test-session",
            "--user-content",
            "question text",
        ]
    ]


def test_chat_passes_session_and_orchestrator_context(
    monkeypatch,
):
    calls = []

    def fake_run(command, *, check, capture_output, text):
        calls.append(command)
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="answer text\n",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    answer = local_ai.chat(
        "question text",
        session_name="api-test-session",
        orchestrator_context="evidence context",
        citation_ranks=(1, 3),
    )

    assert answer == "answer text"
    assert calls == [
        [
            "local-ai",
            "chat",
            "question text",
            "--session",
            "api-test-session",
            "--orchestrator-context",
            "evidence context",
            "--citation-ranks",
            "1,3",
        ]
    ]


def test_local_search_results_returns_structured_cached_results(
    monkeypatch,
) -> None:
    from subprocess import CompletedProcess

    from local_ai_search.adapters import local_search

    calls = []

    def run_stub(command, **kwargs):
        calls.append((command, kwargs))
        return CompletedProcess(
            command,
            0,
            stdout='[{"source_type": "web_artifact", "raw_ref": "/tmp/cache.json"}]',
            stderr="",
        )

    monkeypatch.setattr(local_search.subprocess, "run", run_stub)

    results = local_search.search_results(
        "current Python version",
        limit=7,
    )

    assert results == [
        {
            "source_type": "web_artifact",
            "raw_ref": "/tmp/cache.json",
        }
    ]
    assert calls == [
        (
            [
                "local-search",
                "search",
                "current Python version",
                "--limit",
                "7",
                "--json",
                "--local-only",
            ],
            {
                "check": False,
                "capture_output": True,
                "text": True,
            },
        )
    ]


def test_local_search_uses_search_subcommand(monkeypatch) -> None:
    from local_ai_search.adapters import local_search

    calls = []

    monkeypatch.setattr(
        local_search,
        "run_external_command",
        lambda command: calls.append(command) or 0,
    )

    assert local_search.search("Python release") == 0
    assert calls == [
        ["local-search", "search", "Python release"]
    ]

def test_chat_passes_history_mode(monkeypatch):
    calls = []

    def fake_run(command, *, check, capture_output, text):
        calls.append(command)
        return subprocess.CompletedProcess(args=command, returncode=0, stdout="ok\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    local_ai.chat("question text", session_name="s", history="auto")
    local_ai.chat("question text", session_name="s")

    index = calls[0].index("--history")
    assert calls[0][index + 1] == "auto"
    assert "--history" not in calls[1]


# Taken at import: an autouse fixture replaces it in every test.
_SEARCH_PLAN = local_ai.search_plan


def test_search_plan_runs_local_ai_plan(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout='["winter is coming game of thrones"]\n', stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert _SEARCH_PLAN("what franchise is concerned about winter coming") == [
        "winter is coming game of thrones"
    ]
    assert calls == [["local-ai", "plan", "what franchise is concerned about winter coming"]]


def test_search_plan_raises_on_failure_or_bad_output(monkeypatch):
    import pytest

    for code, stdout in ((1, ""), (0, "not json"), (0, '{"searches": []}')):
        monkeypatch.setattr(
            subprocess,
            "run",
            lambda command, code=code, stdout=stdout, **kwargs: subprocess.CompletedProcess(
                command, code, stdout=stdout, stderr="boom"
            ),
        )

        with pytest.raises(RuntimeError):
            _SEARCH_PLAN("q")


def test_about_runs_local_ai_about(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0,
            stdout='{"chat_model": "qwen2.5:3b", "runtime": "Ollama", "ollama_base_url": "x"}\n',
            stderr="",
        ),
    )

    assert local_ai.about()["chat_model"] == "qwen2.5:3b"


def test_about_answer_names_the_model_or_explains_failure(monkeypatch):
    from local_ai_search import about_app

    monkeypatch.setattr(about_app.local_ai, "about", lambda: {"chat_model": "qwen2.5:3b", "runtime": "Ollama"})
    assert "qwen2.5:3b model, running on this computer through Ollama" in about_app.about_answer()

    def broken():
        raise RuntimeError("local-ai about failed")

    monkeypatch.setattr(about_app.local_ai, "about", broken)
    assert "could not read my model settings" in about_app.about_answer()
