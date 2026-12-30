import pytest

from local_ai_search import prompt_builder
from local_ai_search.recipe_answer import recipe_answer

QUESTION = "how do i make chocolate chip cookies?"
RECIPE = (
    "[Recipe on this page: Chewy Cookies]\nMakes: 16 cookies\nIngredients:\n- 1/2 cup sugar\n- 1 egg\n"
    "Steps:\n1. Mix.\n2. Bake for 13 minutes.\n[End of recipe]"
)


def sources(text=RECIPE):
    return [
        {"rank": 1, "title": "Chewy Cookies", "url": "https://www.a.test/x", "snippet": text},
        {"rank": 2, "title": "Best Cookies Recipe", "url": "https://b.test/", "snippet": "2 eggs"},
    ]


def test_the_recipe_is_given_as_the_page_has_it():
    assert recipe_answer(QUESTION, sources()) == (
        "**Chewy Cookies** [1]\n\nMakes: 16 cookies\n\n### Ingredients\n- 1/2 cup sugar\n- 1 egg\n\n"
        "### Steps\n1. Mix.\n2. Bake for 13 minutes.\n\n"
        "This is the whole recipe as a.test gives it [1].\n\nOther recipes: Best Cookies Recipe [2]."
    )


@pytest.mark.parametrize("text", [RECIPE[:-30] + "...", "Ingredients: 1 egg"])
def test_a_recipe_cut_off_is_not_used(text):
    assert recipe_answer(QUESTION, sources(text)) is None


def test_other_questions_do_not_get_a_recipe():
    assert recipe_answer("do i chill the dough?", sources()) is None


def test_the_model_is_not_asked(monkeypatch):
    saved = []
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda *a, **k: pytest.fail("asked"))
    monkeypatch.setattr(prompt_builder, "fixed_answer_record", lambda *a, **k: saved.append(a[2]))
    evidence = {"artifact_type": "web_search_results", "results": sources()}
    assert prompt_builder.run_query(QUESTION, evidence) == saved[0]
    assert "- 1/2 cup sugar" in saved[0]


def test_without_a_whole_recipe_the_fullest_source_is_quoted(monkeypatch):
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda *a, **k: pytest.fail("asked"))
    monkeypatch.setattr(prompt_builder, "fixed_answer_record", lambda *a, **k: None)
    results = sources("3 eggs")
    results[1]["snippet"] = (
        "Chocolate chip cookies ## Ingredients - 1 cup flour - 2 tbsp sugar [...] ## Directions 1. Preheat it. 2. Stir."
    )
    answer = prompt_builder.run_query(QUESTION, {"artifact_type": "web_search_results", "results": results})
    assert answer == (
        "I found no page with a complete recipe that I can read. This is what b.test says, in its own words [2]. "
        "Parts may be missing, so check the page before you start:\n\n> Chocolate chip cookies\n"
        ">\n> **Ingredients**\n> - 1 cup flour\n> - 2 tbsp sugar\n>\n> ...\n>\n> **Directions**\n"
        "> 1. Preheat it.\n> 2. Stir."
    )


@pytest.mark.parametrize(
    ("query", "text"),
    [
        ("who invented cookies?", "1 cup 2 cups 3 cups, bake, stir, whisk cookies"),
        (QUESTION, "1 egg"),
        # Not what was asked for.
        ("how do i make cookies without eggs?", "1 cup 2 cups 3 cups, bake, stir, whisk cookies"),
        ("how do i make a python virtual environment?", "Run python -m venv for a virtual environment."),
    ],
)
def test_the_model_answers_when_no_source_tells_how(query, text):
    assert recipe_answer(query, sources(text)) is None
