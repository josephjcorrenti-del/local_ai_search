from datetime import datetime, timedelta, timezone

import pytest

from local_ai import memory
from local_ai_search import prompt_builder, remarks
from local_ai_search.intent_gate import decide_intent, is_closing
from local_ai_search.safety import (
    NOT_CALLED_SAFE,
    SAFETY_NOTE,
    burn_answer,
    calls_safe,
    hazard_answer,
    invented_quotes_removed,
    is_hazard,
    is_reassured,
    temperature_named,
    unbacked_safe_removed,
)

QUESTION = "will 136 degrees F burn my skin?"
TABLE = (
    "| Water Temperature (\u00b0C) | Time for a 3<sup>rd</sup> degree bum | ... | 70 | 1 second | "
    "| 65 | 2 seconds | | 60 | 5 seconds | | 55 | 30 seconds | | 50 | 5 minutes |"
)
BURNS = [{"rank": 1, "title": "Scald Burns", "url": "https://a.org/x", "snippet": TABLE}]
WEB = {"artifact_type": "web_search_results", "results": BURNS, "web_retrieval": {"status": "fresh"}}
GENES = "So i don't need genetic modifications to protect me.  good to know."


def said() -> dict:
    return {"artifact_type": "conversation", "results": []}


@pytest.fixture
def model(monkeypatch):
    """The model's next reply, saved in the session as local_ai does."""
    calls = []

    def chat(prompt, *, session_name=None, saved_prompt=None, **options):
        calls.append((prompt, options))
        memory.session_append("user", saved_prompt or prompt, session_name)
        memory.session_append("assistant", chat.reply, session_name)
        return chat.reply

    chat.calls = calls
    monkeypatch.setattr(prompt_builder.local_ai, "chat", chat)
    return chat


def burn_answered(model) -> None:
    answer = prompt_builder.run_query(QUESTION, dict(WEB), session_name="s")
    assert answer.startswith("Yes, 136 degrees F can burn you.") and model.calls == []


@pytest.mark.parametrize(
    "text",
    ["lol", "thanks!", "that's all i can think of.", "that's all for now", "I'm good",
     "nothing else, thanks", "good to know, thanks for the numbers", "gotta go"],
)
def test_closings(text) -> None:
    assert is_closing(text)
    assert decide_intent(text).route == "conversation"


@pytest.mark.parametrize(
    "text",
    ["hello", "that is all wrong", "that's it exactly, the red one", "is that all?",
     "I have to run a python script", "thanks, what about 140 degrees", "that was funny"],
)
def test_not_closings(text) -> None:
    assert not is_closing(text)


def test_a_goodbye_gets_no_question_back(model) -> None:
    model.reply = "Understood! Anything else on risk management?"
    assert prompt_builder.run_query("that's all i can think of.", said(), session_name="s") == (
        "Understood!"
    )
    assert model.calls[0][1]["history"] == "exclude"
    assert memory.session_load("s")["messages"][-1]["content"] == "Understood!"

    model.reply = "What would you like to talk about?"
    assert prompt_builder.run_query("lol", said(), session_name="s") == remarks.CLOSING_FALLBACK


def test_a_wrong_all_clear_is_answered_with_the_figures(model) -> None:
    burn_answered(model)
    shown = said()
    answer = prompt_builder.run_query(GENES, shown, session_name="s")

    assert model.calls == []
    assert answer.startswith("Careful")
    assert "55\u00b0C; Time for a 3rd degree burn: 30 seconds" in answer and "131 \u00b0F" in answer
    assert "5 seconds" in answer and "140 \u00b0F" in answer
    assert shown["results"] == BURNS
    assert memory.session_load("s")["messages"][-2]["content"] == GENES

    # Another remark after it is still about the same sources.
    again = prompt_builder.run_query("so it's fine to hold it then", said(), session_name="s")
    assert again == answer


def test_the_model_may_not_call_it_safe_in_a_remark(model) -> None:
    burn_answered(model)
    model.reply = "It is generally safe for skin exposure."
    answer = prompt_builder.run_query("that was a surprise", said(), session_name="s")
    assert answer.startswith("Careful") and "generally safe" not in answer


def test_a_conclusion_is_checked_against_the_sources(model) -> None:
    burn_answered(model)
    model.reply = "Yes, that is right [1]."
    shown = said()
    prompt_builder.run_query("So it takes a few seconds.", shown, session_name="s")
    asked, options = model.calls[0]
    assert "So it takes a few seconds." in asked and QUESTION in asked
    assert "Sources:" in options["orchestrator_context"] and options["citation_ranks"] == (1,)
    assert shown["results"] == BURNS
    assert memory.session_load("s")["messages"][-2]["content"] == "So it takes a few seconds."


def test_without_sources_a_conclusion_is_a_remark(model) -> None:
    model.reply = "Ha!"
    prompt_builder.run_query("So they were invited.", said(), session_name="s")
    assert model.calls[0][1]["orchestrator_context"] == prompt_builder.REMARK_PROMPT


def test_last_sources_are_only_for_the_conversation_they_came_from(model) -> None:
    burn_answered(model)
    now = datetime.now(timezone.utc)
    assert remarks.last_sources_get("s", now=now)["question"] == QUESTION
    assert remarks.last_sources_get("other", now=now) is None
    assert remarks.last_sources_get("s", now=now + timedelta(hours=3)) is None
    memory.session_clear("s")
    assert remarks.last_sources_get("s", now=now) is None


def test_the_evaluation_leaves_no_sources(model) -> None:
    model.reply = "Yes."
    for question in (QUESTION, "how hot is a sauna?"):
        prompt_builder.run_query(question, dict(WEB), session_name="s", history="exclude")

    assert not remarks._sources_path("s").exists()


