import pytest

from local_ai_search import sub_questions
from local_ai_search.sub_questions import (
    evidence_merge,
    plan_check,
    question_names,
    sub_question_evidence,
    time_critical,
)


def result(rank, url, snippet="text", title=None):
    return {"rank": rank, "title": title or f"title {rank}", "url": url, "snippet": snippet}


def package(results, *, status="fresh", source="web", paid=0, provider="tavily"):
    return {
        "retrieval_version": 1,
        "artifact_type": "web_search_results",
        "query": "q",
        "provider": provider if results else None,
        "fetched_at": "2026-12-24T00:00:00+00:00" if results else None,
        "results": results,
        "web_retrieval": {
            "status": status,
            "source": source,
            "provider": provider,
            "paid_searches": paid,
            "warnings": [],
        },
    }


# -- plan checks (cases from the planner experiment) --------------------------


def test_names_are_words_with_digits_dots_or_capitals():
    assert question_names(
        "is there a playable character in CK3 that may help explain Putin's invasion of Ukraine?"
    ) == {"CK3", "Putin", "Ukraine"}
    assert question_names("ollama vs llama.cpp") == {"llama.cpp"}
    assert question_names("What is the latest iPhone") == {"iPhone"}
    # The first word's capital is not a name, nor is "I".
    assert question_names("Where do I find oak trees?") == set()
    assert question_names("why did Putin’s army stop") == {"Putin"}


def test_plan_keeps_searches_that_stay_on_topic():
    kept, dropped = plan_check(
        "are people converting to windows 11",
        [
            "percentage of Windows 10 users upgrading to Windows 11",
            "Windows 11 adoption rate",
        ],
    )

    assert kept == [
        "percentage of Windows 10 users upgrading to Windows 11",
        "Windows 11 adoption rate",
    ]
    assert dropped == []


def test_plan_drops_drift_restating_duplicates_and_bad_lengths():
    kept, dropped = plan_check(
        "what franchise is concerned about winter coming",
        [
            "winter is coming game of thrones",
            "game of thrones season plot",
            "what franchise is concerned about winter coming",
            "Winter is coming Game of Thrones",
            "winter",
            "winter " * 11,
        ],
    )

    assert kept == ["winter is coming game of thrones"]
    assert [reason for _, reason in dropped] == [
        "no topic word from the question",
        "the question again",
        "duplicate",
        "1 words",
        "11 words",
    ]


def test_plan_keeps_at_most_three():
    kept, dropped = plan_check(
        "how do you use an abacus?",
        ["abacus addition", "abacus subtraction", "abacus multiplication", "abacus division"],
    )

    assert len(kept) == 3
    assert dropped == [["abacus division", "more than three"]]


def test_plan_that_loses_a_name_is_dropped():
    # qwen2.5:3b's CK3 plans never mention Ukraine.
    kept, dropped = plan_check(
        "is there a playable character in CK3 that may help explain Putin's invasion of Ukraine?",
        ["CK3 characters and their traits", "Putin's invasion influence on CK3 characters"],
    )

    assert kept == []
    assert dropped[0] == ["CK3 characters and their traits", "plan misses Ukraine"]


def test_names_match_without_case_or_punctuation():
    kept, _ = plan_check("ollama vs llama.cpp", ["ollama vs Llama CPP", "Llama CPP benchmarks"])

    assert kept == ["ollama vs Llama CPP", "Llama CPP benchmarks"]


def test_time_critical_questions():
    assert time_critical("What is the weather in Philadelphia today?")
    assert time_critical("what is the price of bitcoin")
    assert not time_critical("what franchise is concerned about winter coming")


# -- merging -------------------------------------------------------------------


