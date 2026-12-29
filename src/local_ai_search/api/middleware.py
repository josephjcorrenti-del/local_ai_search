from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request

from local_ai_search.logging import log_event

REQUEST_ID_HEADER = "X-Request-ID"


async def api_request_context(
    request: Request,
    call_next,
):
    """Log each API request with its time, and give the response its id.

    A crash is logged here too; its response is made further out, by the
    exception handler, and has no id.
    """
    # Progress is asked for several times per question.
    if not request.url.path.startswith("/api/") or (
        request.method == "GET" and request.url.path.startswith("/api/v1/queries/")
    ):
        return await call_next(request)

    started = time.perf_counter()
    request_id = uuid.uuid4().hex[:12]
    details = {"request_id": request_id, "method": request.method}

    try:
        response = await call_next(request)
    except Exception as exc:
        log_event(
            "api.request.error",
            level="ERROR",
            path=request.url.path,
            event_outcome="failure",
            error_message=str(exc)[-2000:],
            error_type=type(exc).__name__,
            elapsed_ms=int((time.perf_counter() - started) * 1000),
            details=details,
        )
        raise

    log_event(
        "api.request.done",
        path=request.url.path,
        event_outcome="success" if response.status_code < 400 else "failure",
        elapsed_ms=int((time.perf_counter() - started) * 1000),
        details={**details, "status": response.status_code},
    )
    response.headers[REQUEST_ID_HEADER] = request_id
    return response


def register_api_middleware(app: FastAPI) -> None:
    app.middleware("http")(api_request_context)
