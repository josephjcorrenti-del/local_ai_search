import json

import pytest

from local_search.provider_contract import SearchProviderResult
from local_search.recipes import dish_words, is_for_dish, recipe_add, recipe_get, recipe_query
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


def test_the_plainest_kind_goes_first():
    pages = {
        "https://a.test/": page({**DATA, "name": "Banana Bread"}),
        "https://b.test/": page({**DATA, "name": "Soft White Bread Recipe"}),
    }
    results = [result(url, "Bread recipe") for url in pages]
    added = recipe_add("how do i bake bread?", results, fetcher=fetcher_for(pages))
    assert [item.url for item in added] == ["https://b.test/", "https://a.test/"]


def test_without_a_recipe_one_more_search_is_made():
    asked = []
    results = [result(f"https://{name}.test/") for name in "abc"]

    def search(words):
        asked.append(words)
        return [result("https://d.test/"), result("https://e.test/")]

    added = recipe_add(QUESTION, results, search=search, fetcher=fetcher_for({"https://e.test/": page()}))
    assert asked == ["chocolate chip cookies recipe"]
    assert [item.url for item in added] == ["https://e.test/", "https://a.test/", "https://b.test/"]
    assert recipe_add(QUESTION, results, search=search, fetcher=fetcher_for({})) == tuple(results)
    # A page with one, or too little about food: no other search.
    asked.clear()
    recipe_add(QUESTION, results, search=search, fetcher=fetcher_for({"https://a.test/": page()}))
    recipe_add(QUESTION, results[:1], search=search, fetcher=fetcher_for({}))
    assert asked == []


def test_the_other_search_has_other_words():
    assert recipe_query("how do i bake bread?") == "bread recipe"
    assert recipe_query("bread recipe") == "homemade bread recipe"


def test_steps_written_as_one_text_are_split():
    recipe = recipe_get(page({**DATA, "recipeInstructions": "<ol><li>Mix.</li><li>Bake.</li></ol>"}))
    assert recipe.steps == ("Mix.", "Bake.")
    assert recipe_get('<script type="application/ld+json">{broken</script>') is None


def test_different_methods_keep_their_names():
    ways = [
        {"@type": "HowToSection", "name": "STOVE:", "itemListElement": ["Simmer.", "Rest."]},
        {"@type": "HowToSection", "name": "OVEN", "itemListElement": [{"text": "Bake."}]},
    ]
    recipe = recipe_get(page({**DATA, "recipeInstructions": ways}))
    assert recipe.steps == ("STOVE: Simmer.", "Rest.", "OVEN: Bake.")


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
