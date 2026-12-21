from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from local_search.ingest import web_artifact_index
from local_search.provider_contract import (
    SearchProviderResponse,
    SearchProviderResult,
)
from local_search.search_artifacts import (
    latest_search_artifact_get,
    query_slug,
    search_artifact_build,
    search_artifact_save,
)
from local_search.storage import schema_init, search_get


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def _response(query: str = "Python release") -> SearchProviderResponse:
    return SearchProviderResponse(
        provider="fake",
        query=query,
        outcome="results",
        results=(
            SearchProviderResult(
                title="Python 3.14 released",
                url="https://python.test/3.14",
                snippet="Python 3.14 was released in October.",
            ),
        ),
    )


def test_query_slug_matches_integration_layer_format() -> None:
    assert query_slug("  Python Release? ") == "python_release"
    assert query_slug("???") == "query"


def test_build_rejects_non_results_outcome() -> None:
    with pytest.raises(ValueError):
        search_artifact_build(
            SearchProviderResponse("fake", "q", "zero_results"),
            NOW,
        )


def test_saved_artifact_uses_existing_contract_and_indexes(tmp_path: Path) -> None:
    path = search_artifact_save(_response(), directory=tmp_path, fetched_at=NOW)

    assert path.name == "search_python_release_20261221120000.json"

    artifact = json.loads(path.read_text(encoding="utf-8"))

    assert artifact["artifact_type"] == "web_search_results"
    assert artifact["provider"] == "fake"
    assert artifact["fetched_at"] == NOW.isoformat()
    assert artifact["results"][0]["url"] == "https://python.test/3.14"

    schema_init()

    assert web_artifact_index(path)["status"] == "indexed"
    assert search_get("released October", limit=5)


def test_same_second_saves_do_not_overwrite(tmp_path: Path) -> None:
    first = search_artifact_save(_response(), directory=tmp_path, fetched_at=NOW)
    second = search_artifact_save(_response(), directory=tmp_path, fetched_at=NOW)

    assert first != second
    assert first.exists() and second.exists()


def test_latest_artifact_ignores_longer_queries_with_same_prefix(
    tmp_path: Path,
) -> None:
    older = search_artifact_save(
        _response("python"),
        directory=tmp_path,
        fetched_at=NOW - timedelta(days=2),
    )
    search_artifact_save(
        _response("python release"),
        directory=tmp_path,
        fetched_at=NOW,
    )

    latest = latest_search_artifact_get("python", directory=tmp_path)

    assert latest is not None
    assert latest.path == older


def test_latest_artifact_picks_newest_fetch(tmp_path: Path) -> None:
    search_artifact_save(
        _response(), directory=tmp_path, fetched_at=NOW - timedelta(days=5)
    )
    newest = search_artifact_save(
        _response(), directory=tmp_path, fetched_at=NOW - timedelta(days=1)
    )

    latest = latest_search_artifact_get("python release", directory=tmp_path)

    assert latest is not None
    assert latest.path == newest
    assert latest.fetched_at == NOW - timedelta(days=1)


def test_latest_artifact_missing_directory_returns_none(tmp_path: Path) -> None:
    assert latest_search_artifact_get("x", directory=tmp_path / "none") is None
