from local_ai_search.config import EVIDENCE_MAX_CHARS
import pytest

from local_ai_search.evidence import (
    EvidenceError,
    evidence_char_count,
    format_evidence_preview,
    validate_evidence,
)


def good_evidence():
    return {
        "retrieval_version": 1,
        "artifact_type": "web_search_results",
        "query": "antique shops",
        "provider": "searxng",
        "fetched_at": "2026-05-23T08:51:04.605674-04:00",
        "results": [
            {
                "rank": 1,
                "title": "Example Result",
                "url": "https://example.com",
                "snippet": "Example snippet.",
            }
        ],
    }


def test_validate_good_evidence():
    validate_evidence(good_evidence(), max_chars=4000)


def test_validate_rejects_missing_retrieval_version():
    evidence = good_evidence()
    del evidence["retrieval_version"]

    with pytest.raises(EvidenceError, match="missing required evidence field"):
        validate_evidence(evidence)


def test_validate_rejects_unsupported_retrieval_version():
    evidence = good_evidence()
    evidence["retrieval_version"] = 999

    with pytest.raises(EvidenceError, match="unsupported retrieval_version"):
        validate_evidence(evidence)


def test_validate_rejects_missing_required_field():
    evidence = good_evidence()
    del evidence["provider"]

    with pytest.raises(EvidenceError, match="missing required evidence field"):
        validate_evidence(evidence)


def test_validate_rejects_results_not_list():
    evidence = good_evidence()
    evidence["results"] = {}

    with pytest.raises(EvidenceError, match="results must be a list"):
        validate_evidence(evidence)


def test_validate_rejects_result_missing_field():
    evidence = good_evidence()
    del evidence["results"][0]["snippet"]

    with pytest.raises(EvidenceError, match="missing field: snippet"):
        validate_evidence(evidence)


def test_validate_rejects_over_max_chars():
    evidence = good_evidence()

    with pytest.raises(EvidenceError, match="exceeds max chars"):
        validate_evidence(evidence, max_chars=1)


def test_evidence_char_count_counts_title_url_and_snippet():
    evidence = good_evidence()

    assert evidence_char_count(evidence) == (
        len("Example Result") + len("https://example.com") + len("Example snippet.")
    )


def test_format_evidence_preview():
    preview = format_evidence_preview(good_evidence())

    assert "query: antique shops" in preview
    assert "provider: searxng" in preview
    assert "retrieval_version: 1" in preview
    assert "[1] Example Result" in preview
    assert "https://example.com" in preview
    assert "Example snippet." in preview


def test_resolve_evidence_uses_workspace_when_provided(monkeypatch):
    from local_ai_search import evidence
    from local_ai_search.intent_gate import IntentDecision

    calls = []

    monkeypatch.setattr(
        evidence,
        "build_workspace_evidence",
        lambda workspace_name: calls.append(("workspace", workspace_name)) or {
            "retrieval_version": 1,
            "artifact_type": "workspace_context",
            "provider": "local_ai",
            "query": None,
            "workspace": workspace_name,
            "results": [],
        },
    )

    resolved = evidence.resolve_evidence(
        "use the workspace",
        decision=IntentDecision("model_only", "test"),
        workspace_name="local_ai_search",
    )

    assert calls == [("workspace", "local_ai_search")]
    assert resolved["artifact_type"] == "workspace_context"
    assert resolved["workspace"] == "local_ai_search"


def test_resolve_evidence_uses_filesystem_when_provided(monkeypatch):
    from local_ai_search import evidence
    from local_ai_search.intent_gate import IntentDecision

    calls = []

    monkeypatch.setattr(
        evidence,
        "build_filesystem_evidence",
        lambda root, *, files, max_chars_per_file: calls.append(
            ("filesystem", root, files, max_chars_per_file)
        ) or {
            "retrieval_version": 1,
            "artifact_type": "filesystem_context",
            "provider": "filesystem",
            "query": None,
            "root": root,
            "results": [],
        },
    )

    resolved = evidence.resolve_evidence(
        "use files",
        decision=IntentDecision("model_only", "test"),
        filesystem_root="/tmp/project",
        filesystem_files=["README.md"],
        max_chars=123,
    )

    assert calls == [
        ("filesystem", "/tmp/project", ["README.md"], 123),
    ]
    assert resolved["artifact_type"] == "filesystem_context"