def test_merge_keeps_the_original_first_then_takes_turns():
    merged = evidence_merge(
        [
            ("question", package([result(1, "https://a.com/1")])),
            ("search one", package([result(1, "https://b.com/1"), result(2, "https://b.org/2")])),
            ("search two", package([result(1, "https://c.com/1"), result(2, "https://c.org/2")])),
        ],
        max_sources=4,
        max_chars=4000,
    )

    assert [(item["rank"], item["url"], item["search"]) for item in merged] == [
        (1, "https://a.com/1", "question"),
        (2, "https://b.com/1", "search one"),
        (3, "https://c.com/1", "search two"),
        (4, "https://b.org/2", "search one"),
    ]


def test_merge_skips_repeated_urls_and_a_third_page_from_one_site():
    merged = evidence_merge(
        [
            ("question", package([result(1, "https://www.wiki.org/a")])),
            (
                "search",
                package(
                    [
                        result(1, "https://www.wiki.org/a"),
                        result(2, "https://wiki.org/b"),
                        result(3, "https://wiki.org/c"),
                        result(4, "https://other.com/d"),
                    ]
                ),
            ),
        ],
        max_sources=6,
        max_chars=4000,
    )

    assert [item["url"] for item in merged] == [
        "https://www.wiki.org/a",
        "https://wiki.org/b",
        "https://other.com/d",
    ]


def test_merge_shares_the_character_limit():
    long = "word " * 400
    merged = evidence_merge(
        [
            ("question", package([result(1, "https://a.com", long)])),
            ("search", package([result(1, "https://b.com", long), result(2, "https://c.com", long)])),
        ],
        max_sources=6,
        max_chars=1500,
    )

    assert len(merged) == 3
    total = sum(len(item["title"]) + len(item["url"]) + len(item["snippet"]) for item in merged)
    assert total <= 1500
    # Each gets a similar share rather than the first taking it all.
    assert min(len(item["snippet"]) for item in merged) > 400


# -- the split -----------------------------------------------------------------


def plan_with(monkeypatch, searches):
    asked = []
    monkeypatch.setattr(
        sub_questions.local_ai,
        "search_plan",
        lambda question: asked.append(question) or list(searches),
    )
    return asked


def split(question, evidence, fetch):
    return sub_question_evidence(
        question, evidence, fetch=fetch, min_sources=3, max_sources=6, max_chars=4000
    )


def no_fetch(search):
    pytest.fail(f"searched for {search!r}")


def test_enough_sources_are_not_split(monkeypatch):
    asked = plan_with(monkeypatch, ["should not run"])
    evidence = package([result(n, f"https://s{n}.com") for n in (1, 2, 3)])

    assert split("what is sqlite", evidence, no_fetch) is evidence
    assert asked == []


def test_time_critical_questions_are_not_split(monkeypatch):
    asked = plan_with(monkeypatch, ["philadelphia forecast"])
    evidence = package([])

    assert split("What is the weather in Philadelphia today?", evidence, no_fetch) is evidence
    assert asked == []


def test_failed_web_search_is_not_split(monkeypatch):
    asked = plan_with(monkeypatch, ["winter is coming game of thrones"])
    evidence = package([], status="unavailable")

    assert split("what franchise is concerned about winter coming", evidence, no_fetch) is evidence
    assert asked == []


def test_planner_unavailable_keeps_the_evidence(monkeypatch):
    def unavailable(question):
        raise RuntimeError("ollama is not running")

    monkeypatch.setattr(sub_questions.local_ai, "search_plan", unavailable)
    evidence = package([])

    assert split("what franchise is concerned about winter coming", evidence, no_fetch) is evidence


def test_thin_search_is_merged_with_sub_searches(monkeypatch):
    asked = plan_with(monkeypatch, ["winter is coming game of thrones", "game of thrones season plot"])
    fetched = []

    def fetch(search):
        fetched.append(search)
        return package(
            [result(1, "https://winteriscoming.net/hbo"), result(2, "https://hbo.com/got")],
            paid=1,
        )

    evidence = package([result(1, "https://franchise.com/a")], status="cached", source="related_cache")
    merged = split("what franchise is concerned about winter coming", evidence, fetch)

    assert asked == ["what franchise is concerned about winter coming"]
    # The drifting second search was dropped by the checks, not run.
    assert fetched == ["winter is coming game of thrones"]
    assert [item["search"] for item in merged["results"]] == [
        "what franchise is concerned about winter coming",
        "winter is coming game of thrones",
        "winter is coming game of thrones",
    ]
    info = merged["web_retrieval"]
    assert info["source"] == "sub_questions"
    assert info["status"] == "fresh"
    assert info["paid_searches"] == 1
    assert info["sub_searches"] == [
        {
            "search": "winter is coming game of thrones",
            "source": "web",
            "status": "fresh",
            "result_count": 2,
        }
    ]


