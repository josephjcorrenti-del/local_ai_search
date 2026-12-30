"""One complete recipe, for a question on how to make a dish.

"How do i make chocolate chip cookies?" was answered from the excerpts of
five recipes: flour from one, melted butter from another, the oven of a third,
and no butter, sugar or salt among the ingredients (2026-12-30). Most recipe
pages also carry the whole recipe as data (schema.org Recipe, in JSON-LD).
The first page with one for this dish is put first, with that as its text:

    [Recipe on this page: Chewy Chocolate Chip Cookies]
    Makes: 16 cookies
    Ingredients:
    - 1 teaspoon baking soda
    Steps:
    1. In a large bowl, whisk ...
    [End of recipe]

Free: at most MAX_PAGES pages, read at the same time, following robots.txt.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import html
import json
import re
from typing import Any

from local_search.log import log_event
from local_search.provider_contract import SearchProviderResult
from local_search.query_relevance import text_words, word_normalize
from local_search.ranked_lists import Fetcher, page_read
from local_search.web_page import web_resource_fetch

MAX_PAGES = 4
MIN_INGREDIENTS = 2
MIN_STEPS = 2
# With the other sources in 8000 characters.
MAX_CHARS = 6000
LABEL = "Recipe on this page"
END = "[End of recipe]"

_ASKED = re.compile(
    r"^\W*(?:(?:so|ok|okay|and|please|can you tell me|tell me)[, ]+)*"
    r"how\s+(?:(?:do|can|would|should)\s+(?:i|you|we)|to)\s+(?:make|bake|cook|prepare)\s+(?P<dish>.+)$"
    r"|^(?P<before>.*?)\brecipes?\b(?:\s+for\s+(?P<after>.+))?$",
    re.IGNORECASE,
)
# Words around a dish that its page need not have.
_AROUND = frozenset(
    "a an the some my your i me you we can could give find show want need have is are what whats which "
    "do does to of for with and good great best easy simple quick basic classic homemade home "
    "recipe recipes scratch from at please tell get looking".split()
)
_ABOUT_FOOD = re.compile(
    r"\b(recipes?|ingredients?|bak(?:e|ed|ing)|cook(?:ed|ing)?|cups?|tbsp|tsp|tablespoons?|teaspoons?|oven)\b",
    re.IGNORECASE,
)
# "Beef Stew with Carrots" is a stew.
_NAME_END = re.compile(r"\s+(?:with|in|from|for|recipe)\b|[(,:|\u2013\u2014!]| - ", re.IGNORECASE)


_SHORT_SECTION = re.compile(r"\b(abbreviated|summary|short version|quick version)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Recipe:
    name: str
    makes: str
    ingredients: tuple[str, ...]
    steps: tuple[str, ...]


def dish_words(query: str) -> set[str]:
    """The words of the dish that the question asks how to make, or none."""
    match = _ASKED.match(query.strip().rstrip("?!. "))

    if match is None:
        return set()

    dish = match["dish"] or match["after"] or match["before"] or ""
    return {word_normalize(word) for word in text_words(dish) if word not in _AROUND}


def _text(value: Any) -> str:
    text = html.unescape(html.unescape(str(value or "")))
    text = " ".join(re.sub(r"<[^>]+>", " ", text).split())
    # Recipe plugins write "garlic cloves (, minced)" and "salt ((halve it))".
    text = re.sub(r"\(\s*,\s*", "(", re.sub(r"\(\(([^()]*)\)\)", r"(\1)", text))
    return re.sub(r"\s+([,.;)])", r"\1", text)


def _recipes(data: Any) -> Iterator[dict[str, Any]]:
    if isinstance(data, list):
        for item in data:
            yield from _recipes(item)
    elif isinstance(data, dict):
        kind = data.get("@type")

        if kind == "Recipe" or (isinstance(kind, list) and "Recipe" in kind):
            yield data

        for value in data.values():
            if isinstance(value, (dict, list)):
                yield from _recipes(value)


def _steps(value: Any) -> Iterator[str]:
    """The steps, also those within sections ("For the sauce")."""
    if isinstance(value, str):
        for part in re.split(r"\n+|</(?:li|p)>|<br\s*/?>", value):
            if _text(part):
                yield _text(part)
    elif isinstance(value, list):
        for item in value:
            yield from _steps(item)
    elif isinstance(value, dict):
        inner = value.get("itemListElement")

        # recipetineats.com: the recipe in short, before the "FULL RECIPE".
        if inner and _SHORT_SECTION.search(str(value.get("name") or "")):
            return

        yield from _steps(inner if inner else str(value.get("text") or value.get("name") or ""))


def recipe_get(html_text: str) -> Recipe | None:
    """The page's first complete recipe."""
    for block in re.findall(
        r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html_text, re.DOTALL | re.IGNORECASE
    ):
        try:
            found = list(_recipes(json.loads(block, strict=False)))
        except (ValueError, RecursionError):
            continue

        for data in found:
            listed = data.get("recipeIngredient")
            makes = data.get("recipeYield")
            recipe = Recipe(
                name=_text(data.get("name")),
                # ["16", "16 cookies"]: the last says of what.
                makes=_text(makes[-1] if isinstance(makes, list) and makes else makes),
                ingredients=tuple(
                    text for item in (listed if isinstance(listed, list) else []) if (text := _text(item))
                ),
                steps=tuple(_steps(data.get("recipeInstructions"))),
            )

            if (
                recipe.name
                and len(recipe.ingredients) >= MIN_INGREDIENTS
                and len(recipe.steps) >= MIN_STEPS
            ):
                return recipe

    return None


