from __future__ import annotations

import json
import subprocess
from typing import Any

from local_ai_search.adapters.subprocesses import run_external_command


# Two or three requests; an answer waits for its pictures only this long.
PICTURES_TIMEOUT_SECONDS = 12


class LocalSearchAdapterError(Exception):
    pass


def run_status() -> int:
    return run_external_command(["local-search", "status"])


def run_doctor() -> int:
    return run_external_command(["local-search", "doctor"])


def get_evidence(
    path: str,
    *,
    limit: int = 5,
    max_chars: int = 4000,
) -> dict[str, Any]:
    try:
        result = subprocess.run(
            [
                "local-search",
                "evidence",
                path,
                "--limit",
                str(limit),
                "--max-chars",
                str(max_chars),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise LocalSearchAdapterError(
            "local-search command not found; install local_search or activate an environment where local-search is on PATH"
        ) from exc

    if result.returncode != 0:
        raise LocalSearchAdapterError(result.stderr.strip() or "local-search evidence failed")

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise LocalSearchAdapterError(f"invalid evidence JSON: {exc}") from exc


def trace(query: str) -> str:
    """Return local_search's plain-text explanation of its last search for query."""
    try:
        result = subprocess.run(
            ["local-search", "trace", query],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise LocalSearchAdapterError("local-search command not found") from exc

    if result.returncode != 0:
        raise LocalSearchAdapterError(result.stderr.strip() or "local-search trace failed")

    return result.stdout


def search_results(
    query: str,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    try:
        result = subprocess.run(
            [
                "local-search",
                "search",
                query,
                "--limit",
                str(limit),
                "--json",
                "--local-only",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise LocalSearchAdapterError(
            "local-search command not found; install local_search or "
            "activate an environment where local-search is on PATH"
        ) from exc

    if result.returncode != 0:
        raise LocalSearchAdapterError(
            result.stderr.strip() or "local-search cached search failed"
        )

    try:
        results = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise LocalSearchAdapterError(
            f"invalid local-search results JSON: {exc}"
        ) from exc

    if not isinstance(results, list):
        raise LocalSearchAdapterError(
            "local-search results JSON must be a list"
        )

    if not all(isinstance(item, dict) for item in results):
        raise LocalSearchAdapterError(
            "local-search result items must be objects"
        )

    return results


def search(query: str) -> int:
    return run_external_command(["local-search", "search", query])


def web_retrieve(
    query: str,
    *,
    limit: int = 5,
    freshness_critical: bool | None = None,
    paid: bool = True,
) -> dict[str, Any]:
    """Run local_search web retrieval and return its JSON result.

    The result always has ``status`` (fresh, cached, stale, zero_results,
    or unavailable), ``warnings``, and ``artifact_path`` when results were
    saved.
    """
    command = [
        "local-search",
        "web-search",
        query,
        "--limit",
        str(limit),
        "--json",
    ]

    if freshness_critical:
        command.append("--fresh")

    if not paid:
        command.append("--no-paid")

    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise LocalSearchAdapterError(
            "local-search command not found; install local_search or "
            "activate an environment where local-search is on PATH"
        ) from exc

    if result.returncode != 0:
        raise LocalSearchAdapterError(
            result.stderr.strip() or "local-search web-search failed"
        )

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise LocalSearchAdapterError(
            f"invalid web-search JSON: {exc}"
        ) from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("status"), str):
        raise LocalSearchAdapterError("web-search JSON must include a status")

    return payload


def ambiguity(query: str) -> dict[str, Any]:
    """Names in the question that mean several things (``local-search ambiguity``).

    Never raises: when the check cannot run, the result has no names and
    the question is answered as written.
    """
    try:
        result = subprocess.run(
            ["local-search", "ambiguity", query],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return {"status": "unavailable", "names": [], "error": "local-search command not found"}

    try:
        info = json.loads(result.stdout) if result.returncode == 0 else None
    except json.JSONDecodeError:
        info = None

    if not isinstance(info, dict) or not isinstance(info.get("names"), list):
        error = result.stderr.strip() or "local-search ambiguity failed"
        return {"status": "unavailable", "names": [], "error": error}

    return info


def pictures(titles: list[str], *, subject: str | None = None) -> list[dict[str, Any]]:
    """Free pictures from Wikipedia (``local-search pictures``); none when it fails."""
    options = ["--subject", subject] if subject else []

    try:
        result = subprocess.run(
            ["local-search", "pictures", *options, "--", *titles],
            check=False,
            capture_output=True,
            text=True,
            timeout=PICTURES_TIMEOUT_SECONDS,
        )
        info = json.loads(result.stdout) if result.returncode == 0 else None
    except (FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return []

    found = info.get("pictures") if isinstance(info, dict) else None
    return found if isinstance(found, list) else []
