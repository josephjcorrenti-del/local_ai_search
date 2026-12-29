from __future__ import annotations

import subprocess

from local_ai_search.adapters.subprocesses import run_external_command


def session_name_validate(name: str) -> str:
    """Return the trimmed session name, or raise ValueError if it is unsafe.

    Session validation is owned by local_ai (Session lifecycle ownership).
    """
    from local_ai.memory import session_name_validate as validate

    return validate(name)


def run_status() -> int:
    return run_external_command(["local-ai", "status"])


def run_doctor() -> int:
    return run_external_command(["local-ai", "doctor"])


def ask(
    prompt: str,
    *,
    session_name: str | None = None,
    user_content: str | None = None,
) -> str:
    command = ["local-ai", "prompt", prompt]

    if session_name is not None:
        command.extend(["--session", session_name])

    if user_content is not None:
        command.extend(["--user-content", user_content])

    result = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or "local-ai prompt failed"
        )

    return result.stdout.strip()


def chat(
    user_prompt: str,
    *,
    session_name: str | None = None,
    orchestrator_context: str | None = None,
    citation_ranks: tuple[int, ...] | None = None,
    history: str | None = None,
    model: str | None = None,
    seed: int | None = None,
    saved_prompt: str | None = None,
) -> str:
    command = ["local-ai", "chat", user_prompt]

    if saved_prompt is not None:
        command.extend(["--saved-prompt", saved_prompt])

    if seed is not None:
        command.extend(["--seed", str(seed)])

    if history is not None:
        command.extend(["--history", history])

    if model is not None:
        command.extend(["--model", model])

    if session_name is not None:
        command.extend(["--session", session_name])

    if orchestrator_context is not None:
        command.extend(
            [
                "--orchestrator-context",
                orchestrator_context,
            ]
        )

    if citation_ranks is not None:
        # An empty value is meaningful: no references are allowed.
        command.extend(
            [
                "--citation-ranks",
                ",".join(str(rank) for rank in citation_ranks),
            ]
        )

    result = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or "local-ai chat failed"
        )

    return result.stdout.strip()


def spelling_choose(
    question: str,
    words: list[tuple[str, list[str]]],
) -> list[str]:
    """Ask local-ai which spelling the writer meant for each word."""
    import json

    result = subprocess.run(
        ["local-ai", "spell", question, "--words", json.dumps(words)],
        check=False,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai spell failed")

    try:
        chosen = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai spell returned invalid JSON: {exc}") from exc

    if not isinstance(chosen, list) or not all(isinstance(item, str) for item in chosen):
        raise RuntimeError("local-ai spell returned an unexpected answer")

    return chosen


def search_plan(question: str) -> list[str]:
    """Ask local-ai for web searches that together answer ``question``."""
    import json

    result = subprocess.run(
        ["local-ai", "plan", question],
        check=False,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai plan failed")

    try:
        searches = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai plan returned invalid JSON: {exc}") from exc

    if not isinstance(searches, list) or not all(isinstance(item, str) for item in searches):
        raise RuntimeError("local-ai plan returned an unexpected answer")

    return searches


def followup_resolve(question: str, session_name: str | None) -> str:
    """Ask local-ai to complete a follow-up question from its session."""
    import json

    command = ["local-ai", "followup", question]

    if session_name is not None:
        command.extend(["--session", session_name])

    result = subprocess.run(command, check=False, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai followup failed")

    try:
        resolved = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai followup returned invalid JSON: {exc}") from exc

    if not isinstance(resolved, str) or not resolved.strip():
        raise RuntimeError("local-ai followup returned an unexpected answer")

    return resolved


def about() -> dict[str, str]:
    """The chat model and runtime local-ai answers with (``local-ai about``)."""
    import json

    result = subprocess.run(
        ["local-ai", "about"],
        check=False,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai about failed")

    try:
        info = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai about returned invalid JSON: {exc}") from exc

    if not isinstance(info, dict) or not isinstance(info.get("chat_model"), str):
        raise RuntimeError("local-ai about returned an unexpected answer")

    return {str(key): str(value) for key, value in info.items()}