def test_resolve_evidence_uses_fresh_cache_before_search(
    monkeypatch,
) -> None:
    from pathlib import Path

    from local_ai_search import evidence
    from local_ai_search.intent_gate import IntentDecision

    calls = []
    cached_evidence = good_evidence()

    monkeypatch.setattr("local_ai_search.evidence.MIN_SAVED_RESULTS", 1)
    monkeypatch.setattr(
        evidence,
        "latest_fresh_web_artifact_for_query",
        lambda query, *, max_age_seconds: calls.append(
            ("cache", query, max_age_seconds)
        ) or Path("/tmp/cached.json"),
    )
    monkeypatch.setattr(
        evidence,
        "load_evidence_from_local_search",
        lambda path, *, limit, max_chars: calls.append(
            ("load", path, limit, max_chars)
        ) or cached_evidence,
    )
    monkeypatch.setattr(
        evidence.local_search,
        "search",
        lambda query: calls.append(("search", query)) or 0,
    )

    resolved = evidence.resolve_evidence(
        "antique shops",
        decision=IntentDecision("retrieve", "test"),
    )

    assert resolved == cached_evidence
    assert calls == [
        ("cache", "antique shops", 86400),
        ("load", Path("/tmp/cached.json"), 5, EVIDENCE_MAX_CHARS),
    ]


def test_resolve_evidence_uses_related_cache_before_external_search(
    monkeypatch,
) -> None:
    from pathlib import Path

    from local_ai_search import evidence
    from local_ai_search.adapters.local_search import (
        LocalSearchAdapterError,
    )
    from local_ai_search.intent_gate import IntentDecision

    calls = []
    cached_evidence = good_evidence()
    related_path = Path("/tmp/python-release-cache.json")
    related_results = [
        {
            "source_type": "web_artifact",
            "raw_ref": str(related_path),
        }
    ]

    def exact_cache_missing(query, *, max_age_seconds):
        calls.append(("exact", query, max_age_seconds))
        raise LocalSearchAdapterError("no exact cache")

    monkeypatch.setattr("local_ai_search.evidence.MIN_SAVED_RESULTS", 1)
    monkeypatch.setattr(
        evidence,
        "latest_fresh_web_artifact_for_query",
        exact_cache_missing,
    )
    monkeypatch.setattr(
        evidence.local_search,
        "search_results",
        lambda query, *, limit: calls.append(
            ("related-search", query, limit)
        ) or related_results,
    )
    monkeypatch.setattr(
        evidence,
        "first_fresh_related_web_artifact",
        lambda results, *, query, max_age_seconds: calls.append(
            ("related-select", results, query, max_age_seconds)
        ) or related_path,
    )
    monkeypatch.setattr(
        evidence,
        "load_evidence_from_local_search",
        lambda path, *, limit, max_chars: calls.append(
            ("load", path, limit, max_chars)
        ) or cached_evidence,
    )
    monkeypatch.setattr(
        evidence.local_search,
        "search",
        lambda query: calls.append(("external", query)) or 0,
    )

    resolved = evidence.resolve_evidence(
        "current stable Python version",
        decision=IntentDecision("retrieve", "test"),
    )

    assert resolved == cached_evidence
    assert calls == [
        ("exact", "current stable Python version", 86400),
        ("related-search", "current stable Python version", 10),
        ("related-select", related_results, "current stable Python version", 86400),
        ("load", related_path, 5, EVIDENCE_MAX_CHARS),
    ]

