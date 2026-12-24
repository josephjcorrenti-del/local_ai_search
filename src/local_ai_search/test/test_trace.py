import json
from types import SimpleNamespace

from local_ai_search import evidence, trace


def _logged_events(log_dir):
    path = log_dir / "local_ai_search.log"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_evidence_used_for_a_question_is_logged(monkeypatch, test_run_logs):
    cached = {
        "query": "how high can cats jump",
        "artifact_path": "/data/search_cats.json",
        "results": [{"rank": 1, "title": "Cat jumping", "url": "https://cats.test/jump"}],
        "web_retrieval": {"status": "cached", "source": "related_cache", "provider": "tavily",
                          "fetched_at": "2026-12-22T10:00:00+00:00", "warnings": []},
    }
    monkeypatch.setattr(evidence, "_web_evidence_resolve", lambda query, **kwargs: cached)
    decision = SimpleNamespace(needs_retrieval=True, route="web", reason="factual question")

    evidence.resolve_evidence("How high can a cat jump?", decision=decision)

    event = next(e for e in _logged_events(test_run_logs) if e["event"] == "answer.evidence")
    assert event["details"]["query"] == "How high can a cat jump?"
    assert event["details"]["source"] == "related_cache"
    assert event["details"]["search_query"] == "how high can cats jump"
    assert event["details"]["results"] == [
        {"rank": 1, "title": "Cat jumping", "url": "https://cats.test/jump"}
    ]


def test_trace_explains_cached_evidence_with_the_search_that_saved_it(monkeypatch, test_run_logs):
    """A cached answer is traced to the search that saved its evidence."""
    test_run_logs.mkdir(parents=True, exist_ok=True)
    rows = [
        {"event": "answer.evidence", "ts": "t1", "details": {"query": "How high can a cat jump?",
         "source": "web", "results": []}},
        {"event": "answer.evidence", "ts": "t2", "details": {
            "query": "how high can a  CAT jump?", "route": "web", "reason": "factual",
            "source": "related_cache", "search_query": "cat jumping height",
            "provider": "tavily", "fetched_at": "f", "warnings": [],
            "results": [{"rank": 1, "title": "Cat jumping", "url": "https://cats.test/jump"}]}},
    ]
    (test_run_logs / "local_ai_search.log").write_text(
        "\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8"
    )
    searched = []
    monkeypatch.setattr(
        trace.local_search, "trace", lambda query: searched.append(query) or "Web search: ..."
    )

    text = trace.trace_text("How high can a cat jump?")

    assert searched == ["cat jumping height"]
    assert "evidence: saved evidence from a related earlier search" in text
    assert 'saved by the search for: "cat jumping height"' in text
    assert "  [1] Cat jumping" in text
    assert text.endswith("Web search: ...")


def test_trace_without_logged_evidence_falls_back_to_the_search(monkeypatch, test_run_logs):
    monkeypatch.setattr(trace.local_search, "trace", lambda query: f"search for {query}\n")

    text = trace.trace_text("abacus")

    assert text.startswith('No answer for "abacus" was logged')
    assert text.endswith("search for abacus")


def test_no_sources_are_reported_plainly():
    lines = trace.evidence_lines({"ts": "t", "details": {"query": "q", "source": "web", "results": []}})

    assert "  none: the model answered from its own knowledge" in lines


def test_trace_shows_sub_question_searches_and_which_found_each_source():
    lines = trace.evidence_lines(
        {
            "ts": "t",
            "details": {
                "query": "what franchise is concerned about winter coming",
                "source": "sub_questions",
                "search_query": "what franchise is concerned about winter coming",
                "sub_searches": [
                    {"search": "winter is coming game of thrones", "source": "web",
                     "status": "fresh", "result_count": 2},
                ],
                "results": [
                    {"rank": 1, "title": "HBO", "url": "https://hbo.com",
                     "search": "winter is coming game of thrones"},
                ],
            },
        }
    )

    assert "  evidence: too few sources; merged with the searches below" in lines
    assert '    "winter is coming game of thrones": 2 sources (a new web search)' in lines
    assert '      found by: "winter is coming game of thrones"' in lines
    # The original search is not shown as a cache that saved the evidence.
    assert not any("saved by the search for" in line for line in lines)