def test_spelling_corrected_question_is_planned(monkeypatch):
    asked = plan_with(monkeypatch, [])
    evidence = package([])
    evidence["web_retrieval"]["searched_for"] = "what franchise is concerned about winter coming"

    split("what frantise is concerned about winter coming", evidence, no_fetch)

    assert asked == ["what franchise is concerned about winter coming"]


def test_sub_searches_that_find_nothing_new_keep_the_evidence(monkeypatch):
    plan_with(monkeypatch, ["Windows 11 adoption rate"])
    original = [result(1, "https://a.com")]
    evidence = package(original)

    kept = split("are people converting to windows 11", evidence, lambda search: package(original, paid=1))

    assert kept["results"] == original
    assert kept["web_retrieval"]["source"] == "web"
    # The attempt and its credit are still reported.
    assert kept["web_retrieval"]["paid_searches"] == 1
    assert kept["web_retrieval"]["sub_searches"][0]["search"] == "Windows 11 adoption rate"


def test_stale_sub_search_keeps_the_stale_status(monkeypatch):
    plan_with(monkeypatch, ["Windows 11 adoption rate"])

    merged = split(
        "are people converting to windows 11",
        package([result(1, "https://a.com")], status="cached", provider="discovery"),
        lambda search: package(
            [result(1, "https://b.com")], status="stale", provider="discovery+tavily"
        ),
    )

    assert merged["web_retrieval"]["status"] == "stale"
    # Not "discovery+discovery+tavily".
    assert merged["provider"] == merged["web_retrieval"]["provider"] == "discovery+tavily"


# -- wiring --------------------------------------------------------------------


def test_resolve_evidence_splits_a_thin_search(monkeypatch):
    from local_ai_search import evidence
    from local_ai_search.intent_gate import IntentDecision

    plan_with(monkeypatch, ["Windows 11 adoption rate"])
    monkeypatch.setattr(
        evidence,
        "_web_evidence_resolve",
        lambda query, *, limit, max_chars, paid: package([result(1, "https://a.com")]),
    )
    monkeypatch.setattr(evidence, "_exact_cached_evidence", lambda query, *, limit, max_chars: None)
    searched = []
    monkeypatch.setattr(
        evidence,
        "_related_or_searched_evidence",
        lambda query, *, limit, max_chars, paid: searched.append((query, paid))
        or package([result(1, "https://statcounter.com/w11")], paid=1),
    )

    resolved = evidence.resolve_evidence(
        "are people converting to windows 11",
        decision=IntentDecision("retrieve", "test"),
        paid=False,
    )

    assert searched == [("Windows 11 adoption rate", False)]
    assert [item["url"] for item in resolved["results"]] == [
        "https://a.com",
        "https://statcounter.com/w11",
    ]


def test_resolve_evidence_without_sub_questions(monkeypatch):
    from local_ai_search import evidence
    from local_ai_search.intent_gate import IntentDecision

    asked = plan_with(monkeypatch, ["Windows 11 adoption rate"])
    monkeypatch.setattr(evidence, "SUB_QUESTIONS", False)
    thin = package([result(1, "https://a.com")])
    monkeypatch.setattr(
        evidence, "_web_evidence_resolve", lambda query, *, limit, max_chars, paid: thin
    )

    resolved = evidence.resolve_evidence(
        "are people converting to windows 11",
        decision=IntentDecision("retrieve", "test"),
    )

    assert resolved is thin
    assert asked == []
