import json

import pytest

from local_search.provider_contract import SearchProviderResult
from local_search.recipes import dish_words, is_for_dish, recipe_add, recipe_get
from local_search.web_page import FetchedResource, WebFetchError

QUESTION = "how do i make chocolate chip cookies?"
DATA = {
    "@type": ["Recipe"],
    "name": "Chewy Chocolate Chip Cookies",
    "recipeYield": ["16", "16 cookies"],
    "recipeIngredient": ["2 and 1/4 cups flour\u00a0(spooned &amp; leveled)", " ", "1/2 cup sugar"],
    "recipeInstructions": [
        {"@type": "HowToSection", "name": "Dough", "itemListElement": [
            {"@type": "HowToStep", "text": "Mix <b>all</b>."}]},
        {"@type": "HowToStep", "text": "Bake for 13 minutes."},
    ],
}


def page(data=DATA):
    return f'<script type="application/ld+json" class="x">{json.dumps({"@graph": [{"@type": "WebPage"}, data]})}</script>'


def result(url, title="Cookies recipe"):
    return SearchProviderResult(title=title, url=url, snippet="2 eggs ... 1 cup of flour")


def fetcher_for(pages):
    def fetcher(url, **kwargs):
        if url.endswith("/robots.txt"):
            body = ""
        elif url in pages:
            body = pages[url]
        else:
            raise WebFetchError("forbidden", status=403)
        return FetchedResource(url=url, media_type="text/html", content_type="", body=body.encode())

    return fetcher


def test_the_whole_recipe_goes_first():
    first, second = result("https://a.test/"), result("https://b.test/")
    added = recipe_add(QUESTION, [first, second], fetcher=fetcher_for({"https://b.test/": page()}))
    assert added[1] is first
    assert added[0].url == "https://b.test/"
    assert added[0].snippet == (
        "[Recipe on this page: Chewy Chocolate Chip Cookies]\nMakes: 16 cookies\n"
        "Ingredients:\n- 2 and 1/4 cups flour (spooned & leveled)\n- 1/2 cup sugar\n"
        "Steps:\n1. Mix all.\n2. Bake for 13 minutes.\n[End of recipe]"
    )


@pytest.mark.parametrize(
    "change",
    [
        {"recipeIngredient": ["1 egg"]},
        {"recipeInstructions": "Mix."},
        {"name": "Chocolate Chip Cookies Seasoning"},
        {"name": "Oat Cookies"},
        {"recipeInstructions": ["Stir. " * 1000, "Bake."]},
    ],
)
def test_incomplete_long_or_other_recipes_are_not_used(change):
    results = (result("https://a.test/"),)
    fetcher = fetcher_for({"https://a.test/": page({**DATA, **change})})
    assert recipe_add(QUESTION, results, fetcher=fetcher) == results


def test_steps_written_as_one_text_are_split():
    recipe = recipe_get(page({**DATA, "recipeInstructions": "<ol><li>Mix.</li><li>Bake.</li></ol>"}))
    assert recipe.steps == ("Mix.", "Bake.")
    assert recipe_get('<script type="application/ld+json">{broken</script>') is None


def test_the_short_version_and_stray_marks_are_left_out():
    short = {"@type": "HowToSection", "name": "ABBREVIATED RECIPE", "itemListElement": ["All at once."]}
    recipe = recipe_get(page({
        **DATA,
        "recipeIngredient": ["4 garlic cloves (, minced)", "1 tsp salt ((halve it))"],
        "recipeInstructions": [short, "Mix.", "Bake."],
    }))
    assert recipe.steps == ("Mix.", "Bake.")
    assert recipe.ingredients == ("4 garlic cloves (minced)", "1 tsp salt (halve it)")


def test_pages_are_read_only_for_food():
    def fetcher(url, **kwargs):
        raise AssertionError("read")

    code = (SearchProviderResult(title="venv docs", url="https://p.test/", snippet="Run python -m venv."),)
    assert recipe_add("how do i make a python virtual environment?", code, fetcher=fetcher) == code
    cookies = (result("https://a.test/"),)
    assert recipe_add("who invented chocolate chip cookies?", cookies, fetcher=fetcher) == cookies


@pytest.mark.parametrize(
    ("query", "words"),
    [
        (QUESTION, {"chocolate", "chip", "cooky"}),
        ("What is a good recipe for beef stew?", {"beef", "stew"}),
        ("chili recipe", {"chili"}),
        ("can you give me an easy pancake recipe", {"pancake"}),
        ("how to cook rice", {"rice"}),
        ("how long do i bake cookies?", set()),
        ("recipes", set()),
    ],
)
def test_the_dish(query, words):
    assert dish_words(query) == words


@pytest.mark.parametrize(
    ("name", "fits"),
    [
        ("Best Chili Recipe", True),
        ("Beef Chili with Beans", True),
        ("Homemade Chili Seasoning", False),
        ("Chicken Soup", False),
    ],
)
def test_the_recipe_makes_the_dish(name, fits):
    assert is_for_dish(recipe_get(page({**DATA, "name": name})), {"chili"}) is fits
