"""What a question is doing now, and stopping it.

The web page gives each question an id. With it, the page can ask what the
question is doing (``wait_change``) and stop it (``cancel``).

* A call to the model is ended at once; Ollama stops writing when its caller
  is gone (checked 2026-12-29), so the next question does not wait for it.
* What the model has written so far is kept as a draft, for the page to show.
* A search is left to finish on its own, but no longer waited for: it may be
  paid already, and what it finds is saved and counted as always.
* An answer that is already being saved is not stopped (local_ai/chat.py).

Without an id (the command line, the evaluation) nothing here has an effect.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
import subprocess
import threading
import time
from typing import Any


class QuestionCancelled(BaseException):
    """The user stopped the question.

    Not an Exception: the code between here and the API answers without a
    part that failed, and must not do so for a stopped question.
    """


class QuestionRun:
    def __init__(self) -> None:
        self.changed = threading.Condition()
        self.stage: str | None = None
        self.sources = 0
        # What the model has written of the answer so far; not checked yet.
        self.draft = ""
        self.cancelled = False
        # The model's answer is in the session: too late to stop.
        self.saved = False
        self.process: subprocess.Popen[str] | None = None

    def check(self) -> None:
        if self.cancelled and not self.saved:
            raise QuestionCancelled

    def stage_set(self, stage: str, sources: int = 0) -> None:
        with self.changed:
            self.stage, self.sources, self.draft = stage, sources, ""
            self.changed.notify_all()

    def draft_add(self, text: str) -> None:
        with self.changed:
            self.draft += text
            self.changed.notify_all()

    def cancel(self) -> None:
        with self.changed:
            self.cancelled = True

            if self.process is not None:
                self.process.terminate()

            self.changed.notify_all()

    def wait_change(self, after: str | None, drafted: int | None, timeout: float) -> None:
        """Return when the stage is no longer ``after``, or after ``timeout`` seconds.

        With ``drafted`` also when the draft is longer than that.
        """
        with self.changed:
            self.changed.wait_for(
                lambda: self.stage != after
                or (drafted is not None and len(self.draft) > drafted),
                timeout,
            )

    def model_call(
        self,
        command: list[str],
        *,
        saves: bool,
        on_line: Callable[[str], None] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run a command that is ended when the question is stopped.

        ``on_line`` gets each line of its output as it is printed.
        """
        with self.changed:
            self.check()
            process = self.process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )

        try:
            stdout, stderr = (
                process.communicate() if on_line is None else _lines_read(process, on_line)
            )
        finally:
            with self.changed:
                self.process = None

        with self.changed:
            if saves and process.returncode == 0:
                self.saved = True

            self.check()

        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)

    def search_call(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        """Run a command to its end, but stop waiting when the question is stopped."""
        done: list[Any] = []

        def run() -> None:
            try:
                result: Any = _run(command)
            except Exception as exc:  # noqa: BLE001 - raised below, where it is awaited
                result = exc

            with self.changed:
                done.append(result)
                self.changed.notify_all()

        with self.changed:
            self.check()
            threading.Thread(target=run, daemon=True).start()
            self.changed.wait_for(lambda: done or (self.cancelled and not self.saved))
            self.check()

        if isinstance(done[0], Exception):
            raise done[0]

        return done[0]


_CURRENT: ContextVar[QuestionRun | None] = ContextVar("question_run", default=None)
_RUNS: dict[str, QuestionRun] = {}
_LOCK = threading.Lock()


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def _lines_read(process: subprocess.Popen[str], on_line: Callable[[str], None]) -> tuple[str, str]:
    """Like ``communicate``, with each line handed on at once."""
    errors: list[str] = []
    assert process.stdout is not None and process.stderr is not None
    # At the same time: a program whose errors nobody reads can get stuck.
    reader = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
    reader.start()
    lines = []

    with process.stdout, process.stderr:
        for line in process.stdout:
            lines.append(line)
            on_line(line)

        reader.join()

    process.wait()
    return "".join(lines), "".join(errors)


@contextmanager
def question_run(query_id: str | None) -> Iterator[None]:
    """Make the question known under its id while it is answered."""
    if query_id is None:
        yield
        return

    run = QuestionRun()

    with _LOCK:
        _RUNS[query_id] = run

    token = _CURRENT.set(run)

    try:
        yield
    finally:
        _CURRENT.reset(token)

        with _LOCK:
            if _RUNS.get(query_id) is run:
                del _RUNS[query_id]

        run.stage_set("done")


def _found(query_id: str, timeout: float = 1.0) -> QuestionRun | None:
    """The run; one that was sent a moment ago may still have to start."""
    until = time.monotonic() + timeout

    while True:
        with _LOCK:
            run = _RUNS.get(query_id)

        if run is not None or time.monotonic() >= until:
            return run

        time.sleep(0.05)


def cancel(query_id: str) -> bool:
    """Stop a question. False when it is not running (any more)."""
    run = _found(query_id)

    if run is None:
        return False

    run.cancel()
    return True


def progress(
    query_id: str,
    *,
    after: str | None = None,
    drafted: int | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """The question's stage, once it is another one than ``after``.

    ``drafted`` is how much of the draft the page has: more of it counts too.
    """
    run = _found(query_id)

    if run is None:
        return {"stage": "done", "sources": 0, "draft": ""}

    run.wait_change(after, drafted, timeout)

    with run.changed:
        return {"stage": run.stage, "sources": run.sources, "draft": run.draft}


def check() -> None:
    """Raise QuestionCancelled when the current question was stopped."""
    run = _CURRENT.get()

    if run is not None:
        run.check()


def stage(name: str, *, sources: int = 0) -> None:
    """Say what the current question is doing now."""
    run = _CURRENT.get()

    if run is not None:
        run.check()
        run.stage_set(name, sources)


def watched() -> bool:
    """True when a page can show what the current question is doing."""
    return _CURRENT.get() is not None


def draft_add(text: str) -> None:
    """Add to what the model has written of the current answer."""
    run = _CURRENT.get()

    if run is not None:
        run.draft_add(text)


def model_call(
    command: list[str],
    *,
    saves: bool = False,
    on_line: Callable[[str], None] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a local-ai command; ``saves`` when it saves an answer in the session."""
    run = _CURRENT.get()

    if run is None:
        return _run(command)

    return run.model_call(command, saves=saves, on_line=on_line)


def search_call(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a local-search command."""
    run = _CURRENT.get()
    return _run(command) if run is None else run.search_call(command)
