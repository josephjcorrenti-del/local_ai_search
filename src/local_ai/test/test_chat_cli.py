from __future__ import annotations

import json

from local_ai import chat, cli


def test_prompt_answer_get_uses_orchestrator_prompt(
    monkeypatch,
):
    calls = []

    monkeypatch.setattr(
        chat,
        "ollama_ensure_running",
        lambda: calls.append(("ollama_ensure_running",)),
    )

    def fake_ollama_chat(payload, *, task="other"):
        calls.append(("ollama_chat", payload))
        return {
            "message": {
                "content": "plain answer",
            }
        }

    monkeypatch.setattr(chat, "ollama_chat", fake_ollama_chat)

    answer = chat.prompt_answer_get("orchestrator prompt")

    assert answer == "plain answer"
    assert calls == [
        ("ollama_ensure_running",),
        (
            "ollama_chat",
            {
                "model": chat.CONFIG.chat_model_name,
                "stream": False,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a concise local assistant. "
                            "Answer clearly and directly."
                        ),
                    },
                    {
                        "role": "user",
                        "content": "orchestrator prompt",
                    },
                ],
            },
        ),
    ]


def test_prompt_run_prints_returned_answer(
    monkeypatch,
    capsys,
):
    calls = []

    def fake_prompt_answer_get(
        prompt,
        model_name=None,
        *,
        session_name=None,
        user_content=None,
    ):
        calls.append(
            (
                prompt,
                model_name,
                session_name,
                user_content,
            )
        )
        return "plain answer"

    monkeypatch.setattr(
        cli,
        "prompt_answer_get",
        fake_prompt_answer_get,
    )

    result = cli.prompt_run("plain question")

    assert result is None
    assert capsys.readouterr().out == "plain answer\n"
    assert calls == [
        (
            "plain question",
            None,
            None,
            None,
        )
    ]


def test_chat_answer_get_uses_history_and_persists_turn(
    monkeypatch,
):
    calls = []

    monkeypatch.setattr(
        chat,
        "ollama_ensure_running",
        lambda: calls.append(("ollama_ensure_running",)),
    )

    def fake_session_turns_get(session_name):
        calls.append(("session_turns_get", session_name))
        return [
            {
                "role": "user",
                "content": "earlier question",
            },
            {
                "role": "assistant",
                "content": "earlier answer",
            },
        ]

    monkeypatch.setattr(
        chat,
        "session_turns_get",
        fake_session_turns_get,
    )

    def fake_ollama_chat(payload, *, task="other"):
        calls.append(("ollama_chat", payload))
        return {
            "message": {
                "content": "current answer",
            }
        }

    monkeypatch.setattr(chat, "ollama_chat", fake_ollama_chat)

    def fake_session_append(role, content, session_name):
        calls.append(
            (
                "session_append",
                role,
                content,
                session_name,
            )
        )

    monkeypatch.setattr(
        chat,
        "session_append",
        fake_session_append,
    )

    answer = chat.chat_answer_get(
        "current question",
        session_name="test-session",
    )

    assert answer == "current answer"
    assert calls == [
        ("ollama_ensure_running",),
        ("session_turns_get", "test-session"),
        (
            "ollama_chat",
            {
                "model": chat.CONFIG.chat_model_name,
                "stream": False,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a concise local assistant. "
                            "Help with general questions, coding, debugging, "
                            "and technical reasoning. "
                            "Be practical and direct."
                        ),
                    },
                    {
                        "role": "user",
                        "content": "earlier question",
                    },
                    {
                        "role": "assistant",
                        "content": "earlier answer",
                    },
                    {
                        "role": "user",
                        "content": "current question",
                    },
                ],
            },
        ),
        (
            "session_append",
            "user",
            "current question",
            "test-session",
        ),
        (
            "session_append",
            "assistant",
            "current answer",
            "test-session",
        ),
    ]


