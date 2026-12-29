from local_ai_search.config import EVIDENCE_MAX_CHARS
from local_ai_search.cli import main


def test_status_command(capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["local-ai-search", "status", "--self"])

    result = main()
    output = capsys.readouterr().out

    assert result == 0
    assert "local_ai_search status" in output
    assert "data_root:" in output
    assert "evidence_dir:" in output


def test_config_show_command(capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["local-ai-search", "config-show"])

    result = main()
    output = capsys.readouterr().out

    assert result == 0
    assert "local_ai_search config" in output
    assert "search_provider: local_search" in output
    assert "- local_search" in output
    assert "- duckduckgo" in output


def test_doctor_command(capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["local-ai-search", "doctor", "--self"])

    result = main()
    output = capsys.readouterr().out

    assert result == 0
    assert "local_ai_search doctor" in output
    assert "data_root writable" in output
    assert "config loaded" in output
    assert "search_provider valid: local_search" in output
    assert "doctor passed" in output

def test_inspect_evidence_json_command(capsys, monkeypatch, tmp_path):
    from local_ai_search import cli

    artifact = tmp_path / "artifact.json"
    artifact.write_text("{}", encoding="utf-8")

    evidence = {
        "retrieval_version": 1,
        "artifact_type": "web_search_results",
        "query": "test query",
        "provider": "local_search",
        "fetched_at": "2026-06-07T00:00:00+00:00",
        "results": [],
    }

    def fake_load_evidence(path, *, limit, max_chars):
        assert path == artifact
        assert limit == 5
        assert max_chars == 4000
        return evidence

    monkeypatch.setattr(cli, "load_evidence_from_local_search", fake_load_evidence)

    parser = cli.build_parser()
    args = parser.parse_args(["inspect-evidence", str(artifact), "--json"])

    assert args.func(args) == 0

    output = capsys.readouterr().out
    assert '"retrieval_version": 1' in output
    assert '"provider": "local_search"' in output
    assert "[*] local_ai_search evidence" not in output


def test_inspect_evidence_given_a_question_explains_instead_of_crashing(capsys, monkeypatch):
    from local_ai_search import cli

    def fake_load_evidence(path, *, limit, max_chars):
        raise AssertionError("a question must not reach local-search as a path")

    monkeypatch.setattr(cli, "load_evidence_from_local_search", fake_load_evidence)

    parser = cli.build_parser()
    args = parser.parse_args(["inspect-evidence", "Tell me about the uss enterprise"])

    assert args.func(args) == 1
    output = capsys.readouterr().out
    assert "not an evidence artifact file" in output
    assert "trace QUESTION" in output


def test_status_self_skips_ecosystem(capsys, monkeypatch):
    from local_ai_search import cli
    from local_ai_search.adapters import local_ai, local_search

    calls = []

    def fake_search_status():
        calls.append("local-search-status")
        return 0

    def fake_ai_status():
        calls.append("local-ai-status")
        return 0

    monkeypatch.setattr(local_search, "run_status", fake_search_status)
    monkeypatch.setattr(local_ai, "run_status", fake_ai_status)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "status", "--self"])

    assert cli.main() == 0
    assert calls == []


def test_status_default_checks_ecosystem(capsys, monkeypatch):
    from local_ai_search import cli
    from local_ai_search.adapters import local_ai, local_search

    calls = []

    def fake_search_status():
        calls.append("local-search-status")
        return 0

    def fake_ai_status():
        calls.append("local-ai-status")
        return 0

    monkeypatch.setattr(local_search, "run_status", fake_search_status)
    monkeypatch.setattr(local_ai, "run_status", fake_ai_status)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "status"])

    assert cli.main() == 0

    assert calls == [
        "local-search-status",
        "local-ai-status",
    ]


def test_doctor_self_skips_ecosystem(capsys, monkeypatch):
    from local_ai_search import cli

    calls = []

    def fake_external(command):
        calls.append(command)
        return 0

    monkeypatch.setattr(cli, "_external_command_run", fake_external)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "doctor", "--self"])

    assert cli.main() == 0
    assert calls == []


def test_doctor_default_checks_ecosystem(capsys, monkeypatch):
    from local_ai_search import cli
    from local_ai_search.adapters import local_ai, local_search

    calls = []

    def fake_search_doctor():
        calls.append("local-search-doctor")
        return 0

    def fake_ai_doctor():
        calls.append("local-ai-doctor")
        return 0

    monkeypatch.setattr(local_search, "run_doctor", fake_search_doctor)
    monkeypatch.setattr(local_ai, "run_doctor", fake_ai_doctor)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "doctor"])

    assert cli.main() == 0

    assert calls == [
        "local-search-doctor",
        "local-ai-doctor",
    ]

import pytest
from local_ai_search import cli


def test_top_level_help(capsys, monkeypatch):
    from local_ai_search import cli

    monkeypatch.setattr("sys.argv", ["local-ai-search", "--help"])

    assert cli.main() == 0

    output = capsys.readouterr().out
    assert "status" in output


