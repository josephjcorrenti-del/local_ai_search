from __future__ import annotations

import threading
import time
from collections.abc import Callable

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse

from local_ai_search import prompt_builder, question_run
from local_ai_search.adapters import local_ai
from local_ai_search.answer_record import fixed_answer_record
from local_ai_search.pictures import pictures_evidence
from local_ai_search.api.errors import ApiException
from local_ai_search.api.schemas import (
    QueryRequest,
    QueryResponse,
    WorkspaceCreateRequest,
)
from local_ai_search.clarify import clarification_needed
from local_ai_search.conversation import question_resolve
from local_ai_search.evidence import resolve_evidence
from local_ai_search.intent_gate import decide_intent
from local_ai_search.logging import log_event
from local_ai_search.navigation import build_navigation_tree
from local_ai_search.timing import AnswerTiming
from local_ai.config import CONFIG
from local_ai.memory import session_page_get
from local_ai.runtime import ollama_is_healthy
from local_ai.workspace import workspace_create, workspace_session_add

router = APIRouter()


def session_name_checked(session_name: str) -> str:
    """Validate a session name from a request, or raise an HTTP 400 error."""
    try:
        return local_ai.session_name_validate(session_name)
    except ValueError as exc:
        raise ApiException(
            status_code=400,
            error_type="invalid_session",
            message=str(exc),
        ) from exc


def model_answer_get(call: Callable[[], str]) -> str:
    """Run a model call; say why it failed without showing internal details."""
    try:
        return call()
    except (RuntimeError, OSError) as exc:
        log_event(
            "api.model.error",
            level="ERROR",
            event_outcome="failure",
            error_message=str(exc)[-2000:],
            error_type=type(exc).__name__,
        )

        if ollama_is_healthy():
            error_type = "model_failed"
            message = "The local AI model could not answer. The server log has the details."
        else:
            error_type = "model_unavailable"
            message = "The local AI model is not running. Start Ollama, then ask again."

        raise ApiException(status_code=503, error_type=error_type, message=message) from exc


def retrieval_info_build(
    evidence: dict | None,
    *,
    reason: str,
) -> dict:
    """Describe retrieval for the API response, including web warnings."""
    if not evidence:
        return {"status": "skipped", "reason": reason}

    info: dict = {
        "status": "used" if evidence.get("results") else "no_results",
        "reason": reason,
    }
    web = evidence.get("web_retrieval")

    if isinstance(web, dict):
        info.update(
            {
                "web_status": web.get("status"),
                "searched_for": web.get("searched_for"),
                "source": web.get("source"),
                "provider": web.get("provider"),
                "coverage": web.get("coverage"),
                "fetched_at": web.get("fetched_at"),
                "warnings": list(web.get("warnings") or []),
            }
        )

    return info


@router.get("/status")
def status() -> dict:
    return {
        "ok": True,
        "service": "local_ai_search",
        "version": "0.1",
        "checks": {
            "local_ai_search": True,
            "local_ai": None,
            "local_search": None,
        },
    }


@router.get("/config")
def config() -> dict:
    return {
        "ok": True,
        "config": {},
    }


_MODEL_LOADING = threading.Lock()


def _model_load() -> None:
    try:
        local_ai.model_load()
    except (RuntimeError, OSError) as exc:
        # The question itself says what is wrong, if it still is then.
        log_event(
            "api.model.load",
            level="WARNING",
            event_outcome="failure",
            error_message=str(exc)[-2000:],
            error_type=type(exc).__name__,
        )
    finally:
        _MODEL_LOADING.release()


@router.post("/model/load", status_code=202)
def model_load() -> dict:
    """Start loading the chat model: a question is probably coming."""
    started = _MODEL_LOADING.acquire(blocking=False)

    if started:
        threading.Thread(target=_model_load, daemon=True).start()

    return {"ok": True, "started": started}


@router.get("/navigation")
def navigation() -> dict:
    return build_navigation_tree()


