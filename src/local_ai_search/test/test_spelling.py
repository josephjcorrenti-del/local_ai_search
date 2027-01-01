from local_ai_search import spelling
from local_ai_search.spelling import Dictionary, corrections_apply, spelling_candidates

WORDS = [
    "what", "is", "concerned", "about", "winter", "coming", "franchise",
    "frantic", "franchises", "Francoise", "how", "high", "can", "a", "cat",
    "jump", "hinge", "run", "in", "best", "for", "gaming",
]
DICTIONARY = Dictionary(WORDS)


def test_candidates_are_unknown_words_with_lowercase_suggestions():
    candidates = spelling_candidates("what frantise is concerned about winter coming", DICTIONARY)

    # Names in the word list are never suggested.
    assert candidates == [("frantise", ["franchise", "frantic", "franchises"])]


def test_candidates_skip_names_tech_words_and_words_without_suggestions():
    assert spelling_candidates("how do I run qwen2.5:3b in Ollama", DICTIONARY) == []
    assert spelling_candidates("is phi3 better than llama.cpp", DICTIONARY) == []
    assert spelling_candidates("best Minecraft distro for gaming", DICTIONARY) == []
    # The first word may be capitalized and still be checked.
    assert spelling_candidates("Frantise winter", DICTIONARY)[0][0] == "Frantise"


def test_corrections_keep_only_a_chosen_suggestion():
    candidates = [("hihg", ["high", "hinge"]), ("jmup", ["jump"])]

    assert corrections_apply("how hihg can a cat jmup?", candidates, ["high", "jump"]) == (
        "how high can a cat jump?"
    )
    # A word the model made up is not a suggestion, so the word stays.
    assert corrections_apply("how hihg can a cat jmup?", candidates, ["height", "jmup"]) == (
        "how hihg can a cat jmup?"
    )
    # An answer of the wrong length is ignored.
    assert corrections_apply("how hihg", candidates, ["high"]) == "how hihg"


def test_correction_keeps_a_capital_and_whole_words():
    candidates = [("Frantise", ["franchise"])]

    assert corrections_apply("Frantise? frantises", candidates, ["franchise"]) == (
        "Franchise? frantises"
    )


def test_spelling_correct_asks_the_model_only_about_candidates(monkeypatch):
    asked = []

    def choose(question, words):
        asked.append(words)
        return ["franchise"]

    monkeypatch.setattr(spelling, "dictionary_load", lambda: DICTIONARY)
    monkeypatch.setattr(spelling.local_ai, "spelling_choose", choose)

    assert spelling.spelling_correct("what frantise is concerned about winter coming") == (
        "what franchise is concerned about winter coming"
    )
    assert asked == [[("frantise", ["franchise", "frantic", "franchises"])]]

    asked.clear()
    assert spelling.spelling_correct("how high can a cat jump") == "how high can a cat jump"
    assert asked == []


def test_spelling_correct_keeps_the_question_without_a_model_or_dictionary(monkeypatch):
    def unavailable(question, words):
        raise RuntimeError("ollama is not running")

    monkeypatch.setattr(spelling, "dictionary_load", lambda: DICTIONARY)
    monkeypatch.setattr(spelling.local_ai, "spelling_choose", unavailable)
    assert spelling.spelling_correct("what frantise is") == "what frantise is"

    monkeypatch.setattr(spelling, "dictionary_load", lambda: None)
    assert spelling.spelling_correct("what frantise is") == "what frantise is"


