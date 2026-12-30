"""Progress of a question, and stopping it, with real subprocesses."""

import sys
import threading
import time

from fastapi.testclient import TestClient
import pytest

from local_ai_search import answer_record, question_run
from local_ai_search.api import routes
from local_ai_search.api.app import create_app

ID = "0123456789abcdef" * 2
SLOW = [sys.executable, "-c", "import time; time.sleep(30)"]


def in_background(target):
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return thread


def stopped_after(call) -> float:
    """Seconds until ``call`` ends once the question is stopped."""
    result = {}

    def ask():
        try:
            with question_run.question_run(ID):
                question_run.stage("answer", sources=2)
                call()
        except question_run.QuestionCancelled:
            result["stopped"] = time.monotonic()

    thread = in_background(ask)
    assert question_run.progress(ID, after=None) == {"stage": "answer", "sources": 2}
    time.sleep(0.2)
    asked = time.monotonic()
    assert question_run.cancel(ID)
    thread.join(5)
    return result["stopped"] - asked


def test_a_model_call_is_ended() -> None:
    processes = []

    def call():
        in_background(lambda: (time.sleep(0.1), processes.append(question_run._RUNS[ID].process)))
        question_run.model_call(SLOW)

    assert stopped_after(call) < 2
    assert processes[0].returncode not in (None, 0)


def test_a_search_goes_on_but_is_not_waited_for(tmp_path) -> None:
    done = tmp_path / "done"
    code = f"import time; time.sleep(1); open({str(done)!r}, 'w').close()"
    assert stopped_after(lambda: question_run.search_call([sys.executable, "-c", code])) < 0.6
    assert not done.exists()

    for _ in range(60):
        if done.exists():
            break

        time.sleep(0.1)

    assert done.exists()


def test_a_saved_answer_is_not_stopped() -> None:
    with question_run.question_run(ID):
        run = question_run._RUNS[ID]
        question_run.model_call([sys.executable, "-c", "print('hi')"], saves=True)
        run.cancel()
        question_run.check()
        assert question_run.search_call([sys.executable, "-c", "print('more')"]).stdout == "more\n"


def test_nothing_more_is_started_or_saved_once_stopped(monkeypatch) -> None:
    saved = []
    monkeypatch.setattr(answer_record, "session_display_append", lambda *a, **k: saved.append(a))

    for call in (
        lambda: question_run.model_call(SLOW),
        lambda: question_run.search_call(SLOW),
        lambda: question_run.stage("search"),
        lambda: answer_record.fixed_answer_record("s", "q", "a"),
    ):
        with pytest.raises(question_run.QuestionCancelled), question_run.question_run(ID):
            question_run._RUNS[ID].cancel()
            call()

    assert saved == [] and question_run._RUNS == {}


def test_a_missing_program_is_reported_as_before() -> None:
    with question_run.question_run(ID), pytest.raises(FileNotFoundError):
        question_run.search_call(["no-such-program-here"])


def test_a_question_that_is_not_running(monkeypatch) -> None:
    monkeypatch.setattr(question_run, "_found", lambda query_id: None)
    client = TestClient(create_app())
    assert client.get(f"/api/v1/queries/{ID}").json()["stage"] == "done"
    assert client.post(f"/api/v1/queries/{ID}/cancel").json()["stopping"] is False


def test_the_api_stops_a_question(monkeypatch) -> None:
    monkeypatch.setattr(
        routes.local_ai, "chat", lambda q, session_name: question_run.model_call(SLOW, saves=True)
    )
    client = TestClient(create_app())
    # The app finishes setting up at its first request; two at once failed
    # on a busy computer.
    client.get("/api/v1/nothing")
    answers = []
    thread = in_background(
        lambda: answers.append(
            client.post("/api/v1/query", json={"query": "q", "mode": "ai_only", "query_id": ID})
        )
    )
    assert client.get(f"/api/v1/queries/{ID}").json()["stage"] == "answer"
    assert client.post(f"/api/v1/queries/{ID}/cancel").json() == {"ok": True, "stopping": True}
    thread.join(5)
    assert answers[0].status_code == 409
    assert answers[0].json()["error"]["type"] == "cancelled"


def test_the_id_must_be_one() -> None:
    client = TestClient(create_app())
    assert client.post("/api/v1/query", json={"query": "q", "query_id": "../x"}).status_code == 422