@router.post("/workspaces", status_code=201)
def create_workspace(request: WorkspaceCreateRequest) -> dict:
    try:
        workspace = workspace_create(request.name)
    except ValueError as exc:
        raise ApiException(
            status_code=400,
            error_type="invalid_workspace",
            message=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise ApiException(
            status_code=409,
            error_type="workspace_conflict",
            message=str(exc),
        ) from exc

    return {
        "ok": True,
        "workspace": {
            "name": workspace["name"],
            "sessions": [
                {"name": session_name}
                for session_name in workspace.get("sessions", [])
            ],
            "files": [
                {"path": path}
                for path in workspace.get("files", [])
            ],
        },
    }


@router.get("/sessions/{session_name}")
def session_history(
    session_name: str,
    limit: int = Query(100, ge=1, le=500),
    before: int | None = Query(None, ge=0),
) -> dict:
    """The last messages, or those before message ``before``."""
    session_name = session_name_checked(session_name)

    return {
        "name": session_name,
        **session_page_get(session_name, limit=limit, before=before),
    }


@router.get("/queries/{query_id}")
def query_progress(
    query_id: str,
    after: str | None = Query(None, max_length=20),
    drafted: int | None = Query(None, ge=0),
) -> dict:
    """What a question is doing: answered when that is no longer ``after``.

    With ``drafted``, the length of the draft the page has, also when there is
    more of it.
    """
    return question_run.progress(query_id, after=after, drafted=drafted)


@router.post("/queries/{query_id}/cancel")
def query_cancel(query_id: str) -> dict:
    return {"ok": True, "stopping": question_run.cancel(query_id)}


@router.post("/query", response_model=QueryResponse)
def query(request: QueryRequest) -> QueryResponse:
    try:
        with question_run.question_run(request.query_id):
            return query_answer(request)
    except question_run.QuestionCancelled:
        log_event("api.query.cancelled", event_outcome="cancelled")
        raise ApiException(
            status_code=409, error_type="cancelled", message="The question was stopped."
        ) from None


def query_answer(request: QueryRequest) -> QueryResponse:
    started = time.perf_counter()

    if not request.query.strip():
        raise ApiException(
            status_code=400,
            error_type="empty_query",
            message="Type a question first.",
        )

    answer = None
    evidence = None
    accounting = None

    session_name = session_name_checked(
        request.session or CONFIG.default_session_name
    )
    workspace_name = request.workspace

    decision = decide_intent(
        request.query,
        mode=request.mode,
        session_name=session_name,
    )
    timing = AnswerTiming()
    question = request.query

    if request.mode == "integrated":
        question_run.stage("followup")

        with timing.part("followup"):
            question, decision = question_resolve(request.query, decision, session_name)

    # What the user typed, where the completed question is used instead.
    asked = {"asked": request.query} if question != request.query else {}

    intent = {
        "route": decision.route,
        "reason": decision.reason,
    }

    retrieval = None

    if request.mode == "ai_only":
        question_run.stage("answer")
        answer = model_answer_get(
            lambda: local_ai.chat(request.query, session_name=session_name)
        )
        retrieval = {"status": "skipped", "reason": decision.reason}

    elif decision.route == "insufficient_context":
        retrieval = {"status": "insufficient_context", "reason": decision.reason}

    elif decision.route == "about_app":
        from local_ai_search.about_app import about_answer

        answer = about_answer(request.query)

        if request.mode == "integrated":
            fixed_answer_record(session_name, request.query, answer, route="about_app")

        retrieval = {"status": "skipped", "reason": decision.reason}

    elif request.mode == "integrated" and (
        clarification := clarification_needed(
            question, decision=decision, session_name=session_name
        )
    ):
        answer = clarification
        fixed_answer_record(
            session_name, request.query, answer, route="needs_clarification"
        )
        retrieval = {
            "status": "needs_clarification",
            "reason": "a name in the question means several things",
        }

    else:
        if decision.needs_retrieval:
            question_run.stage("search")

        with timing.part("search"):
            wanted = pictures_evidence(question) if request.mode == "integrated" else None
            evidence = wanted or resolve_evidence(
                question,
                decision=decision,
                session_name=session_name,
                workspace_name=workspace_name,
                limit=request.limit,
                max_chars=request.max_chars,
                **asked,
            )

        retrieval = retrieval_info_build(evidence, reason=decision.reason)

        if asked:
            retrieval["understood_as"] = question

        if request.mode == "integrated":
            question_run.stage("answer", sources=len((evidence or {}).get("results") or []))

            with timing.part("answer"):
                answer = model_answer_get(
                    lambda: prompt_builder.run_query(
                        question,
                        evidence or {"results": []},
                        session_name=session_name,
                        pictures=True,
                        **asked,
                    )
                )

            timing.log(route=decision.route, evidence=evidence, follow_up=bool(asked))

            if workspace_name:
                workspace_session_add(
                    workspace_name,
                    session_name,
                )

    return QueryResponse(
        ok=True,
        mode=request.mode,
        query=request.query,
        session=session_name,
        workspace=workspace_name,
        answer=answer,
        evidence=evidence,
        accounting=accounting,
        elapsed_ms=int((time.perf_counter() - started) * 1000),
        intent=intent,
        retrieval=retrieval,
    )


@router.get("/", response_class=HTMLResponse)
def index() -> str:
    return """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>local_ai_search</title>
</head>
<body>
  <h1>local_ai_search</h1>

  <form id="query-form">
    <input id="query" name="query" size="60" placeholder="Ask something..." required>
    <select id="mode" name="mode">
      <option value="integrated">integrated</option>
      <option value="ai_only">ai only</option>
      <option value="web_only">web only</option>
    </select>
    <button type="submit">Run</button>
  </form>

  <h2>Answer</h2>
  <pre id="answer"></pre>

  <h2>Results</h2>
  <div id="results"></div>

  <h2>Raw Response</h2>
  <pre id="raw-response"></pre>

<script>
function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

document.getElementById("query-form").addEventListener("submit", async (event) => {
  event.preventDefault();

  const query = document.getElementById("query").value;
  const mode = document.getElementById("mode").value;

  const answerEl = document.getElementById("answer");
  const resultsEl = document.getElementById("results");
  const rawEl = document.getElementById("raw-response");

  answerEl.textContent = "Working...";
  resultsEl.innerHTML = "";
  rawEl.textContent = "";

  const response = await fetch("/api/v1/query", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      query,
      mode,
      limit: 5,
      max_chars: 4000
    })
  });

  const data = await response.json();

  rawEl.textContent = JSON.stringify(data, null, 2);

  if (!data.ok) {
    answerEl.textContent = data.error ? data.error.message : "Request failed";
    return;
  }

  answerEl.textContent = data.answer || "";

  if (data.evidence && data.evidence.results) {
    resultsEl.innerHTML = data.evidence.results.map((result) => `
      <article style="margin-bottom: 1rem;">
        <strong>${escapeHtml(result.rank)}. ${escapeHtml(result.title)}</strong><br>
        <a href="${escapeHtml(result.url)}" target="_blank" rel="noopener noreferrer">
          ${escapeHtml(result.url)}
        </a>
        <p>${escapeHtml(result.snippet)}</p>
      </article>
    `).join("");
  }
});
</script>
</body>
</html>
"""