from __future__ import annotations

import json
import subprocess

from local_ai_search import question_run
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

    result = question_run.model_call(command)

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
    drafts: bool = True,
) -> str:
    """Ask the chat model; the answer is saved in the session.

    While it writes, a page that follows the question sees the draft, unless
    ``drafts`` is off: for an answer that must be checked before it is read.
    """
    command = ["local-ai", "chat", user_prompt]
    drafts = drafts and question_run.watched()

    if drafts:
        command.append("--drafts")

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

    answers: list[str] = []

    def line_read(line: str) -> None:
        try:
            item = json.loads(line)
        except ValueError:
            return  # a message of the program itself

        if isinstance(item, dict):
            question_run.draft_add(str(item.get("draft") or ""))

            if "answer" in item:
                answers.append(str(item["answer"]))

    result = question_run.model_call(command, saves=True, **({"on_line": line_read} if drafts else {}))

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or "local-ai chat failed"
        )

    if drafts:
        if not answers:
            raise RuntimeError("local-ai chat returned no answer")

        return answers[-1].strip()

    return result.stdout.strip()


def spelling_choose(
    question: str,
    words: list[tuple[str, list[str]]],
) -> list[str]:
    """Ask local-ai which spelling the writer meant for each word."""
    result = question_run.model_call(["local-ai", "spell", question, "--words", json.dumps(words)])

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
    result = question_run.model_call(["local-ai", "plan", question])

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai plan failed")

    try:
        searches = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai plan returned invalid JSON: {exc}") from exc

    if not isinstance(searches, list) or not all(isinstance(item, str) for item in searches):
        raise RuntimeError("local-ai plan returned an unexpected answer")

    return searches


def yes_no_decide(
    question: str, sentences: list[tuple[str, str]], model: str | None = None
) -> tuple[str, int] | None:
    """("yes" or "no", index of the sentence that shows it), or None when they do not tell."""
    command = ["local-ai", "yes-no", question, "--sentences", json.dumps(sentences)]

    if model is not None:
        command.extend(["--model", model])

    result = question_run.model_call(command)

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai yes-no failed")

    try:
        decided = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai yes-no returned invalid JSON: {exc}") from exc

    if decided is None:
        return None

    try:
        answer, index = decided["answer"], decided["sentence"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError("local-ai yes-no returned an unexpected answer") from exc

    if answer not in ("yes", "no") or not isinstance(index, int) or not 0 <= index < len(sentences):
        raise RuntimeError("local-ai yes-no returned an unexpected answer")

    return answer, index


def followup_resolve(question: str, session_name: str | None) -> str:
    """Ask local-ai to complete a follow-up question from its session."""
    command = ["local-ai", "followup", question]

    if session_name is not None:
        command.extend(["--session", session_name])

    result = question_run.model_call(command)

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai followup failed")

    try:
        resolved = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai followup returned invalid JSON: {exc}") from exc

    if not isinstance(resolved, str) or not resolved.strip():
        raise RuntimeError("local-ai followup returned an unexpected answer")

    return resolved


def model_load() -> None:
    """Have local-ai load the chat model. Not part of a question: nothing stops it."""
    result = subprocess.run(["local-ai", "load"], check=False, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai load failed")


def about() -> dict[str, str]:
    """The chat model and runtime local-ai answers with (``local-ai about``)."""
    result = question_run.model_call(["local-ai", "about"])

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "local-ai about failed")

    try:
        info = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"local-ai about returned invalid JSON: {exc}") from exc

    if not isinstance(info, dict) or not isinstance(info.get("chat_model"), str):
        raise RuntimeError("local-ai about returned an unexpected answer")

    return {str(key): str(value) for key, value in info.items()}
