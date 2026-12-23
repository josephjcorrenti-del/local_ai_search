"""Web retrieval wiring: evidence resolution, prompt notes, API, and CLI."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from local_ai_search import evidence
from local_ai_search.adapters.local_search import LocalSearchAdapterError
from local_ai_search.intent_gate import IntentDecision
from local_ai_search.prompt_builder import build_prompt


RETRIEVE = IntentDecision("retrieve", "test")


def web_evidence(fetched_at: str = "2026-12-20T10:00:00+00:00") -> dict:
    return {
        "retrieval_version": 1,
        "artifact_type": "web_search_results",
        "query": "python release",
        "provider": "tavily",
        "fetched_at": fetched_at,
        "results": [
            {
                "rank": 1,
                "title": "Python 3.14",
                "url": "https://python.test/314",
                "snippet": "Python 3.14 is out.",
            }
        ],
    }


@pytest.fixture
def no_cache(monkeypatch):
    """Make both cache steps miss so resolve_evidence reaches the web step."""

    def missing(*args, **kwargs):
        raise LocalSearchAdapterError("missing")

    monkeypatch.setattr(evidence, "latest_fresh_web_artifact_for_query", missing)
    monkeypatch.setattr(evidence.local_search, "search_results", lambda q, *, limit: [])
    monkeypatch.setattr(evidence, "first_fresh_related_web_artifact", missing)


def test_fresh_web_results_are_loaded_with_retrieval_info(monkeypatch, no_cache):
    calls = []
    monkeypatch.setattr(
        evidence.local_search,
        "web_retrieve",
        lambda query, *, limit: calls.append((query, limit)) or {
            "status": "fresh",
            "provider": "tavily",
            "coverage": "general",
            "fetched_at": "2026-12-21T10:00:00+00:00",
            "artifact_path": "/tmp/search_python_release.json",
            "warnings": [],
        },
    )
    monkeypatch.setattr(
        evidence,
        "load_evidence_from_local_search",
        lambda path, *, limit, max_chars: calls.append(("load", path)) or web_evidence(),
    )

    resolved = evidence.resolve_evidence("python release", decision=RETRIEVE)

    assert calls == [
        ("python release", 5),
        ("load", Path("/tmp/search_python_release.json")),
    ]
    assert resolved["results"][0]["url"] == "https://python.test/314"
    assert resolved["web_retrieval"] == {
        "status": "fresh",
        "source": "web",
        "provider": "tavily",
        "coverage": "general",
        "fetched_at": "2026-12-21T10:00:00+00:00",
        "warnings": [],
        "paid_searches": 0,
    }


def test_stale_web_results_keep_their_warning(monkeypatch, no_cache):
    monkeypatch.setattr(
        evidence.local_search,
        "web_retrieve",
        lambda query, *, limit: {
            "status": "stale",
            "artifact_path": "/tmp/old.json",
            "fetched_at": "2026-12-18T10:00:00+00:00",
            "warnings": ["fresh retrieval failed; using cached results from 3 days ago"],
        },
    )
    monkeypatch.setattr(
        evidence,
        "load_evidence_from_local_search",
        lambda path, *, limit, max_chars: web_evidence("2026-12-18T10:00:00+00:00"),
    )

    resolved = evidence.resolve_evidence("python release", decision=RETRIEVE)

    assert resolved["web_retrieval"]["status"] == "stale"
    assert "3 days ago" in resolved["web_retrieval"]["warnings"][0]


@pytest.mark.parametrize("status", ["unavailable", "zero_results"])
def test_failed_web_retrieval_returns_empty_evidence_with_reason(
    monkeypatch, no_cache, status
):
    monkeypatch.setattr(
        evidence.local_search,
        "web_retrieve",
        lambda query, *, limit: {
            "status": status,
            "artifact_path": None,
            "warnings": ["no retrieval source is available: tavily: unavailable"],
        },
    )

    resolved = evidence.resolve_evidence("python release", decision=RETRIEVE)

    assert resolved["results"] == []
    assert resolved["web_retrieval"]["status"] == status
    assert resolved["web_retrieval"]["warnings"]
    evidence.validate_evidence(resolved)


def test_adapter_error_is_reported_not_raised(monkeypatch, no_cache):
    def broken(query, *, limit):
        raise LocalSearchAdapterError("local-search command not found")

    monkeypatch.setattr(evidence.local_search, "web_retrieve", broken)

    resolved = evidence.resolve_evidence("python release", decision=RETRIEVE)

    assert resolved["web_retrieval"]["status"] == "unavailable"
    assert "command not found" in resolved["web_retrieval"]["warnings"][0]


def test_unloadable_saved_results_are_reported(monkeypatch, no_cache):
    monkeypatch.setattr(
        evidence.local_search,
        "web_retrieve",
        lambda query, *, limit: {
            "status": "fresh",
            "artifact_path": "/tmp/broken.json",
            "warnings": [],
        },
    )

    def broken_load(path, *, limit, max_chars):
        raise evidence.EvidenceError("missing required evidence field: query")

    monkeypatch.setattr(evidence, "load_evidence_from_local_search", broken_load)

    resolved = evidence.resolve_evidence("python release", decision=RETRIEVE)

    assert resolved["results"] == []
    assert "could not be loaded" in resolved["web_retrieval"]["warnings"][0]


def test_cache_hit_is_labelled_without_web_call(monkeypatch):
    monkeypatch.setattr(
        evidence,
        "latest_fresh_web_artifact_for_query",
        lambda query, *, max_age_seconds: Path("/tmp/cached.json"),
    )
    monkeypatch.setattr(
        evidence,
        "load_evidence_from_local_search",
        lambda path, *, limit, max_chars: web_evidence(),
    )
    monkeypatch.setattr(
        evidence.local_search,
        "web_retrieve",
        lambda *a, **k: pytest.fail("web retrieval must not run on a cache hit"),
    )

    resolved = evidence.resolve_evidence("python release", decision=RETRIEVE)

    assert resolved["web_retrieval"]["status"] == "cached"
    assert resolved["web_retrieval"]["source"] == "local_cache"


def test_prompt_has_no_freshness_section_for_fresh_evidence():
    item = web_evidence()
    item["web_retrieval"] = evidence.web_retrieval_info("fresh", source="web")

    assert "may be out of date" not in build_prompt("q", item)


def test_prompt_warns_model_about_stale_evidence():
    item = web_evidence("2026-12-18T10:00:00+00:00")
    item["web_retrieval"] = evidence.web_retrieval_info(
        "stale", source="web", fetched_at="2026-12-18T10:00:00+00:00"
    )

    prompt = build_prompt("q", item)

    assert "may be out of date" in prompt
    assert "2026-12-18T10:00:00+00:00" in prompt
    assert prompt.index("may be out of date") < prompt.index("Sources:")


@pytest.mark.parametrize(
    ("status", "phrase"),
    [
        ("unavailable", "could not be checked against current sources"),
        ("zero_results", "no current source confirmed"),
    ],
)
def test_prompt_tells_model_when_no_web_evidence_exists(status, phrase):
    empty = evidence._no_web_evidence(
        "q", evidence.web_retrieval_info(status, source="web")
    )

    assert phrase in build_prompt("q", empty)


def test_api_reports_web_retrieval_status_and_warnings(monkeypatch):
    from local_ai_search.api import routes
    from local_ai_search.api.app import create_app

    stale = web_evidence("2026-12-18T10:00:00+00:00")
    stale["web_retrieval"] = evidence.web_retrieval_info(
        "stale",
        source="web",
        provider="tavily",
        coverage="general",
        fetched_at="2026-12-18T10:00:00+00:00",
        warnings=["fresh retrieval failed; using cached results from 3 days ago"],
    )

    monkeypatch.setattr(
        routes,
        "decide_intent",
        lambda query, *, mode, session_name: RETRIEVE,
    )
    monkeypatch.setattr(routes, "resolve_evidence", lambda *a, **k: stale)

    response = TestClient(create_app()).post(
        "/api/v1/query",
        json={"query": "python release", "mode": "web_only"},
    )

    retrieval = response.json()["retrieval"]
    assert retrieval["status"] == "used"
    assert retrieval["web_status"] == "stale"
    assert retrieval["provider"] == "tavily"
    assert retrieval["fetched_at"] == "2026-12-18T10:00:00+00:00"
    assert "3 days ago" in retrieval["warnings"][0]


def test_api_reports_no_results_when_web_found_nothing(monkeypatch):
    from local_ai_search.api import routes
    from local_ai_search.api.app import create_app

    empty = evidence._no_web_evidence(
        "q",
        evidence.web_retrieval_info(
            "unavailable", source="web", warnings=["no retrieval source is available"]
        ),
    )
    monkeypatch.setattr(
        routes,
        "decide_intent",
        lambda query, *, mode, session_name: RETRIEVE,
    )
    monkeypatch.setattr(routes, "resolve_evidence", lambda *a, **k: empty)

    retrieval = TestClient(create_app()).post(
        "/api/v1/query", json={"query": "q", "mode": "web_only"}
    ).json()["retrieval"]

    assert retrieval["status"] == "no_results"
    assert retrieval["web_status"] == "unavailable"


def test_cli_warns_on_stderr_and_still_answers_without_web(monkeypatch, capsys):
    from local_ai_search import cli

    empty = evidence._no_web_evidence(
        "what is new in python",
        evidence.web_retrieval_info(
            "unavailable", source="web", warnings=["tavily: unavailable"]
        ),
    )
    seen = {}

    monkeypatch.setattr(
        cli,
        "decide_intent",
        lambda query, *, mode, session_name: RETRIEVE,
    )
    monkeypatch.setattr(cli, "resolve_evidence", lambda *a, **k: empty)

    def fake_run_query(query, loaded, session_name=None):
        seen["evidence"] = loaded
        return "Python keeps improving."

    monkeypatch.setattr(cli.prompt_builder, "run_query", fake_run_query)
    monkeypatch.setattr("sys.argv", ["local-ai-search", "what is new in python"])

    assert cli.main() == 0

    captured = capsys.readouterr()
    assert "Python keeps improving." in captured.out
    assert "[!]" not in captured.out
    assert "answering from model knowledge" in captured.err
    assert "tavily: unavailable" in captured.err
    assert seen["evidence"] is empty