def test_resolve_evidence_searches_when_saved_evidence_has_no_results(
    monkeypatch,
) -> None:
    """Regression: a related single-page artifact gave an empty package,
    so "Linux Mint" was answered with no evidence and no search."""
    from pathlib import Path

    from local_ai_search import evidence
    from local_ai_search.intent_gate import IntentDecision

    empty = {**good_evidence(), "results": []}
    fresh = good_evidence()
    searched = []

    monkeypatch.setattr(
        evidence, "latest_fresh_web_artifact_for_query",
        lambda query, *, max_age_seconds: Path("/tmp/exact.json"),
    )
    monkeypatch.setattr(
        evidence.local_search, "search_results",
        lambda query, *, limit: [{"source_type": "web_artifact", "raw_ref": "/tmp/page.json"}],
    )
    monkeypatch.setattr(
        evidence, "first_fresh_related_web_artifact",
        lambda results, *, query, max_age_seconds: Path("/tmp/page.json"),
    )
    monkeypatch.setattr(
        evidence, "load_evidence_from_local_search",
        lambda path, *, limit, max_chars: empty,
    )

    def web_retrieve(query, *, limit, max_chars, paid=True):
        searched.append(query)
        return fresh

    monkeypatch.setattr(evidence, "_web_evidence_retrieve", web_retrieve)

    resolved = evidence.resolve_evidence("Linux Mint", decision=IntentDecision("retrieve", "test"))

    assert searched == ["Linux Mint"]
    assert resolved is fresh


def test_resolve_evidence_searches_when_the_filter_thinned_saved_evidence(
    monkeypatch,
) -> None:
    """Regression: saved results lost four cgaa.org pages to the current
    filter, and the one left answered "When is the longest day of the year?"."""
    from pathlib import Path

    from local_ai_search import evidence
    from local_ai_search.intent_gate import IntentDecision

    thinned = {**good_evidence(), "dropped_by_filter": 4}
    fresh = good_evidence()
    searched = []

    monkeypatch.setattr("local_ai_search.evidence.MIN_SAVED_RESULTS", 1)
    monkeypatch.setattr(
        evidence, "latest_fresh_web_artifact_for_query",
        lambda query, *, max_age_seconds: Path("/tmp/exact.json"),
    )
    monkeypatch.setattr(
        evidence.local_search, "search_results",
        lambda query, *, limit: [{"source_type": "web_artifact", "raw_ref": "/tmp/old.json"}],
    )
    monkeypatch.setattr(
        evidence, "first_fresh_related_web_artifact",
        lambda results, *, query, max_age_seconds: Path("/tmp/old.json"),
    )
    monkeypatch.setattr(
        evidence, "load_evidence_from_local_search",
        lambda path, *, limit, max_chars: thinned,
    )

    def web_retrieve(query, *, limit, max_chars, paid=True):
        searched.append(query)
        return fresh

    monkeypatch.setattr(evidence, "_web_evidence_retrieve", web_retrieve)

    resolved = evidence.resolve_evidence(
        "When is the longest day of the year?", decision=IntentDecision("retrieve", "test")
    )

    assert searched == ["When is the longest day of the year?"]
    assert resolved is fresh


def test_a_saved_search_that_found_little_is_repeated(monkeypatch) -> None:
    """Regression: two wrong pages on "what is the 4th dimension?" stayed in
    use after the filter had learned to keep the right ones."""
    from pathlib import Path

    from local_ai_search import evidence

    one = good_evidence()["results"][0]

    def saved(count):
        results = [{**one, "rank": rank} for rank in range(1, count + 1)]
        monkeypatch.setattr(
            evidence, "load_evidence_from_local_search",
            lambda path, *, limit, max_chars: {**good_evidence(), "results": results},
        )
        return evidence._cached_evidence_load(Path("/tmp/x.json"), limit=5, max_chars=8000)

    assert len(saved(3)["results"]) == 3

    with pytest.raises(evidence.EvidenceError):
        saved(2)
