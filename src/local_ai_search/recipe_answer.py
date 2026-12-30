"""The answer to "how do i make ...", from one source's complete recipe.

Written by code, exactly as the page has it (local_search/recipes.py). The
model mixed five recipes into one without butter or sugar among its
ingredients (2026-12-30), and took 24 s for it.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from local_search.query_relevance import text_words, word_normalize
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
_COOKING = re.compile(
    r"\b(preheat|bake|boil|simmer|fry|roast|grill|knead|whisk|stir|saut[e\u00e9]|drain|season|cook)\b",
    re.IGNORECASE,
)
# As many amounts and different things to do as make a page worth quoting.
_MIN_PARTS = 4
# Excerpts have lists and headings within a line: "- 1 cup milk - 2 eggs ## Directions 1. Mix".
_PART_START = re.compile(
    r"\s+(?=#{1,4}\s)|\s+(?=[-*\u2022]\s+(?:\d|[\u00bc-\u00be\u2150-\u215e]))|(?<=[.!?:)])\s+(?=\d{1,2}\.\s+[A-Z])|\s+(?=1\.\s+[A-Z])"
)


_ITEM = re.compile(r"(?:[-*\u2022]|\d{1,2}\.)\s")


def recipe_quoted(query: str, results: list[dict[str, Any]]) -> str | None:
    """The words of the fullest source, when no page has a whole recipe.

    Asked to write the recipe from such a source, and to leave out what it did
    not say, the model added "1 packet of active dry yeast [5]" to a source
    without yeast (2026-12-30).
    """
    dish = dish_words(query)

    if not dish:
        return None

    def parts(result: dict[str, Any]) -> int:
        text = str(result.get("snippet") or "")
        words = {word_normalize(word) for word in text_words(f"{result['title']} {text}")}

        if not dish <= words:
            return 0

        todo = {match.lower() for match in _COOKING.findall(text)}
        return len(_AMOUNT.findall(text)) + len(todo) if todo else 0

    best = max(results, key=parts, default=None)

    if best is None or parts(best) < _MIN_PARTS:
        return None

    text = re.sub(r"<!--.*?-->|<[^>]+>", " ", str(best["snippet"])).replace("[...]", "\n...\n")
    lines = [
        # A heading of the page is no heading of the answer.
        f"**{line.lstrip('# ')}**" if line.startswith("#") else line
        for part in _PART_START.sub("\n", text).split("\n")
        if (line := part.strip())
    ]
    return "\n".join(
        [
            f"I found no page with a complete recipe that I can read. This is what {_site(best)} says, in its own "
            f"words [{best['rank']}]. Parts may be missing, so check the page before you start:",
            "",
            # Items of a list go together.
            *(f"> {line}" if number == 0 or _ITEM.match(line) else f">\n> {line}" for number, line in enumerate(lines)),
            *_others(results, best),
        ]
    )


def _site(result: dict[str, Any]) -> str:
    return (urlsplit(str(result["url"])).hostname or "").removeprefix("www.")


def _others(results: list[dict[str, Any]], used: dict[str, Any]) -> list[str]:
    others = [
        f"{other['title']} [{other['rank']}]"
        for other in results
        if other is not used and re.search(r"\brecipes?\b", str(other["title"]), re.IGNORECASE)
    ][:_OTHERS]
    return ["", f"Other recipes: {'; '.join(others)}."] if others else []


def recipe_answer(query: str, results: list[dict[str, Any]]) -> str | None:
    """The recipe as an answer, or None when no source is about making the dish."""
    if not dish_words(query):
        return None

    for result in results:
        # A recipe cut off to fit has no end line.
        match = _RECIPE.match(str(result.get("snippet") or ""))

        if match is None:
            continue

        rank = result["rank"]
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
                f"This is the whole recipe as {_site(result)} gives it [{rank}].",
                *_others(results, result),
            ]
        )

    return recipe_quoted(query, results)