@pytest.mark.parametrize(
    "argv, expected",
    [
        (["local-ai-search", "status", "--help"], "--self"),
        (["local-ai-search", "doctor", "--help"], "--self"),
        (["local-ai-search", "config-show", "--help"], "config-show"),
        (["local-ai-search", "inspect-evidence", "--help"], "--json"),
    ],
)


def test_subcommand_help(capsys, monkeypatch, argv, expected):
    from local_ai_search import cli

    monkeypatch.setattr("sys.argv", argv)

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 0

    output = capsys.readouterr().out
    assert expected in output

def test_top_level_query_ai_only(monkeypatch, capsys):
    from local_ai_search import cli
    from local_ai_search.adapters import local_ai

    calls = []

    def fake_chat(prompt, *, session_name=None):
        calls.append((prompt, session_name))
        return "answer text"

    monkeypatch.setattr(local_ai, "chat", fake_chat)
    monkeypatch.setattr(
        "sys.argv",
        [
            "local-ai-search",
            "what is sqlite?",
            "--ai-only",
            "--session",
            "api-test",
        ],
    )

    assert cli.main() == 0
    assert calls == [("what is sqlite?", "api-test")]
    assert "answer text" in capsys.readouterr().out


def test_top_level_query_web_only(monkeypatch):
    from local_ai_search import cli
    from local_ai_search.adapters import local_search

    calls = []

    def fake_search(query):
        calls.append(query)
        return 0

    monkeypatch.setattr(local_search, "search", fake_search)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "jumping insects", "--web-only"])

    assert cli.main() == 0
    assert calls == ["jumping insects"]


def test_top_level_query_uses_fresh_cache_then_prompt_builder(monkeypatch, capsys):
    from pathlib import Path

    from local_ai_search import cli

    calls = []

    evidence = {
        "retrieval_version": 1,
        "artifact_type": "web_search_results",
        "query": "what is sqlite?",
        "provider": "local_search",
        "fetched_at": "2026-06-24T00:00:00+00:00",
        "results": [
            {
                "rank": 1,
                "title": "SQLite",
                "url": "https://sqlite.org/",
                "snippet": "SQLite is an embedded SQL database engine.",
            }
        ],
    }

    def fake_latest_fresh(query, *, max_age_seconds):
        calls.append(("latest_fresh", query, max_age_seconds))
        return Path("/tmp/search_what_is_sqlite.json")

    def fake_load(path, *, limit, max_chars):
        calls.append(("load", str(path), limit, max_chars))
        return evidence

    def fake_run_query(query, loaded_evidence, session_name=None, pictures=False):
        calls.append(
            ("run_query", query, loaded_evidence, session_name)
        )
        return "answer text"

    from local_ai_search import evidence as evidence_module

    monkeypatch.setattr("local_ai_search.evidence.MIN_SAVED_RESULTS", 1)
    monkeypatch.setattr(
        evidence_module,
        "latest_fresh_web_artifact_for_query",
        fake_latest_fresh,
    )
    monkeypatch.setattr(evidence_module, "load_evidence_from_local_search", fake_load)
    monkeypatch.setattr(cli.prompt_builder, "run_query", fake_run_query)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "what is sqlite?"])

    assert cli.main() == 0

    assert calls == [
        ("latest_fresh", "what is sqlite?", 86400),
        ("load", "/tmp/search_what_is_sqlite.json", 5, EVIDENCE_MAX_CHARS),
        ("run_query", "what is sqlite?", evidence, None),
    ]

    assert "answer text" in capsys.readouterr().out


def test_serve_command(monkeypatch):
    from local_ai_search import cli

    calls = []

    def fake_run(app, *, host, port):
        calls.append((host, port))

    monkeypatch.setattr("uvicorn.run", fake_run)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "serve"])

    assert cli.main() == 0
    assert calls == [("127.0.0.1", 8765)]


def test_serve_command_host_and_port_override_warns_off_loopback(
    monkeypatch,
    capsys,
):
    from local_ai_search import cli

    calls = []

    def fake_run(app, *, host, port):
        calls.append((host, port))

    monkeypatch.setattr("uvicorn.run", fake_run)
    monkeypatch.setattr(
        "sys.argv",
        ["local-ai-search", "serve", "--host", "0.0.0.0", "--port", "9000"],
    )

    assert cli.main() == 0
    assert calls == [("0.0.0.0", 9000)]
    assert "no login" in capsys.readouterr().err


def test_serve_command_loopback_does_not_warn(monkeypatch, capsys):
    from local_ai_search import cli

    monkeypatch.setattr("uvicorn.run", lambda app, *, host, port: None)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "serve"])

    assert cli.main() == 0
    assert "no login" not in capsys.readouterr().err


