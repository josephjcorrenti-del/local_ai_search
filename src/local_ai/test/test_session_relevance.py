"""Session history is shown only when a question relates to it."""

from __future__ import annotations

import pytest

from local_ai import chat
from local_ai.session_relevance import session_history_decide

DEBT_HISTORY = [
    {"role": "user", "content": "how does the debt snowball method compare to the avalanche method"},
    {"role": "assistant", "content": "The snowball method pays the smallest balance first."},
    {"role": "user", "content": "how many presidents had pets?"},
    {"role": "assistant", "content": "Most presidents had pets."},
]


@pytest.mark.parametrize(
    ("question", "include", "reason"),
    [
        # Regression: answered with the debt answer when evidence was missing.
        ("What is the difference between snowflake and star data archetecture?", False, "new_topic"),
        ("what is sqlite?", False, "new_topic"),
        ("where do i find oak trees in Minecraft?", False, "new_topic"),
        ("and which one saves more interest?", True, "continuation"),
        ("what about avalanche?", True, "continuation"),
        ("which one saves more interest?", True, "refers_back"),
        ("how many of them had dogs?", True, "refers_back"),
        ("tell me more", True, "refers_back"),
        ("why?", True, "no_topic"),
        ("is the snowball method better for motivation?", True, "shared_topic"),
        ("did any presidents keep horses?", True, "shared_topic"),
        # Long questions containing "that" or "it" usually stand alone.
        ("what is the movie that won best picture in 2020 and who directed it in the end",
         False, "new_topic"),
    ],
)
def test_session_history_decide(question, include, reason):
    decision = session_history_decide(question, DEBT_HISTORY)

    assert (decision.include, decision.reason) == (include, reason)


def test_repeated_question_is_answered_without_history():
    """Regression: a re-asked question saw its own earlier wrong answer."""
    history = [
        *DEBT_HISTORY,
        {"role": "user", "content": "What is the difference between snowflake and star data archetecture?"},
        {"role": "assistant", "content": "The debt snowball method and the debt avalanche method..."},
    ]

    decision = session_history_decide(
        "what is the difference between Snowflake and star data archetecture",
        history,
    )

    assert (decision.include, decision.reason) == (False, "repeated_question")


def test_no_history_means_nothing_to_include():
    assert session_history_decide("and why?", []).reason == "no_history"


def test_only_recent_user_questions_count_as_shared_topic():
    old_then_new = [
        {"role": "user", "content": "tell me about sqlite"},
        {"role": "assistant", "content": "SQLite is an embedded database."},
        *[
            item
            for topic in ("tcp udp", "linux mint", "oak trees minecraft")
            for item in (
                {"role": "user", "content": topic},
                {"role": "assistant", "content": "ok"},
            )
        ],
    ]

    assert session_history_decide("how big can a sqlite database get", old_then_new).reason == "new_topic"


# --- chat_answer_get history modes ------------------------------------------


@pytest.fixture
def fake_chat(monkeypatch):
    calls: dict[str, list] = {"payloads": [], "saved": [], "logged": []}

    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(chat, "session_turns_get", lambda session_name: list(DEBT_HISTORY))

    def fake_ollama_chat(payload, *, task="other"):
        calls["payloads"].append(payload)
        return {"message": {"content": "answer"}}

    monkeypatch.setattr(chat, "ollama_chat", fake_ollama_chat)
    monkeypatch.setattr(
        chat,
        "session_append",
        lambda role, content, session_name: calls["saved"].append((role, content)),
    )
    monkeypatch.setattr(
        chat,
        "log_event",
        lambda event, **fields: calls["logged"].append((event, fields)),
    )
    return calls


def sent_history(payload) -> list[str]:
    return [
        message["content"]
        for message in payload["messages"]
        if message["role"] in {"user", "assistant"}
    ][:-1]


def test_auto_leaves_out_unrelated_history_but_saves_the_turn(fake_chat):
    question = "What is the difference between snowflake and star data archetecture?"

    chat.chat_answer_get(question, session_name="default", history="auto")

    assert sent_history(fake_chat["payloads"][0]) == []
    assert fake_chat["saved"] == [("user", question), ("assistant", "answer")]
    event, fields = fake_chat["logged"][0]
    assert event == "chat.history"
    assert (fields["event_outcome"], fields["reason"]) == ("excluded", "new_topic")


def test_auto_keeps_history_for_follow_ups(fake_chat):
    chat.chat_answer_get("and which one saves more interest?", session_name="default", history="auto")

    assert len(sent_history(fake_chat["payloads"][0])) == len(DEBT_HISTORY)
    assert fake_chat["logged"][0][1]["event_outcome"] == "included"


def test_include_is_the_default_and_keeps_all_history(fake_chat):
    chat.chat_answer_get("what is sqlite?", session_name="default")

    assert len(sent_history(fake_chat["payloads"][0])) == len(DEBT_HISTORY)
    assert fake_chat["logged"] == []


def test_exclude_never_shows_history(fake_chat):
    chat.chat_answer_get("and which one?", session_name="default", history="exclude")

    assert sent_history(fake_chat["payloads"][0]) == []
    assert len(fake_chat["saved"]) == 2


def test_unknown_history_mode_is_rejected(fake_chat):
    with pytest.raises(ValueError, match="history"):
        chat.chat_answer_get("q", history="sometimes")


def test_chat_cli_passes_history_option(monkeypatch):
    from local_ai import cli

    seen = {}

    def fake_chat_answer_get(user_prompt, **kwargs):
        seen.update(kwargs)
        return "answer"

    monkeypatch.setattr(cli, "chat_answer_get", fake_chat_answer_get)
    monkeypatch.setattr(cli, "log_event", lambda *a, **k: None, raising=False)
    monkeypatch.setattr("sys.argv", ["local-ai", "chat", "what is sqlite?", "--history", "auto"])

    cli.main()

    assert seen["history"] == "auto"


def test_chat_cli_passes_model_option(monkeypatch):
    from local_ai import cli

    seen = {}

    def fake_chat_answer_get(user_prompt, **kwargs):
        seen.update(kwargs)
        return "answer"

    monkeypatch.setattr(cli, "chat_answer_get", fake_chat_answer_get)
    monkeypatch.setattr("sys.argv", ["local-ai", "chat", "q", "--model", "qwen3:4b"])

    cli.main()

    assert seen["model_name"] == "qwen3:4b"
