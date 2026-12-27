"""Save and find web search result artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any

from local_search.provider_contract import SearchProviderResponse


SEARCH_ARTIFACT_TYPE = "web_search_results"


@dataclass(frozen=True)
class StoredSearchArtifact:
    """A saved search artifact and when its results were retrieved."""

    path: Path
    fetched_at: datetime


def query_slug(query: str) -> str:
    """Return the filename form of a query."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", query.strip().lower())
    return slug.strip("_") or "query"


def search_artifact_build(
    response: SearchProviderResponse,
    fetched_at: datetime,
) -> dict[str, Any]:
    """Return the web search artifact for a successful provider response."""
    if response.outcome != "results":
        raise ValueError("only results outcomes produce search artifacts")

    results = [
        {
            "title": result.title,
            "url": result.url,
            "snippet": result.snippet,
            **({"published": result.published} if result.published else {}),
        }
        for result in response.results
    ]

    content_blocks = [
        "\n".join(
            part
            for part in (result.title, result.url, result.snippet)
            if part
        )
        for result in response.results
    ]

    return {
        "artifact_type": SEARCH_ARTIFACT_TYPE,
        "provider": response.provider,
        "query": response.query,
        "fetched_at": fetched_at.isoformat(),
        "title": f"Search results for {response.query}",
        "content_text": "\n\n".join(content_blocks),
        "results": results,
    }


def search_artifact_save(
    response: SearchProviderResponse,
    *,
    directory: Path,
    fetched_at: datetime,
) -> Path:
    """Write a search artifact and return its path."""
    artifact = search_artifact_build(response, fetched_at)
    directory.mkdir(parents=True, exist_ok=True)

    stem = (
        f"search_{query_slug(response.query)}_"
        f"{fetched_at.strftime('%Y%m%d%H%M%S')}"
    )
    path = directory / f"{stem}.json"
    counter = 1

    while path.exists():
        path = directory / f"{stem}_{counter}.json"
        counter += 1

    path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    return path


def _fetched_at_read(path: Path) -> datetime | None:
    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(artifact, dict):
        return None

    value = artifact.get("fetched_at")

    if not isinstance(value, str):
        return None

    try:
        fetched_at = datetime.fromisoformat(value)
    except ValueError:
        return None

    if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
        return None

    return fetched_at


def latest_search_artifact_get(
    query: str,
    *,
    directory: Path,
) -> StoredSearchArtifact | None:
    """Return the most recently retrieved artifact for a query, of any age."""
    if not directory.is_dir():
        return None

    slug = query_slug(query)
    name_pattern = re.compile(
        rf"search_{re.escape(slug)}_\d{{14}}(_\d+)?\.json"
    )
    latest: StoredSearchArtifact | None = None

    for path in directory.glob(f"search_{slug}_*.json"):
        if not name_pattern.fullmatch(path.name):
            continue

        fetched_at = _fetched_at_read(path)

        if fetched_at is None:
            continue

        if latest is None or fetched_at > latest.fetched_at:
            latest = StoredSearchArtifact(path=path, fetched_at=fetched_at)

    return latest