def test_query_rejects_unsafe_session_name(monkeypatch, capsys):
    from local_ai_search import cli

    calls = []
    monkeypatch.setattr(
        cli,
        "decide_intent",
        lambda *args, **kwargs: calls.append("decide_intent"),
    )
    monkeypatch.setattr(
        cli.local_ai,
        "chat",
        lambda *args, **kwargs: calls.append("chat"),
    )
    monkeypatch.setattr(
        "sys.argv",
        ["local-ai-search", "hello", "--ai-only", "--session", "../escape"],
    )

    assert cli.main() == 2
    assert calls == []
    assert "invalid session name" in capsys.readouterr().out


def test_top_level_session_followup_skips_retrieval(monkeypatch, capsys):
    from local_ai_search import cli
    from local_ai_search.adapters import local_search

    calls = []

    def fake_search(query):
        calls.append(("search", query))
        return 0

    def fake_run_query(query, evidence, session_name=None, pictures=False):
        calls.append(("run_query", query, evidence, session_name))
        return "SQLite"

    monkeypatch.setattr(local_search, "search", fake_search)
    monkeypatch.setattr(cli.prompt_builder, "run_query", fake_run_query)
    monkeypatch.setattr(
        "sys.argv",
        [
            "local-ai-search",
            "--session",
            "api-test",
            "what database did I just tell you I liked?",
        ],
    )

    monkeypatch.setattr(
        cli,
        "build_session_evidence",
        lambda session_name: {
            "retrieval_version": 1,
            "artifact_type": "session_context",
            "provider": "local_ai",
            "query": None,
            "session": session_name,
            "results": [
                {
                    "rank": 1,
                    "title": "Session user",
                    "url": "",
                    "snippet": "My favorite database is SQLite.",
                    "source_type": "session",
                }
            ],
        },
    )

    from local_ai_search.intent_gate import IntentDecision

    monkeypatch.setattr(
        cli,
        "decide_intent",
        lambda query, mode, session_name=None: IntentDecision(
            route="model_only",
            reason="test session context",
        ),
    )

    assert cli.main() == 0

    assert len(calls) == 1

    call_name, query, evidence, session_name = calls[0]

    assert call_name == "run_query"
    assert query == "what database did I just tell you I liked?"
    assert session_name == "api-test"
    assert evidence["artifact_type"] == "session_context"
    assert evidence["provider"] == "local_ai"

    captured = capsys.readouterr()
    assert "SQLite" in captured.out


def test_top_level_conversation_followup_without_context_returns_message(monkeypatch, capsys):
    from local_ai_search import cli
    from local_ai_search.adapters import local_search

    calls = []

    monkeypatch.setattr(
        local_search,
        "search",
        lambda query: calls.append(("search", query)) or 0,
    )
    monkeypatch.setattr(
        cli.prompt_builder,
        "run_query",
        lambda query, evidence, session_name=None, pictures=False: calls.append(("run_query", query)) or "answer",
    )
    monkeypatch.setattr(
        "sys.argv",
        ["local-ai-search", "what database did I just tell you I liked?"],
    )

    assert cli.main() == 0
    assert calls == []

    captured = capsys.readouterr()
    assert "don't have enough conversation context" in captured.out


def test_top_level_query_ai_only_uses_canonical_default_session(
    monkeypatch,
    capsys,
):
    from local_ai_search import cli
    from local_ai_search.adapters import local_ai

    calls = []

    def fake_chat(prompt, *, session_name=None):
        calls.append((prompt, session_name))
        return "answer text"

    monkeypatch.setattr(local_ai, "chat", fake_chat)
    monkeypatch.setattr(
        "sys.argv",
        [
            "local-ai-search",
            "what is sqlite?",
            "--ai-only",
        ],
    )

    assert cli.main() == 0
    assert calls == [("what is sqlite?", None)]
    assert "answer text" in capsys.readouterr().out

def test_sub_searches_are_listed_before_the_answer():
    from local_ai_search import cli

    assert cli.sub_search_lines({}) == []
    assert cli.sub_search_lines(
        {
            "sub_searches": [
                {"search": "Windows 11 adoption rate", "result_count": 1},
                {"search": "Windows 10 users upgrading to Windows 11", "result_count": 0},
            ]
        }
    ) == [
        "too few sources; also searched for:",
        '  "Windows 11 adoption rate": 1 source',
        '  "Windows 10 users upgrading to Windows 11": 0 sources',
    ]


def test_question_about_the_assistant_is_answered_without_search(capsys, monkeypatch):
    from local_ai_search import cli, evidence

    monkeypatch.setattr("sys.argv", ["local-ai-search", "What ai model are you running?"])
    monkeypatch.setattr(
        "local_ai_search.adapters.local_ai.about",
        lambda: {"chat_model": "qwen2.5:3b", "runtime": "Ollama"},
    )

    def no_search(*args, **kwargs):
        raise AssertionError("searched")

    monkeypatch.setattr(cli, "resolve_evidence", no_search)
    monkeypatch.setattr(evidence, "resolve_evidence", no_search)

    assert cli.main() == 0
    assert "qwen2.5:3b" in capsys.readouterr().out