def test_chat_answer_get_accepts_orchestrator_context(
    monkeypatch,
):
    payloads = []

    monkeypatch.setattr(
        chat,
        "ollama_ensure_running",
        lambda: None,
    )
    monkeypatch.setattr(
        chat,
        "session_turns_get",
        lambda session_name: [
            {
                "role": "user",
                "content": "earlier question",
            },
            {
                "role": "assistant",
                "content": "earlier answer",
            },
        ],
    )

    def fake_ollama_chat(payload, *, task="other"):
        payloads.append(payload)
        return {
            "message": {
                "content": "current answer",
            }
        }

    monkeypatch.setattr(
        chat,
        "ollama_chat",
        fake_ollama_chat,
    )
    monkeypatch.setattr(
        chat,
        "session_append",
        lambda role, content, session_name: None,
    )

    answer = chat.chat_answer_get(
        "current question",
        session_name="test-session",
        orchestrator_context=(
            "Use the supplied evidence when relevant.\n\n"
            "Evidence: SQLite is an embedded database."
        ),
    )

    assert answer == "current answer"
    # The evidence prompt is the only system message, at a low temperature.
    assert payloads[0]["options"] == {"temperature": chat.CONFIG.evidence_temperature}
    assert payloads[0]["messages"] == [
        {
            "role": "system",
            "content": (
                "Use the supplied evidence when relevant.\n\n"
                "Evidence: SQLite is an embedded database."
            ),
        },
        {
            "role": "user",
            "content": "earlier question",
        },
        {
            "role": "assistant",
            "content": "earlier answer",
        },
        {
            "role": "user",
            "content": "current question",
        },
    ]


def test_chat_run_prints_returned_answer(
    monkeypatch,
    capsys,
):
    calls = []

    def fake_chat_answer_get(
        user_prompt,
        session_name=None,
        model_name=None,
        stream=False,
        stream_chunk_handler=None,
        *,
        orchestrator_context=None,
        history="include",
    ):
        calls.append(
            (
                user_prompt,
                session_name,
                model_name,
                stream,
                stream_chunk_handler,
            )
        )
        return "current answer"

    monkeypatch.setattr(
        cli,
        "chat_answer_get",
        fake_chat_answer_get,
    )

    result = cli.chat_run(
        "current question",
        session_name="test-session",
    )

    assert result is None
    assert capsys.readouterr().out == "current answer\n"
    assert calls == [
        (
            "current question",
            "test-session",
            None,
            False,
            None,
        )
    ]


def test_chat_run_streams_chunks_and_prints_final_newline(
    monkeypatch,
    capsys,
):
    calls = []

    def fake_chat_answer_get(
        user_prompt,
        session_name=None,
        model_name=None,
        stream=False,
        stream_chunk_handler=None,
        *,
        orchestrator_context=None,
        history="include",
    ):
        calls.append(
            (
                user_prompt,
                session_name,
                model_name,
                stream,
                stream_chunk_handler,
            )
        )

        stream_chunk_handler("first")
        stream_chunk_handler(" second")

        return "first second"

    monkeypatch.setattr(
        cli,
        "chat_answer_get",
        fake_chat_answer_get,
    )

    result = cli.chat_run(
        "current question",
        session_name="test-session",
        model_name="test-model",
        stream=True,
    )

    assert result is None
    assert capsys.readouterr().out == "first second\n"
    assert len(calls) == 1

    (
        user_prompt,
        session_name,
        model_name,
        stream,
        stream_chunk_handler,
    ) = calls[0]

    assert user_prompt == "current question"
    assert session_name == "test-session"
    assert model_name == "test-model"
    assert stream is True
    assert callable(stream_chunk_handler)


def test_prompt_answer_get_persists_original_user_content(
    monkeypatch,
):
    calls = []

    monkeypatch.setattr(
        chat,
        "ollama_ensure_running",
        lambda: None,
    )
    monkeypatch.setattr(
        chat,
        "ollama_chat",
        lambda payload, **_: {
            "message": {
                "content": "answer text",
            }
        },
    )

    def fake_session_append(role, content, session_name):
        calls.append((role, content, session_name))

    monkeypatch.setattr(
        chat,
        "session_append",
        fake_session_append,
    )

    answer = chat.prompt_answer_get(
        "built prompt",
        session_name="api-test-session",
        user_content="question text",
    )

    assert answer == "answer text"
    assert calls == [
        ("user", "question text", "api-test-session"),
        ("assistant", "answer text", "api-test-session"),
    ]


def test_chat_run_passes_orchestrator_context(
    monkeypatch,
    capsys,
):
    calls = []

    def fake_chat_answer_get(
        user_prompt,
        session_name=None,
        model_name=None,
        stream=False,
        stream_chunk_handler=None,
        *,
        orchestrator_context=None,
        history="include",
    ):
        calls.append(
            (
                user_prompt,
                session_name,
                orchestrator_context,
            )
        )
        return "current answer"

    monkeypatch.setattr(
        cli,
        "chat_answer_get",
        fake_chat_answer_get,
    )

    cli.chat_run(
        "current question",
        session_name="test-session",
        orchestrator_context="evidence context",
    )

    assert capsys.readouterr().out == "current answer\n"
    assert calls == [
        (
            "current question",
            "test-session",
            "evidence context",
        )
    ]