def test_web_evidence_searches_the_corrected_question(monkeypatch):
    from local_ai_search import evidence
    from local_ai_search.adapters.local_search import LocalSearchAdapterError
    from local_ai_search.intent_gate import IntentDecision

    looked_up = []
    searched = []

    def exact_cache_missing(query, *, max_age_seconds):
        looked_up.append(query)
        raise LocalSearchAdapterError("no exact cache")

    def related_missing(query, *, limit):
        raise LocalSearchAdapterError("no related cache")

    def web_retrieve(query, *, limit, max_chars, paid=True):
        searched.append(query)
        return {"query": query, "results": [], "web_retrieval": {"status": "zero_results", "warnings": []}}

    monkeypatch.setattr(evidence, "latest_fresh_web_artifact_for_query", exact_cache_missing)
    monkeypatch.setattr(evidence.local_search, "search_results", related_missing)
    monkeypatch.setattr(evidence, "_web_evidence_retrieve", web_retrieve)
    monkeypatch.setattr(evidence, "spelling_correct", lambda q: q.replace("frantise", "franchise"))

    resolved = evidence.resolve_evidence(
        "what frantise is concerned about winter coming",
        decision=IntentDecision("retrieve", "test"),
    )

    assert looked_up == [
        "what frantise is concerned about winter coming",
        "what franchise is concerned about winter coming",
    ]
    assert searched == ["what franchise is concerned about winter coming"]
    assert resolved["web_retrieval"]["searched_for"] == searched[0]


def test_answer_uses_the_corrected_question(monkeypatch):
    from local_ai_search import prompt_builder

    asked = []
    monkeypatch.setattr(
        prompt_builder.local_ai, "chat", lambda query, **kwargs: asked.append(query) or "answer"
    )
    evidence = {"results": [], "web_retrieval": {"status": "unavailable", "searched_for": "what franchise is"}}

    prompt_builder.run_query("what frantise is", evidence)
    prompt_builder.run_query("what frantise is", {"results": []})

    assert asked == ["what franchise is", "what frantise is"]


def test_only_words_the_user_typed_are_corrected(monkeypatch):
    """Regression: "ska", added from the conversation, was searched as "skate"."""
    monkeypatch.setattr(
        spelling, "dictionary_load", lambda: spelling.Dictionary(["skate", "sax", "with", "baritone"])
    )
    asked = []
    monkeypatch.setattr(
        spelling.local_ai, "spelling_choose",
        lambda q, words: asked.append(words) or [found[0] for _, found in words],
    )
    question = "any with a baritne sax? (about: ska bands)"

    corrected = spelling.spelling_correct(question, typed="any with a baritne sax?")

    assert corrected == "any with a baritone sax? (about: ska bands)"
    assert [word for word, _ in asked[0]] == ["baritne"]


PRESIDENTS = Dictionary([*WORDS, "president", "preside", "elected", "ejected", "was", "vice", "and", "the", "boomer", "marian"])


def test_a_slip_of_another_word_needs_no_model(monkeypatch):
    monkeypatch.setattr(spelling, "dictionary_load", lambda: PRESIDENTS)
    monkeypatch.setattr(spelling.local_ai, "spelling_choose", lambda *args: 1 / 0)

    for slip in ("presidemt", "presdent", "pressident", "presidnet"):
        assert spelling.spelling_correct(f"was the president elected vice {slip}?") == (
            "was the president elected vice president?"
        )

    # Words completed from the conversation stay as they were.
    question = "was the president elected vice presidemt"
    assert spelling.spelling_correct(question, typed="was he elected") == question


def test_what_is_no_slip_of_another_word():
    def elsewhere(question, word):
        return spelling.spelled_elsewhere(question, word, PRESIDENTS)

    assert elsewhere("is a boomer one of the boomers", "boomers") is None
    assert elsewhere("the president was presiding", "presiding") is None
    # Two words it could be, and short words.
    assert elsewhere("elected ejected emected", "emected") is None
    assert elsewhere("can a cat catt", "catt") is None


def test_the_model_is_asked_about_the_other_words(monkeypatch):
    asked = []
    monkeypatch.setattr(spelling, "dictionary_load", lambda: PRESIDENTS)
    monkeypatch.setattr(
        spelling.local_ai, "spelling_choose", lambda question, words: asked.append((question, words)) or ["franchise"]
    )
    assert spelling.spelling_correct("the president and presidemt of a frantise") == (
        "the president and president of a franchise"
    )
    assert [word for word, _ in asked[0][1]] == ["frantise"] and "presidemt" not in asked[0][0]