def is_for_dish(recipe: Recipe, dish: set[str]) -> bool:
    """True when the recipe makes the dish, not something with it.

    "Homemade Chili Seasoning" and "Pancake Mix" are no chili and no pancakes.
    """
    words = [word_normalize(word) for word in text_words(recipe.name)]
    core = [word_normalize(word) for word in text_words(_NAME_END.split(recipe.name)[0])]
    return bool(dish) and dish <= set(words) and bool(core) and core[-1] in dish


def recipe_text(recipe: Recipe) -> str:
    name = re.sub(r"[\[\]]", " ", recipe.name)
    return "\n".join(
        [
            f"[{LABEL}: {name}]",
            *([f"Makes: {recipe.makes.removeprefix('Makes ')}"] if recipe.makes else []),
            "Ingredients:",
            *(f"- {item}" for item in recipe.ingredients),
            "Steps:",
            *(f"{number}. {step}" for number, step in enumerate(recipe.steps, start=1)),
            END,
        ]
    )


def recipe_add(
    query: str,
    results: Sequence[SearchProviderResult],
    *,
    fetcher: Fetcher | None = None,
) -> tuple[SearchProviderResult, ...]:
    """The results, the first one with a complete recipe for the dish in front."""
    dish = dish_words(query)
    pages = [item for item in results if _ABOUT_FOOD.search(f"{item.title} {item.snippet}")][:MAX_PAGES]

    if not dish or not pages:
        return tuple(results)

    with ThreadPoolExecutor(MAX_PAGES) as pool:
        texts = list(pool.map(lambda item: page_read(item.url, fetcher or web_resource_fetch), pages))

    for item, page in zip(pages, texts):
        recipe = recipe_get(page or "")
        text = recipe_text(recipe) if recipe and is_for_dish(recipe, dish) else ""
        usable = 0 < len(text) <= MAX_CHARS
        log_event(
            "recipe.read",
            query=query,
            url=item.url,
            event_outcome="recipe" if usable else "no_recipe" if page else "not_read",
        )

        if usable:
            others = [other for other in results if other is not item]
            return (replace(item, snippet=text), *others)

    return tuple(results)
