from datetime import date

import pytest

from local_ai_search.source_check import source_check

SOURCES = [
    {"rank": 1, "title": "Best books", "snippet": "Voted by readers in 2019. Wolf Hall by Hilary Mantel, 2,443,066 ratings.", "published": "2019-09-21"},
    {"rank": 2, "title": "Voters", "snippet": "Stephen King took part. The 47th list, from the 1980s, was at 5.5 percent. MANTEL, Hilary."},
]


def check(answer, question="what are good books?", results=SOURCES):
    return source_check(question, results, answer, today=date(2026, 12, 30))


def test_names_quotes_and_numbers_in_no_source_are_found():
    found = check('- "The Midnight Library" by Matt Haig [1]\n- "Wolf Hall" by Hilary Mantel [1], sold 9,000 times [1]')
    assert found["unsupported"] == ["The Midnight Library", "Matt Haig", "9000"]
    assert (found["claims"], found["uncited"], found["wrong_source"]) == (5, 0, [])


def test_a_citation_of_the_wrong_source_is_found():
    assert check("Stephen King took part [1]. Stephen King took part [2].")["wrong_source"] == [
        {"claim": "Stephen King", "cited": [1], "found_in": [2]}
    ]
    # Written after the full stop, the number belongs to the sentence before.
    assert check("Stephen King took part. [2] Wolf Hall won. [1]")["wrong_source"] == []


@pytest.mark.parametrize(
    "answer",
    [
        "It has 2443066 ratings [1].",
        "It has 2,443,066 ratings [1].",
        "It was list 47 of 1980 [2].",
        "Published on September 21, 2019 [1].",
        "As of December 30, 2026, Hilary J. Mantel leads [1].",
        "**Reader Votes And Ratings:**\n## Final Big Thoughts\nNothing else.",
        "```\nJohn Smith = 1234\n```",
        "See https://example.com/2017/99 for more.",
        "It has 7 parts.",
    ],
)
def test_what_the_sources_or_the_prompt_say_is_not_reported(answer):
    assert check(answer)["unsupported"] == []


def test_the_question_s_own_names_are_no_claims():
    found = check("Kit Carson was born in 1809.", question="who was Kit Carson, born 1809?")
    assert found == {
        "claims": 0, "unsupported": [], "wrong_source": [], "uncited": 0, "cites_nothing": True, "missing": []
    }


def test_names_are_not_joined_over_sentences():
    found = check("It is in Washington D.C. The city is old. While Joe Biden ran, St. Louis lost.")
    assert found["unsupported"] == ["Washington D.C", "Joe Biden", "St. Louis"]
    assert found["uncited"] == 3


def test_without_sources_every_claim_is_unsupported():
    assert check("Jane Austen wrote it.", results=[])["unsupported"] == ["Jane Austen"]


FLOUR = [
    {"rank": 1, "title": "A", "snippet": "- 2\u00bd cups flour - 1 cup sugar. Bake for 11 to 13 minutes."},
    {"rank": 2, "title": "B", "snippet": "- 2 and 1/4 cups (281g) flour - 1 large egg"},
]


@pytest.mark.parametrize("amount", ["2 1/2 cups", "2\u00bd cups", "2.5 cups", "11-13 minutes", "13 minutes"])
def test_an_amount_is_found_however_it_is_written(amount):
    found = check(f"Use {amount} [1].", results=FLOUR)
    assert (found["claims"], found["unsupported"], found["wrong_source"]) == (1, [], [])


def test_amounts_of_another_source_or_of_none_are_found():
    found = check("Take 2 1/4 cups [1]. Then 3 cups [1].", results=FLOUR)
    assert found["wrong_source"] == [{"claim": "2 1/4 cups", "cited": [1], "found_in": [2]}]
    assert found["unsupported"] == ["3 cups"]


def test_foods_used_but_not_listed_are_missing():
    recipe = "### Ingredients:\n- 2 eggs\n- 1 cup flour\n\n### Instructions:\n1. Mix the egg, melted butter and flour."
    assert check(recipe)["missing"] == ["butter"]
    assert check("Mix the butter and the eggs.")["missing"] == []


def test_an_answer_without_citations_is_told():
    assert check("Walk on your hands.")["cites_nothing"] is True
    assert check("Walk [1].")["cites_nothing"] is False
    assert check("Walk.", results=[])["cites_nothing"] is False
