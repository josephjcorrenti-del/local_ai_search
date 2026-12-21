def test_shell_routes_explicit_command(monkeypatch):
    from local_ai import cli
    from local_ai import shell

    called = {}

    def fake_handler(args):
        called["command"] = args.command
        called["workspace"] = args.workspace
        called["session"] = args.session

    handlers = dict(cli.COMMAND_HANDLERS)
    handlers["workspace-add-session"] = fake_handler

    shell.shell_line_run(
        "workspace-add-session test-ws default",
        {"session": "default", "model": "test-model"},
        parser_build=cli.parser_build,
        command_handlers=handlers,
        chat_run=lambda *a, **k: None,
    )

    assert called["command"] == "workspace-add-session"
    assert called["workspace"] == "test-ws"
    assert called["session"] == "default"


def test_shell_session_switch_rejects_unsafe_name(monkeypatch, capsys):
    from local_ai import cli
    from local_ai import shell

    state = {"session": "default", "model": "test-model"}

    shell.shell_line_run(
        "session ../escape",
        state,
        parser_build=cli.parser_build,
        command_handlers=dict(cli.COMMAND_HANDLERS),
        chat_run=lambda *a, **k: None,
    )

    assert state["session"] == "default"
    assert "invalid session name" in capsys.readouterr().err


def test_shell_session_switch_accepts_name_with_spaces(monkeypatch):
    from local_ai import cli
    from local_ai import shell

    monkeypatch.setattr(shell, "_workspace_session_link_if_active", lambda state: None)
    state = {"session": "default", "model": "test-model"}

    shell.shell_line_run(
        "session  c for loop ",
        state,
        parser_build=cli.parser_build,
        command_handlers=dict(cli.COMMAND_HANDLERS),
        chat_run=lambda *a, **k: None,
    )

    assert state["session"] == "c for loop"
