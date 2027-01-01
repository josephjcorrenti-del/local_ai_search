from __future__ import annotations

"""
local_ai/runtime.py

Runtime integration layer for local AI stack (Ollama + helper scripts).

Responsibilities:
- Provide thin wrappers around Ollama HTTP API (GET/POST)
- Ensure Ollama is running before requests (startup + health checks)
- Validate model availability before use
- Execute external helper scripts for AI stack control
- Emit runtime-level logging for traceability (requests, startup, model checks)

Design notes:
- HTTP calls are intentionally simple (urllib, no external client)
- Health checks are performed via /api/version and may be repeated for clarity
- Startup is explicit:
  - if Ollama is not healthy, attempt to start local AI stack
  - retry for a short bounded window before failing
- Model availability is enforced explicitly (no auto-pull)
- Logging captures:
  - request intent (chat/generate)
  - HTTP calls
  - startup and health transitions
  - model validation outcomes
- Prompt/response content is never logged
"""

import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from local_ai.config import CONFIG
from local_ai.log import log_event
from local_ai.output import info, ok
from local_ai.paths import paths_get


def _elapsed_ms_get(start_ts: float) -> int:
    """Return elapsed time in whole milliseconds."""
    return int((time.perf_counter() - start_ts) * 1000)


def _ollama_get(path: str) -> dict[str, Any]:
    """Perform a GET request to the Ollama API and return parsed JSON."""
    url = f"{CONFIG.ollama_base_url}{path}"
    req = urllib.request.Request(url, method="GET")

    log_event(
        "ollama.http.get",
        path=path,
        url=url,
    )

    started_at = time.perf_counter()

    try:
        with urllib.request.urlopen(req, timeout=CONFIG.request_timeout_s) as resp:
            result = json.loads(resp.read().decode("utf-8"))

        log_event(
            "ollama.http.get.ready",
            path=path,
            url=url,
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        return result

    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        elapsed_ms = _elapsed_ms_get(started_at)

        log_event(
            "ollama.http.get.error",
            level="ERROR",
            path=path,
            url=url,
            event_outcome="failure",
            error_message=f"HTTP {exc.code}: {body}",
            error_type=type(exc).__name__,
            error=f"HTTP {exc.code}: {body}",
            elapsed_ms=elapsed_ms,
        )
        raise RuntimeError(f"Ollama HTTP error {exc.code}: {body}") from exc

    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        elapsed_ms = _elapsed_ms_get(started_at)

        log_event(
            "ollama.http.get.error",
            level="ERROR",
            path=path,
            url=url,
            event_outcome="failure",
            error_message=str(reason),
            error_type=type(exc).__name__,
            error=f"Connection failed: {reason}",
            elapsed_ms=elapsed_ms,
        )
        raise RuntimeError(
            f"Failed to connect to Ollama at {CONFIG.ollama_base_url}"
        ) from exc


def _ollama_post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Perform a POST request to the Ollama API and return parsed JSON."""
    url = f"{CONFIG.ollama_base_url}{path}"
    model_name = payload.get("model")
    model = model_name if isinstance(model_name, str) else None

    try:
        data = json.dumps(payload).encode("utf-8")
    except (TypeError, ValueError) as exc:
        log_event(
            "ollama.http.post.error",
            level="ERROR",
            path=path,
            url=url,
            model=model,
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            error="Failed to encode POST payload as JSON",
        )
        raise RuntimeError("Failed to encode Ollama request payload as JSON") from exc

    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    log_event(
        "ollama.http.post",
        path=path,
        url=url,
        model=model,
    )

    started_at = time.perf_counter()

    try:
        with urllib.request.urlopen(req, timeout=CONFIG.request_timeout_s) as resp:
            result = json.loads(resp.read().decode("utf-8"))

        log_event(
            "ollama.http.post.ready",
            path=path,
            url=url,
            model=model,
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        return result

    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        elapsed_ms = _elapsed_ms_get(started_at)

        log_event(
            "ollama.http.post.error",
            level="ERROR",
            path=path,
            url=url,
            model=model,
            event_outcome="failure",
            error_message=f"HTTP {exc.code}: {body}",
            error_type=type(exc).__name__,
            error=f"HTTP {exc.code}: {body}",
            elapsed_ms=elapsed_ms,
        )
        raise RuntimeError(f"Ollama HTTP error {exc.code}: {body}") from exc

    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        elapsed_ms = _elapsed_ms_get(started_at)

        log_event(
            "ollama.http.post.error",
            level="ERROR",
            path=path,
            url=url,
            model=model,
            event_outcome="failure",
            error_message=str(reason),
            error_type=type(exc).__name__,
            error=f"Connection failed: {reason}",
            elapsed_ms=elapsed_ms,
        )
        raise RuntimeError(
            f"Failed to connect to Ollama at {CONFIG.ollama_base_url}"
        ) from exc


def ollama_version_get() -> dict[str, Any]:
    """Return Ollama version information."""
    return _ollama_get("/api/version")


def ollama_models_get() -> list[str]:
    """Return a list of available model names from Ollama."""
    result = _ollama_get("/api/tags")
    models = result.get("models", [])

    if not isinstance(models, list):
        return []

    names: list[str] = []
    for model in models:
        if not isinstance(model, dict):
            continue

        name = model.get("name")
        if isinstance(name, str):
            names.append(name)

    return names


# WHY:
# Health is treated as a simple boolean check: any failure to reach Ollama
# is considered "not healthy". This intentionally hides specific errors at
# this layer so callers can make a simple go/no-go decision.
def ollama_models_loaded() -> dict[str, int]:
    """Models in memory now, with their bytes on the graphics card.

    Not logged: the answer evaluation asks every few seconds.
    """
    with urllib.request.urlopen(f"{CONFIG.ollama_base_url}/api/ps", timeout=5) as resp:
        models = json.loads(resp.read().decode("utf-8")).get("models") or []

    return {str(item["name"]): int(item.get("size_vram") or 0) for item in models}


def ollama_is_healthy() -> bool:
    """Return True if Ollama responds to a basic health check."""
    try:
        ollama_version_get()
        return True
    except Exception:
        return False


def ai_stack_start() -> None:
    """Start the local AI stack using the configured helper script."""
    script_path = paths_get().ai_start_script
    started_at = time.perf_counter()

    log_event(
        "ai.stack.start",
        path=str(script_path),
    )

    try:
        subprocess.run(
            [str(script_path)],
            check=True,
            text=True,
        )
        log_event(
            "ai.stack.ready",
            path=str(script_path),
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
    except subprocess.CalledProcessError as exc:
        log_event(
            "ai.stack.error",
            level="ERROR",
            path=str(script_path),
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            error="AI stack start script failed",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        raise


def ai_status_show() -> None:
    """Display the current status of the local AI stack."""
    script_path = paths_get().ai_status_script
    started_at = time.perf_counter()

    log_event(
        "ai.stack.status",
        path=str(script_path),
    )

    try:
        subprocess.run(
            [str(script_path)],
            check=True,
            text=True,
        )
        log_event(
            "ai.stack.status.ready",
            path=str(script_path),
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
    except subprocess.CalledProcessError as exc:
        log_event(
            "ai.stack.status.error",
            level="ERROR",
            path=str(script_path),
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            error="AI status script failed",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        raise


# WHY:
# Commands assume a working local AI runtime. Instead of failing immediately,
# attempt to start the local stack and retry for a short, bounded window.
# This keeps CLI usage smooth while still failing fast if startup does not succeed.
def ollama_ensure_running() -> None:
    """Ensure Ollama is running, starting it if necessary."""
    started_at = time.perf_counter()

    log_event("ollama.ensure_running.check")

    if ollama_is_healthy():
        log_event(
            "ollama.ensure_running.ready",
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        return

    log_event("ollama.ensure_running.start")
    info("Ollama not healthy. Starting AI stack...")
    ai_stack_start()

    for _ in range(20):
        if ollama_is_healthy():
            log_event(
                "ollama.ensure_running.ready",
                event_outcome="success",
                elapsed_ms=_elapsed_ms_get(started_at),
            )
            ok("Ollama is healthy")
            return
        time.sleep(1)

    log_event(
        "ollama.ensure_running.timeout",
        level="ERROR",
        event_outcome="failure",
        error_message="Ollama did not become healthy after startup",
        error_type="RuntimeError",
        error="Ollama did not become healthy after startup",
        elapsed_ms=_elapsed_ms_get(started_at),
    )
    raise RuntimeError("Ollama did not become healthy after startup")


def ollama_model_name_matches(model_name: str, available_name: str) -> bool:
    """Return True if a configured name refers to an installed model.

    Ollama lists untagged models with their implicit tag ("phi4-mini" is
    installed as "phi4-mini:latest").
    """
    if model_name == available_name:
        return True

    return ":" not in model_name and available_name == f"{model_name}:latest"


def ollama_model_ensure_available(model_name: str) -> None:
    """Ensure the given model is available locally, raising if not."""
    started_at = time.perf_counter()

    log_event(
        "ollama.model.ensure_available.check",
        model=model_name,
    )

    available_models = ollama_models_get()

    if any(
        ollama_model_name_matches(model_name, available)
        for available in available_models
    ):
        log_event(
            "ollama.model.ensure_available.ready",
            model=model_name,
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        return

    error_text = (
        f"Configured model '{model_name}' is not available in local Ollama. "
        f"Pull it explicitly with: ollama pull {model_name}"
    )

    log_event(
        "ollama.model.ensure_available.missing",
        level="ERROR",
        model=model_name,
        event_outcome="failure",
        error_message=error_text,
        error_type="RuntimeError",
        error=error_text,
        elapsed_ms=_elapsed_ms_get(started_at),
    )

    raise RuntimeError(error_text)


# WHY:
# Chat requests validate model availability before issuing the HTTP call.
# This ensures failures are explicit and local (model missing) rather than
# surfacing later as API errors.
def model_timing(result: dict[str, Any], *, task: str, seeded: bool) -> dict[str, Any]:
    """Where a request's time went, from Ollama's own counts.

    Kept in the log for ``local-ai-search timings``; no content is logged.
    """
    def ms(key: str) -> int:
        value = result.get(key)
        return round(value / 1_000_000) if isinstance(value, (int, float)) else 0

    return {
        "task": task,
        "seeded": seeded,
        "load_ms": ms("load_duration"),
        "read_ms": ms("prompt_eval_duration"),
        "read_tokens": result.get("prompt_eval_count") or 0,
        "write_ms": ms("eval_duration"),
        "write_tokens": result.get("eval_count") or 0,
    }


# How long Ollama decides the layers after the model did not load with
# CONFIG.chat_gpu_layers. Each try costs a few seconds, and what fills the card
# (another program) seldom goes away at once.
GPU_PAUSE_SECONDS = 600


def _gpu_pause_path() -> Path:
    """Holds the time until which Ollama decides; shared by all processes."""
    return CONFIG.data_root / "local_ai" / "gpu_layers_paused_until"


def _gpu_paused() -> bool:
    try:
        until = float(_gpu_pause_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False

    # Not further ahead than a pause lasts: the clock may have been changed.
    return 0 < until - time.time() <= GPU_PAUSE_SECONDS


def _gpu_pause(model: str | None, error: str) -> None:
    log_event(
        "ollama.gpu_layers.fallback",
        level="WARNING",
        model=model,
        event_outcome="failure",
        reason=f"model did not load with {CONFIG.chat_gpu_layers} layers on the graphics card",
        error_message=error[-500:],
    )

    try:
        path = _gpu_pause_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(time.time() + GPU_PAUSE_SECONDS), encoding="utf-8")
    except OSError:
        pass  # only saves the next request a failed try


def _kept_loaded(payload: dict[str, Any]) -> dict[str, Any]:
    """The request, with how long the chat model stays loaded after it."""
    if not CONFIG.chat_keep_alive or payload.get("model") != CONFIG.chat_model_name:
        return payload

    return {"keep_alive": CONFIG.chat_keep_alive, **payload}


def _payloads_to_try(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The request with the configured layers on the graphics card, then as it is.

    Every chat request gets the same number, or Ollama would load the model
    again between a follow-up check and its answer.
    """
    payload = _kept_loaded(payload)
    options = payload.get("options") or {}

    if (
        CONFIG.chat_gpu_layers is None
        or payload.get("model") != CONFIG.chat_model_name
        or "num_gpu" in options
        or _gpu_paused()
    ):
        return [payload]

    return [{**payload, "options": {**options, "num_gpu": CONFIG.chat_gpu_layers}}, payload]


def _chat_post(payload: dict[str, Any]) -> dict[str, Any]:
    first, *rest = _payloads_to_try(payload)

    try:
        return _ollama_post("/api/chat", first)
    except RuntimeError as exc:
        # 5xx: the model did not load, or crashed.
        if not rest or not str(exc).startswith("Ollama HTTP error 5"):
            raise

        _gpu_pause(payload.get("model"), str(exc))

    return _ollama_post("/api/chat", rest[0])


def chat_model_load() -> None:
    """Load the chat model as the questions use it, so that the next need not wait.

    Without messages Ollama only loads; a loaded model stays longer.
    """
    ollama_chat({"model": CONFIG.chat_model_name, "messages": [], "stream": False}, task="load")


def ollama_chat(payload: dict[str, Any], *, task: str = "other") -> dict[str, Any]:
    """Send a chat request to Ollama and return the response JSON.

    ``task`` says what the request was for, in the log.
    """
    started_at = time.perf_counter()

    model_name = payload.get("model")
    model = model_name if isinstance(model_name, str) else None

    log_event(
        "ollama.chat.request",
        model=model,
        path="/api/chat",
    )

    if isinstance(model_name, str):
        ollama_model_ensure_available(model_name)

    result = _chat_post(payload)

    log_event(
        "ollama.chat.ready",
        model=model,
        path="/api/chat",
        event_outcome="success",
        elapsed_ms=_elapsed_ms_get(started_at),
        details=model_timing(
            result, task=task, seeded="seed" in (payload.get("options") or {})
        ),
    )

    return result


# WHY:
# Generate is a simpler prompt-based path that defaults to the configured
# chat model unless explicitly overridden. This keeps summarize and other
# flows flexible without duplicating request logic.
def ollama_generate(prompt: str, model_name: str | None = None) -> str:
    """Generate a completion from Ollama using the given prompt."""
    started_at = time.perf_counter()
    model = model_name or CONFIG.chat_model_name

    log_event(
        "ollama.generate.request",
        model=model,
        path="/api/generate",
    )

    ollama_model_ensure_available(model)
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
    }

    result = _ollama_post("/api/generate", _kept_loaded(payload))
    response = result.get("response", "")

    if not isinstance(response, str):
        log_event(
            "ollama.generate.ready",
            model=model,
            path="/api/generate",
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        return ""

    log_event(
        "ollama.generate.ready",
        model=model,
        path="/api/generate",
        event_outcome="success",
        elapsed_ms=_elapsed_ms_get(started_at),
    )

    return response


def ollama_chat_stream(payload: dict[str, Any], *, task: str = "other"):
    """Send a streaming chat request to Ollama and yield content chunks.

    Raises RuntimeError when the answer breaks off: a part of it is no answer.
    """
    started_at = time.perf_counter()

    model_name = payload.get("model")
    model = model_name if isinstance(model_name, str) else None

    log_event(
        "ollama.chat.stream.request",
        model=model,
        path="/api/chat",
    )

    if isinstance(model_name, str):
        ollama_model_ensure_available(model_name)

    def request_open(attempt: dict[str, Any]):
        request = urllib.request.Request(
            f"{CONFIG.ollama_base_url}/api/chat",
            data=json.dumps({**attempt, "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urllib.request.urlopen(request, timeout=CONFIG.request_timeout_s)

    first, *rest = _payloads_to_try(payload)

    try:
        try:
            response = request_open(first)
        except urllib.error.HTTPError as exc:
            if not rest or exc.code < 500:
                raise

            _gpu_pause(model, exc.read().decode("utf-8", errors="replace"))
            response = request_open(rest[0])

        last: dict[str, Any] = {}

        with response as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8").strip()
                if not line:
                    continue

                chunk = json.loads(line)

                if chunk.get("error"):
                    raise RuntimeError(f"Ollama stopped writing: {chunk['error']}")

                message = chunk.get("message", {})
                if isinstance(message, dict):
                    content = message.get("content", "")
                    if isinstance(content, str) and content:
                        yield content

                if chunk.get("done") is True:
                    last = chunk
                    break

        if not last:
            raise RuntimeError("Ollama stopped writing before the answer was complete")

        # The name of a request in one piece, so that ``timings`` counts both.
        log_event(
            "ollama.chat.ready",
            model=model,
            path="/api/chat",
            event_outcome="success",
            elapsed_ms=_elapsed_ms_get(started_at),
            details=model_timing(
                last, task=task, seeded="seed" in (payload.get("options") or {})
            ),
        )

    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        log_event(
            "ollama.chat.stream.error",
            level="ERROR",
            model=model,
            path="/api/chat",
            event_outcome="failure",
            error_message=f"HTTP {exc.code}: {body}",
            error_type=type(exc).__name__,
            error=f"HTTP {exc.code}: {body}",
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        raise RuntimeError(f"Ollama HTTP error {exc.code}: {body}") from exc

    except OSError as exc:
        # No connection, or one that broke or took too long.
        log_event(
            "ollama.chat.stream.error",
            level="ERROR",
            model=model,
            path="/api/chat",
            event_outcome="failure",
            error_message=str(getattr(exc, "reason", exc)),
            error_type=type(exc).__name__,
            elapsed_ms=_elapsed_ms_get(started_at),
        )
        raise RuntimeError(f"Failed to connect to Ollama at {CONFIG.ollama_base_url}") from exc
