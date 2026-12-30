"""Fixtures for every package's tests."""

from dataclasses import replace
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def test_run_logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write every package's run.log under the test's temp folder.

    Tests must never write to the real logs in data/*/logs: `trace` reads
    them to explain real searches.
    """
    from local_ai_search import logging as local_ai_search_log
    from local_search import log as local_search_log

    log_dir = tmp_path / "logs"
    monkeypatch.setattr(local_search_log, "LOG_DIR", log_dir)
    monkeypatch.setattr(local_search_log, "RUN_LOG", log_dir / "local_search.log")

    # An environment variable, so local_ai CLI subprocesses inherit it.
    monkeypatch.setenv("LOCAL_AI_LOG_DIR", str(log_dir / "local_ai"))

    # The sources of the last answer (remarks.py) go to the same folder.
    from local_ai_search import checkpoints, remarks

    real_dirs = local_ai_search_log.ensure_runtime_dirs

    def dirs_for_tests():
        log_dir.mkdir(parents=True, exist_ok=True)
        return replace(
            real_dirs(), log_dir=log_dir, run_log=log_dir / "local_ai_search.log"
        )

    def evidence_dir_for_tests():
        evidence_dir = tmp_path / "evidence"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        return replace(real_dirs(), evidence_dir=evidence_dir)

    monkeypatch.setattr(local_ai_search_log, "ensure_runtime_dirs", dirs_for_tests)
    monkeypatch.setattr(checkpoints, "checkpoints_dir", lambda: tmp_path / "checkpoints")
    monkeypatch.setattr(remarks, "ensure_runtime_dirs", evidence_dir_for_tests)
    return log_dir


@pytest.fixture(autouse=True)
def no_spelling_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every word as written unless a test asks the model itself.

    Spelling correction runs before web searches and would otherwise start
    a local-ai subprocess and an Ollama call in any test with an unusual
    word.
    """
    from local_ai_search.adapters import local_ai

    monkeypatch.setattr(
        local_ai,
        "spelling_choose",
        lambda question, words: [word for word, _ in words],
    )


@pytest.fixture(autouse=True)
def no_search_plan_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Propose no extra searches unless a test asks for them.

    A thin web search would otherwise start a local-ai subprocess and an
    Ollama call to plan sub-question searches.
    """
    from local_ai_search.adapters import local_ai

    monkeypatch.setattr(local_ai, "search_plan", lambda question: [])


@pytest.fixture(autouse=True)
def no_ambiguity_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """Find no ambiguous names unless a test asks for them.

    The check runs before web questions are answered and would otherwise
    start a local-search subprocess that asks Wikipedia.
    """
    from local_ai_search.adapters import local_search

    monkeypatch.setattr(
        local_search, "ambiguity", lambda query: {"status": "checked", "names": []}
    )


@pytest.fixture(autouse=True)
def no_pictures(monkeypatch: pytest.MonkeyPatch) -> None:
    """Find no pictures unless a test asks for them.

    An answer with a Wikipedia source would otherwise start a local-search
    subprocess that asks Wikipedia.
    """
    from local_ai_search.adapters import local_search

    monkeypatch.setattr(local_search, "pictures", lambda titles, subject=None: [])


@pytest.fixture(autouse=True)
def no_evaluation_warm_up(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the answer evaluation's warm-up request unless a test asks for it.

    It would otherwise start a local-ai subprocess and an Ollama call.
    """
    from local_ai_search import answer_evaluation

    monkeypatch.setattr(answer_evaluation, "warm_up_default", lambda model: None)


@pytest.fixture(autouse=True)
def sessions_in_a_temporary_folder(tmp_path_factory, monkeypatch):
    """Tests must never read or change the real sessions (data/local_ai/sessions)."""
    from types import SimpleNamespace

    from local_ai import memory

    folder = tmp_path_factory.mktemp("sessions")
    monkeypatch.setattr(memory, "paths_get", lambda: SimpleNamespace(sessions_dir=folder))


@pytest.fixture(autouse=True)
def gpu_pause_in_a_temporary_folder(tmp_path_factory, monkeypatch):
    """Tests must neither pause nor read the real graphics card setting's pause."""
    from local_ai import runtime

    path = tmp_path_factory.mktemp("gpu") / "gpu_layers_paused_until"
    monkeypatch.setattr(runtime, "_gpu_pause_path", lambda: path)


@pytest.fixture(autouse=True)
def no_followup_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take every question as written unless a test asks for follow-ups.

    It would otherwise start a local-ai subprocess, which reads the real
    session, and an Ollama call.
    """
    from local_ai_search.adapters import local_ai

    monkeypatch.setattr(local_ai, "followup_resolve", lambda question, session_name: question)
