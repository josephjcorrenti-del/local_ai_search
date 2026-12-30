import pytest

from local_ai_search import evidence as evidence_module
from local_ai_search.figure_answer import evidence_quotes, figure_prompt
from local_ai_search.intent_gate import IntentDecision
from local_ai_search.last_sources import answering_passages, kind_added, last_answer_evidence

ASKED = "how many Iron Crosses are out there?"
IRON = [
    {"rank": 1, "title": "Iron Cross", "url": "https://en.wikipedia.org/wiki/Iron_Cross",
     "snippet": "The Iron Cross (German: Eisernes Kreuz) was a military decoration in the Kingdom of Prussia."},
    {"rank": 2, "title": "Knight's Cross", "url": "https://k.test/",
     "snippet": "Over 7,000 Knight's Crosses were awarded. In 1914 Iron Crosses came back."},
    {"rank": 4, "title": "History", "url": "https://h.test/",
     "snippet": "Approximately 5 million Iron Crosses of the lower grade were issued, as well as around [...]"},
]
LAST = {"question": "how do you get an Iron Cross?", "results": IRON, "web_retrieval": {"provider": "exa"}}
MILE = [
    {"rank": 1, "title": "Bannister breaks the 4-minute mile record", "url": "", "snippet": "The 4-minute mile record fell."},
    {"rank": 3, "title": "Roger Bannister", "url": "", "snippet": "Bannister held the record for exactly 46 days. It was 1954."},
]
STOOD = "how long did that record stand? (about: roger bannister mile)"


def test_a_count_of_the_same_thing_is_found():
    assert answering_passages(ASKED, IRON) == [
        (4, "Approximately 5 million Iron Crosses of the lower grade were issued, as well as around ...")
    ]


def test_a_duration_is_found_by_its_topic():
    assert answering_passages(STOOD, MILE) == [(3, "Bannister held the record for exactly 46 days.")]
    assert answering_passages(STOOD.replace("roger bannister mile", "eiffel tower paris"), MILE) == []


@pytest.mark.parametrize(
    "question",
    [
        "how many Silver Stars are out there?",
        "how many Iron Crosses are there now?",
        "who designed the Iron Cross?",
        "when was the Knight abolished?",
        "how much does an Iron Cross cost?",
    ],
)
def test_any_doubt_means_a_search(question):
    assert answering_passages(question, IRON) == []


def test_only_a_follow_up_uses_the_last_sources(monkeypatch):
    monkeypatch.setattr(evidence_module, "last_sources_get", lambda session: LAST)
    monkeypatch.setattr(evidence_module, "evidence_log", lambda *a, **k: None)
    monkeypatch.setattr(evidence_module, "SUB_QUESTIONS", False)
    searched = {"results": [], "web_retrieval": {}}
    monkeypatch.setattr(evidence_module, "_web_evidence_resolve", lambda *a, **k: searched)
    decision = IntentDecision("retrieve", "test")

    def resolve(**options):
        return evidence_module.resolve_evidence(ASKED, decision=decision, session_name="s", **options)

    assert resolve() is searched
    assert resolve(asked=ASKED) is searched
    found = resolve(asked="how many of them are out there?")
    assert [result["rank"] for result in found["results"]] == [4]
    assert found["web_retrieval"]["source"] == "last_answer"


def test_the_model_answers_from_the_sentence_found():
    evidence = last_answer_evidence(ASKED, LAST)
    prompt = figure_prompt(ASKED, evidence_quotes(ASKED, evidence))
    assert "Approximately 5 million Iron Crosses of the lower grade were issued" in prompt
    assert "Prussia" not in prompt


@pytest.mark.parametrize(
    ("question", "result", "added"),
    [
        ("who designed Iron Crosses?", IRON[0], " (about: military decoration)"),
        ("pictures of the Iron Cross", IRON[0], ""),
        ("who designed it? (about: iron cross)", IRON[0], ""),
        ("who designed Silver Stars?", IRON[0], ""),
        ("where did Roger Bannister live?",
         {"title": "Roger Bannister", "url": "https://en.wikipedia.org/wiki/Roger_Bannister",
          "snippet": "Sir Roger Bannister (23 March 1929 \u2013 3 March 2018) was an English neurologist."}, ""),
        ("how much sleep do cats need?",
         {"title": "Sleep", "url": "https://en.wikipedia.org/wiki/Sleep", "snippet": "Sleep is a state of rest."}, ""),
    ],
)
def test_a_name_gets_what_it_is(question, result, added):
    assert kind_added(question, {"results": [result]}) == question + added


def test_the_next_follow_up_has_all_sources_again():
    from local_ai_search import remarks

    remarks.last_sources_save("s", ASKED, "5 million [4]", last_answer_evidence(ASKED, LAST) or {})
    import json

    saved = json.loads(remarks._sources_path("s").read_text())
    assert [result["rank"] for result in saved["results"]] == [1, 2, 4]
