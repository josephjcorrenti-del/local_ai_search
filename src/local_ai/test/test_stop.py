import os
import signal

import pytest

from local_ai import chat, memory


def test_a_stop_ends_the_program_but_never_between_question_and_answer(monkeypatch) -> None:
    def term(*args, **kwargs):
        os.kill(os.getpid(), signal.SIGTERM)
        return {"message": {"content": "Hi."}}

    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    before = signal.getsignal(signal.SIGTERM)

    # While the model writes: nothing is saved.
    monkeypatch.setattr(chat, "ollama_chat", term)

    with pytest.raises(SystemExit), chat.stop_until_saving():
        chat.chat_answer_get("hello", session_name="s")

    assert memory.session_load("s")["messages"] == []
    assert signal.getsignal(signal.SIGTERM) is before

    # While it is saved: both are.
    append = memory.session_append
    monkeypatch.setattr(chat, "ollama_chat", lambda *a, **k: {"message": {"content": "Hi."}})
    monkeypatch.setattr(chat, "session_append", lambda *a: (append(*a), term()))

    with chat.stop_until_saving():
        assert chat.chat_answer_get("hello", session_name="s") == "Hi."

    assert [item["role"] for item in memory.session_load("s")["messages"]] == ["user", "assistant"]
