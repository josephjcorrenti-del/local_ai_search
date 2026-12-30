"""The answer to "how do i make ...", from one source's complete recipe.

Written by code, exactly as the page has it (local_search/recipes.py). The
model mixed five recipes into one without butter or sugar among its
ingredients (2026-12-30), and took 24 s for it.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from local_search.recipes import END, LABEL, dish_words

_RECIPE = re.compile(
    rf"^\[{LABEL}: (?P<name>[^\]]+)\]\n(?:Makes: (?P<makes>[^\n]+)\n)?"
    rf"Ingredients:\n(?P<ingredients>.+?)\nSteps:\n(?P<steps>.+)\n{re.escape(END)}",
    re.DOTALL,
)
_OTHERS = 3
_AMOUNT = re.compile(
    r"(?:\d|[\u00bc-\u00be\u2150-\u215e])\s*(?:cups?|tbsps?|tsps?|tablespoons?|teaspoons?|g|kg|ml|l|oz|ounces?|"
    r"lbs?|pounds?|large|medium|small|cloves?|sticks?)\b",
    re.IGNORECASE,
)
_MIN_AMOUNTS = 4

# For a dish whose pages gave no complete recipe.
ONE_RECIPE_NOTE = (
    "Give the recipe of the source: first every ingredient with its amount, as a list, then the steps, "
    "numbered. If the source leaves out amounts or steps, say so and do not fill them in."
)


def one_recipe(query: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The sources for the model: for a dish only the most complete recipe.

    Told not to mix recipes, it still made pancakes from three.
    """
    if not dish_words(query):
        return results

    def amounts(result: dict[str, Any]) -> int:
        text = str(result.get("snippet") or "")
        steps = re.search(r"\b(directions|instructions|method|steps?|preheat|bake|cook|stir)\b", text, re.IGNORECASE)
        return len({match.start() for match in _AMOUNT.finditer(text)}) if steps else 0

    best = max(results, key=amounts, default=None)
    return [best] if best is not None and amounts(best) >= _MIN_AMOUNTS else results


def recipe_notes(query: str, results: list[dict[str, Any]]) -> list[str]:
    return [ONE_RECIPE_NOTE] if len(results) == 1 and dish_words(query) else []


def recipe_answer(query: str, results: list[dict[str, Any]]) -> str | None:
    """The recipe as an answer, or None when no source has a whole one."""
    if not dish_words(query):
        return None

    for result in results:
        # A recipe cut off to fit has no end line.
        match = _RECIPE.match(str(result.get("snippet") or ""))

        if match is None:
            continue

        rank = result["rank"]
        site = (urlsplit(str(result["url"])).hostname or "").removeprefix("www.")
        others = [
            f"{other['title']} [{other['rank']}]"
            for other in results
            if other is not result and re.search(r"\brecipes?\b", str(other["title"]), re.IGNORECASE)
        ][:_OTHERS]
        return "\n".join(
            [
                f"**{match['name'].strip()}** [{rank}]",
                *(["", f"Makes: {match['makes']}"] if match["makes"] else []),
                "",
                "### Ingredients",
                match["ingredients"],
                "",
                "### Steps",
                match["steps"],
                "",
                f"This is the whole recipe as {site} gives it [{rank}].",
                *([f"Other recipes: {'; '.join(others)}."] if others else []),
            ]
        )

    return None