def test_chat_answer_get_removes_invalid_citations_without_a_second_call(
    monkeypatch,
):
    """Regression: the repair call doubled the time and leaked into answers
    ("Here is your revised itinerary with inline references")."""
    payloads = []
    persisted = []

    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(chat, "session_turns_get", lambda session_name: [])
    monkeypatch.setattr(chat, "log_event", lambda *a, **k: None)

    def fake_ollama_chat(payload, *, task="other"):
        payloads.append(payload)
        return {"message": {"content": "SQLite is embedded [1][4]. It is a file [2]."}}

    monkeypatch.setattr(chat, "ollama_chat", fake_ollama_chat)
    monkeypatch.setattr(
        chat,
        "session_append",
        lambda role, content, session_name: persisted.append((role, content)),
    )

    answer = chat.chat_answer_get(
        "What is SQLite?",
        session_name="citation-test",
        orchestrator_context="Sources: [1] SQLite [2] Files",
        citation_ranks=(1, 2),
    )

    assert answer == "SQLite is embedded [1]. It is a file [2]."
    assert len(payloads) == 1
    assert persisted[-1] == ("assistant", answer)


def test_chat_answer_get_removes_every_citation_without_evidence(monkeypatch):
    """Regression: with no evidence, the CK3 answer cited [1]."""
    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(chat, "session_turns_get", lambda session_name: [])
    monkeypatch.setattr(chat, "session_append", lambda *a: None)
    monkeypatch.setattr(chat, "log_event", lambda *a, **k: None)
    monkeypatch.setattr(
        chat, "ollama_chat",
        lambda payload, **_: {"message": {"content": "CK3 is a medieval game [1].\nIt ends in 1453 [2]"}},
    )

    answer = chat.chat_answer_get("q", orchestrator_context="no sources", citation_ranks=())

    assert answer == "CK3 is a medieval game.\nIt ends in 1453"


def test_chat_answer_get_leaves_answers_alone_without_citation_ranks(monkeypatch):
    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(chat, "session_turns_get", lambda session_name: [])
    monkeypatch.setattr(chat, "session_append", lambda *a: None)
    monkeypatch.setattr(chat, "ollama_chat", lambda payload, **_: {"message": {"content": "arr[1] = 2"}})

    assert chat.chat_answer_get("q") == "arr[1] = 2"




def test_citations_clean_leaves_code_alone():
    from local_ai.citations import citations_clean

    answer = (
        "Index the list [1][7].\n"
        "```python\nitems = [0]\nprint(items[0], data[7])\n```\n"
        "Use `x[9]` here, and arr[5] stays [2]."
    )

    assert citations_clean(answer, (1, 2)) == (
        "Index the list [1].\n"
        "```python\nitems = [0]\nprint(items[0], data[7])\n```\n"
        "Use `x[9]` here, and arr[5] stays [2]."
    )


def test_chat_answer_get_sends_a_fixed_seed(monkeypatch) -> None:
    payloads = []

    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(chat, "session_turns_get", lambda session_name: [])
    monkeypatch.setattr(chat, "session_append", lambda role, content, session_name: None)
    monkeypatch.setattr(
        chat,
        "ollama_chat",
        lambda payload, **_: payloads.append(payload) or {"message": {"content": "a"}},
    )

    chat.chat_answer_get("q", orchestrator_context="Evidence: x", seed=2)
    chat.chat_answer_get("q", seed=1)
    chat.chat_answer_get("q")

    # Seeded requests also fix the split between graphics card and processor.
    layers = chat.CONFIG.seeded_gpu_layers
    assert layers is not None
    assert payloads[0]["options"] == {
        "temperature": chat.CONFIG.evidence_temperature, "seed": 2, "num_gpu": layers,
    }
    assert payloads[1]["options"] == {"seed": 1, "num_gpu": layers}
    assert "options" not in payloads[2]


def test_drafts_come_first_and_the_answer_is_the_checked_one(monkeypatch, capsys) -> None:
    saved = []
    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(chat, "ollama_chat_stream", lambda payload, task: iter(["Nixon [1]", "[9]."]))
    monkeypatch.setattr(chat, "session_append", lambda role, text, session: saved.append(text))

    cli.chat_run("q", citation_ranks=(1,), orchestrator_context="sources", history="exclude", drafts=True)

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines == [{"draft": "Nixon [1]"}, {"draft": "[9]."}, {"answer": "Nixon [1]."}]
    assert saved == ["q", "Nixon [1]."]