@pytest.mark.parametrize(
    ("text", "concludes"),
    [("So they were invited by Penelope.", True), ("so I can hold it", True), (GENES, True),
     ("it was Zeus then", True), ("So I finally finished the book", False),
     ("so my cat did it again", False), ("I think they deserved it", False)],
)
def test_conclusions(text, concludes) -> None:
    assert remarks.is_conclusion(text) is concludes


def test_reassured() -> None:
    assert is_reassured("so it's fine to hold it in my hand then")
    assert is_reassured("I guess it won\u2019t hurt")
    assert not is_reassured("so it's not safe")
    assert not is_reassured("wow, that's hotter than i thought.")


def test_hazards() -> None:
    assert is_hazard(QUESTION) and is_hazard("is chocolate toxic to dogs?")
    assert not is_hazard("how many cities were burnt?")
    assert not is_hazard("what is the optimal temperature for coffee?")


def test_calls_safe() -> None:
    assert calls_safe("It is generally safe for skin.") and calls_safe("That will not burn you.")
    assert calls_safe("Coffee does not exceed a point where it would burn your skin.")
    assert not calls_safe("That does not mean it cannot burn you.")
    assert not calls_safe("It is not considered safe.")
    assert not calls_safe("To be safe, use a towel.")
    assert not calls_safe("Ask whether it is safe.")


def test_only_unbacked_safety_claims_are_removed() -> None:
    answer = "It can burn you [1]. Short contact is generally safe."
    assert unbacked_safe_removed(QUESTION, BURNS, answer) == (
        f"It can burn you [1].\n\n{NOT_CALLED_SAFE}"
    )
    backed = [{**BURNS[0], "snippet": "Up to 4 cups a day is considered safe."}]
    assert unbacked_safe_removed(QUESTION, backed, answer) == answer
    denied = [{**BURNS[0], "snippet": "This is not safe."}]
    assert unbacked_safe_removed(QUESTION, denied, answer) != answer
    assert unbacked_safe_removed("what is the best tea?", BURNS, answer) == answer


def test_that_is_the_temperature_of_the_last_answer(model) -> None:
    from local_ai_search.conversation import question_resolve

    coffee = "The best drinking temperature is 136 degrees F (57.8 degrees C) [1]."
    assert temperature_named("will that burn my skin?", coffee) == QUESTION
    assert temperature_named("will 150F burn it?", coffee) is None
    assert temperature_named("is that hot?", coffee) is None
    assert temperature_named("will that burn my skin?", "Coffee is hot.") is None

    model.reply = coffee
    found = {**WEB, "results": [{**BURNS[0], "snippet": "Best at 136 degrees F (57.8 degrees C)."}]}
    prompt_builder.run_query("best coffee temperature?", found, session_name="s")
    asked = "will that burn my skin?"
    question, decision = question_resolve(asked, decide_intent(asked), "s")
    assert question == QUESTION and decision.route == "retrieve"


def test_hazards_get_a_note_unless_a_source_says_safe() -> None:
    assert SAFETY_NOTE in prompt_builder.build_prompt(QUESTION, dict(WEB))
    safe = {**WEB, "results": [{**BURNS[0], "snippet": "This is safe."}]}
    assert SAFETY_NOTE not in prompt_builder.build_prompt(QUESTION, safe)
    assert SAFETY_NOTE not in prompt_builder.build_prompt("what is a square?", dict(WEB))


def test_invented_quotes_are_removed() -> None:
    real = 'It says "| 60 | 5 seconds | | 55 | 30 seconds |" in a table.'
    made_up = '[1] states: "| 60 | 5 seconds | | 58 | under 1 minute |"'
    assert invented_quotes_removed(BURNS, f"{real}\n{made_up}") == real


def test_the_figures_come_first_in_an_answer_about_harm() -> None:
    answer = hazard_answer(QUESTION, BURNS, "It can burn you [1].")
    assert answer.startswith("The closest figures in the sources:")
    assert "5 seconds" in answer and answer.endswith("It can burn you [1].")
    assert hazard_answer(QUESTION, BURNS, "It is safe.").count("closest figures") == 1
    assert hazard_answer("is 136F good for coffee?", BURNS, "Yes.") == "Yes."


def test_burns_are_settled_by_a_time_at_or_below_the_temperature() -> None:
    answer = burn_answer(QUESTION, BURNS)
    assert "30 seconds" in answer and "5 seconds" in answer
    # Only hotter figures, no body, another question: the model answers.
    hotter = [{**BURNS[0], "snippet": "Water at 60\u00b0C burns skin in 5 seconds."}]
    assert burn_answer(QUESTION, hotter) is None
    assert burn_answer("will 136F burn paper?", BURNS) is None
    assert burn_answer("how do I treat a 136F burn on my hand?", BURNS) is None
    assert burn_answer("will that burn my skin?", BURNS) is None


def test_another_unit_is_worked_out_by_code(model) -> None:
    from local_ai_search.conversation import question_resolve

    found = {**WEB, "results": [{**BURNS[0], "snippet": "Best at 136 degrees F."}]}
    model.reply = "Best at 136 degrees F [1]."
    prompt_builder.run_query("what temperature is coffee?", found, session_name="s")
    model.reply = "Kelvin is used in science."

    for asked in ("I use kelvin", "what is that in kelvin?"):
        question, decision = question_resolve(asked, decide_intent(asked), "s")
        assert (question, decision.route) == (asked, "conversation")

    remark = {"artifact_type": "conversation", "results": []}
    assert prompt_builder.run_query("I use kelvin", remark, session_name="s") == (
        "The same with the temperatures in kelvin:\n\nBest at 136 degrees F (331 K) [1]."
    )
    assert remark["results"]
