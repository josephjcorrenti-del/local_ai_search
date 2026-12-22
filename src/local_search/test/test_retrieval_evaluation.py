"""Retrieval-only evaluation: relevance, source hints, credit cap, record."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from local_search import retrieval_evaluation as evaluation
from local_search.provider_contract import SearchProviderResult
from local_search.provider_usage import ProviderUsageLedger
from local_search.retrieval_chain import ProviderAttempt, RetrievalResult
from local_search.retrieval_evaluation import (
    EvaluationQuestion,
    host_matches,
    questions_load,
    questions_select,
    result_relevance,
    retrieval_evaluation_run,
    run_record_save,
    source_hints,
)

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


class FakeProvider:
    def __init__(self, name: str, credits_per_search: int = 1) -> None:
        self.name = name
        self.credits_per_search = credits_per_search


def question_make(
    question_id: str,
    text: str = "how does the debt snowball method compare to the avalanche method",
    *,
    needs_web: bool = True,
    good: tuple[str, ...] = ("Fidelity",),
    bad: tuple[str, ...] = ("Instagram",),
) -> EvaluationQuestion:
    return EvaluationQuestion(
        id=question_id,
        question=text,
        categories=("stable",),
        freshness_critical=False,
        needs_web=needs_web,
        good_sources=good,
        bad_sources=bad,
    )


def result_make(query: str, items: list[tuple[str, str, str]], provider: str = "discovery") -> RetrievalResult:
    return RetrievalResult(
        query=query,
        status="fresh",
        provider=provider,
        results=tuple(SearchProviderResult(title=t, url=u, snippet=s) for t, u, s in items),
        fetched_at=NOW,
        coverage="familiar",
        attempts=(ProviderAttempt(provider=provider, outcome="results"),),
    )


# --- source hints ----------------------------------------------------------


def test_source_hints_take_domains_and_one_word_names():
    hints = source_hints(
        [
            "FIFA (fifa.com)",
            "Instagram",
            "python.org/downloads",
            "established news organizations (AP, Reuters, BBC)",
        ]
    )

    assert hints == frozenset({"fifa.com", "instagram", "python.org"})


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.instagram.com/p/abc", True),
        ("https://fifa.com/en/news", True),
        ("https://www.fifa.com/en/news", True),
        ("https://notfifa.com/", False),
        ("https://example.com/instagram-tips", False),
        ("not a url", False),
    ],
)
def test_host_matches(url, expected):
    assert host_matches(url, frozenset({"instagram", "fifa.com"})) is expected


# --- relevance -------------------------------------------------------------


def test_result_relevance_rejects_page_that_only_mentions_pets():
    relevant, covered, needed = result_relevance(
        "how many presidents had pets?",
        "Springtails as pets",
        "Springtails are tiny insects some people keep as pets.",
    )

    assert not relevant
    assert (covered, needed) == (1, 2)


def test_result_relevance_accepts_matching_snippet():
    relevant, covered, needed = result_relevance(
        "how many presidents had pets?",
        "Presidential pets",
        "Most U.S. presidents kept pets in the White House.",
    )

    assert relevant
    assert (covered, needed) == (2, 2)


# --- question file ---------------------------------------------------------


def test_questions_load_reads_repository_question_set():
    questions = questions_load()

    assert len(questions) >= 20
    assert any(question.id == "presidents-pets" for question in questions)


def test_questions_load_rejects_malformed_file(tmp_path):
    path = tmp_path / "questions.json"
    path.write_text(json.dumps({"questions": [{"question": "no id"}]}), encoding="utf-8")

    with pytest.raises(ValueError):
        questions_load(path)


def test_questions_select_keeps_file_order_and_rejects_unknown_ids():
    questions = [question_make("a"), question_make("b"), question_make("c")]

    assert [q.id for q in questions_select(questions, ["c", "a"])] == ["a", "c"]
    assert questions_select(questions, None) == questions

    with pytest.raises(ValueError, match="nope"):
        questions_select(questions, ["nope"])


# --- run -------------------------------------------------------------------


def run_with_fakes(
    tmp_path: Path,
    questions: list[EvaluationQuestion],
    *,
    max_credits: int,
    use_cache: bool = True,
    fail_ids: set[str] = frozenset(),
):
    usage_path = tmp_path / "provider_usage.json"
    ledger = ProviderUsageLedger(usage_path)
    calls: list[dict] = []

    def providers_build(config_path, *, usage_path):
        return [FakeProvider("discovery"), FakeProvider("tavily", credits_per_search=1)]

    def retrieve_fn(query, providers, **kwargs):
        names = [provider.name for provider in providers]
        calls.append({"query": query, "providers": names, **kwargs})

        if query in fail_ids:
            raise RuntimeError("boom")

        tavily = next((p for p in providers if p.name == "tavily"), None)
        calls[-1]["tavily_skip"] = (
            tavily.skip_reason(freshness_critical=False) if tavily else "absent"
        )

        if tavily is not None and calls[-1]["tavily_skip"] is None:
            ledger.record("tavily", 1, NOW)
            return result_make(
                query,
                [
                    ("Snowball vs avalanche", "https://www.fidelity.com/a", "The debt snowball method compared with the avalanche method."),
                    ("Money tips", "https://www.instagram.com/p/x", "Follow for more."),
                ],
                provider="tavily",
            )

        return RetrievalResult(query=query, status="zero_results")

    record = retrieval_evaluation_run(
        questions,
        max_credits=max_credits,
        use_cache=use_cache,
        usage_path=usage_path,
        providers_build=providers_build,
        retrieve_fn=retrieve_fn,
        clock=lambda: NOW,
    )
    return record, calls


def test_run_stops_offering_tavily_at_the_credit_cap(tmp_path):
    questions = [question_make(f"q{i}", text=f"debt snowball avalanche {i}") for i in range(3)]

    record, calls = run_with_fakes(tmp_path, questions, max_credits=1)

    # Tavily stays in the chain so its cached results can still be used,
    # but declines new searches once the cap is reached.
    assert all(call["providers"] == ["discovery", "tavily"] for call in calls)
    assert [call["tavily_skip"] for call in calls] == [
        None,
        "evaluation credit cap reached",
        "evaluation credit cap reached",
    ]
    assert [entry["credits_used"] for entry in record["questions"]] == [1, 0, 0]
    assert [entry["tavily_allowed"] for entry in record["questions"]] == [True, False, False]
    assert record["summary"]["credits_used"] == 1


def test_run_with_zero_cap_never_offers_tavily(tmp_path):
    record, calls = run_with_fakes(tmp_path, [question_make("q")], max_credits=0)

    assert calls[0]["tavily_skip"] == "evaluation credit cap reached"
    assert record["summary"]["credits_used"] == 0


def test_run_scores_relevance_and_sources(tmp_path):
    record, _ = run_with_fakes(tmp_path, [question_make("debt")], max_credits=5)
    entry = record["questions"][0]

    assert entry["result_count"] == 2
    assert entry["relevant_count"] == 1
    assert entry["good_source_count"] == 1
    assert entry["bad_source_count"] == 1
    assert [item["relevant"] for item in entry["results"]] == [True, False]
    assert record["summary"]["irrelevant_results_returned"] == ["debt"]


def test_run_passes_question_freshness_and_min_results(tmp_path):
    _, calls = run_with_fakes(tmp_path, [question_make("q")], max_credits=0)

    assert calls[0]["freshness_critical"] is False
    assert calls[0]["min_results"] >= 1


def test_run_uses_shared_cache_by_default_and_throwaway_cache_when_disabled(tmp_path):
    _, cached_calls = run_with_fakes(tmp_path, [question_make("q")], max_credits=0)
    _, uncached_calls = run_with_fakes(
        tmp_path, [question_make("q")], max_credits=0, use_cache=False
    )

    assert cached_calls[0]["cache"] is None
    assert uncached_calls[0]["cache"] is not None


def test_run_records_errors_and_continues(tmp_path):
    questions = [question_make("bad", text="explode"), question_make("good")]

    record, calls = run_with_fakes(
        tmp_path, questions, max_credits=0, fail_ids={"explode"}
    )

    assert len(calls) == 2
    assert record["questions"][0]["status"] == "error"
    assert "boom" in record["questions"][0]["error"]
    assert record["questions"][1]["status"] == "zero_results"


def test_summary_lists_web_questions_without_relevant_results(tmp_path):
    questions = [
        question_make("needs-web"),
        question_make("model-knows", needs_web=False),
    ]

    record, _ = run_with_fakes(tmp_path, questions, max_credits=0)

    assert record["summary"]["needs_web_without_relevant"] == ["needs-web"]


def test_run_rejects_negative_cap(tmp_path):
    with pytest.raises(ValueError):
        run_with_fakes(tmp_path, [question_make("q")], max_credits=-1)


def test_run_record_save_names_file_by_start_time(tmp_path):
    record, _ = run_with_fakes(tmp_path, [question_make("q")], max_credits=0)

    path = run_record_save(record, tmp_path / "evaluation")

    assert path.name == "retrieval_20261221120000.json"
    assert json.loads(path.read_text(encoding="utf-8"))["summary"]["questions"] == 1


# --- CLI -------------------------------------------------------------------


def test_cli_rejects_unknown_question_id(monkeypatch, capsys):
    from local_search import cli

    monkeypatch.setattr("sys.argv", ["local-search", "eval-retrieval", "--only", "nope"])

    assert cli.main() == 2
    assert "unknown evaluation question id" in capsys.readouterr().out


def test_cli_runs_and_saves_record(monkeypatch, tmp_path, capsys):
    from local_search import cli

    def fake_run(questions, **kwargs):
        assert [q.id for q in questions] == ["cat-legs"]
        assert kwargs["max_credits"] == 3
        assert kwargs["use_cache"] is False
        return {
            "started_at": NOW.isoformat(),
            "summary": {
                "relevant_results": 0,
                "results": 0,
                "bad_source_results": 0,
                "credits_used": 0,
                "median_elapsed_ms": 1,
                "needs_web_without_relevant": [],
            },
            "questions": [],
        }

    monkeypatch.setattr(evaluation, "retrieval_evaluation_run", fake_run)
    monkeypatch.setattr(evaluation, "EVALUATION_DIR", tmp_path)
    monkeypatch.setattr(
        evaluation,
        "run_record_save",
        lambda record: run_record_save(record, tmp_path),
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "local-search",
            "eval-retrieval",
            "--only",
            "cat-legs",
            "--max-credits",
            "3",
            "--no-cache",
        ],
    )

    assert cli.main() == 0
    assert (tmp_path / "retrieval_20261221120000.json").exists()
    assert "run record" in capsys.readouterr().out


def test_capped_provider_defers_to_inner_skip_reason_and_search():
    class Inner:
        name = "tavily"
        requires_network = True
        coverage = "general"
        credits_per_search = 2

        def skip_reason(self, *, freshness_critical):
            return None if freshness_critical else "reserve"

        def search(self, query, *, limit):
            return ("searched", query, limit)

    allowed = {"value": True}
    capped = evaluation.CreditCappedProvider(Inner(), lambda: allowed["value"])

    assert capped.skip_reason(freshness_critical=True) is None
    assert capped.skip_reason(freshness_critical=False) == "reserve"
    assert capped.search("q", limit=3) == ("searched", "q", 3)
    assert capped.credits_per_search == 2
    assert capped.coverage == "general"

    allowed["value"] = False
    assert capped.skip_reason(freshness_critical=True) == "evaluation credit cap reached"


def test_capped_run_still_uses_cached_tavily_results_with_real_chain(tmp_path):
    """After the cap, cached paid results are reused and no credit is spent."""
    from local_search.outcome_cache import OutcomeCache
    from local_search.provider_contract import SearchProviderResponse
    from local_search.provider_state import ProviderStateStore
    from local_search.retrieval_chain import retrieve

    usage_path = tmp_path / "provider_usage.json"
    ledger = ProviderUsageLedger(usage_path)
    searches: list[str] = []

    class Discovery:
        name = "discovery"
        requires_network = False
        coverage = "familiar"

        def search(self, query, *, limit):
            return SearchProviderResponse(self.name, query, "zero_results")

    class Paid:
        name = "tavily"
        requires_network = False
        coverage = "general"
        credits_per_search = 1

        def search(self, query, *, limit):
            searches.append(query)
            ledger.record(self.name, 1, NOW)
            return SearchProviderResponse(
                self.name,
                query,
                "results",
                results=(
                    SearchProviderResult(
                        title="Snowball vs avalanche",
                        url="https://www.fidelity.com/a",
                        snippet="The debt snowball method compared with the avalanche method.",
                    ),
                    SearchProviderResult(
                        title="Avalanche or snowball",
                        url="https://www.navyfederal.org/b",
                        snippet="Debt avalanche method versus the snowball method.",
                    ),
                ),
            )

    shared_cache = OutcomeCache(tmp_path / "cache.json")

    def retrieve_fn(query, providers, **kwargs):
        kwargs["cache"] = kwargs["cache"] or shared_cache
        return retrieve(
            query,
            providers,
            now=NOW,
            state_store=ProviderStateStore(tmp_path / "state.json"),
            artifact_dir=tmp_path / "web",
            indexer=lambda path: {"status": "indexed"},
            stale_lookup=lambda lookup_query: None,
            **kwargs,
        )

    def run(max_credits):
        return retrieval_evaluation_run(
            [question_make("debt")],
            max_credits=max_credits,
            usage_path=usage_path,
            providers_build=lambda config_path, *, usage_path: [Discovery(), Paid()],
            retrieve_fn=retrieve_fn,
            clock=lambda: NOW,
        )

    first = run(max_credits=5)["questions"][0]
    second = run(max_credits=0)["questions"][0]

    assert len(searches) == 1
    assert (first["status"], first["provider"], first["credits_used"]) == ("fresh", "tavily", 1)
    assert (second["status"], second["provider"], second["credits_used"]) == ("cached", "tavily", 0)
    assert second["relevant_count"] == 2
