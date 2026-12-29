from datetime import date

import pytest

from local_ai_search.source_dates import (
    asks_about_now,
    names_day,
    outdated_dropped,
    source_date,
    weather_day,
)

TODAY = date(2026, 12, 27)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        ({"snippet": "As of July 2025, the latest release is 3.13.5"}, date(2025, 7, 1)),
        ({"snippet": "Last updated: 21 July 2026"}, date(2026, 7, 1)),
        # What the text says of itself beats a later month it mentions.
        ({"snippet": "As of 2026, 3.14 is the latest; 3.15 came in October 2026"}, date(2026, 1, 1)),
        ({"snippet": "In May 2020 ...", "published": "2024-05-31"}, date(2024, 5, 31)),
        ({"title": "Share in April and May 2024", "snippet": ""}, date(2024, 5, 1)),
        # A future month is an announcement.
        ({"snippet": "3.16 is planned for October 2027"}, None),
        ({"snippet": "It may 2020 times"}, date(2020, 5, 1)),
        ({"snippet": "No date"}, None),
        # Written before the event it announces.
        ({"snippet": "May 2024 share: 27%. Support ending after October 2025"}, date(2024, 5, 1)),
    ],
)
def test_source_date(result, expected):
    assert source_date(result, TODAY) == expected


def evidence(*snippets):
    return {
        "results": [
            {"rank": rank, "title": "T", "url": f"https://{rank}.test/", "snippet": snippet}
            for rank, snippet in enumerate(snippets, start=1)
        ]
    }


PYTHON = evidence(
    "As of December 2026, supports 3.15.3", "No date", "As of July 2025, 3.13.5", "As of 2026, 3.14.3"
)


def test_outdated_sources_are_dropped_for_questions_about_now():
    """Regression: 3.13.5 and 3.14 were given as the latest Python."""
    kept = outdated_dropped("what is the latest stable python release?", PYTHON, TODAY)

    assert [result["rank"] for result in kept["results"]] == [1, 2]
    assert kept["outdated"] == ["https://3.test/", "https://4.test/"]


def test_other_questions_keep_every_source():
    assert outdated_dropped("who won the 2026 world cup final", PYTHON, TODAY) is PYTHON
    assert outdated_dropped("latest python", evidence("No date", "None"), TODAY)["results"]


@pytest.mark.parametrize(
    ("query", "now"),
    [
        ("are people converting to windows 11", True),
        ("windows 11 market share", True),
        ("are people allergic to cats", False),
        ("are people living on mars", False),
        ("is it raining", False),
    ],
)
def test_trends_are_about_now(query, now):
    assert asks_about_now(query) is now


def test_weather_day():
    assert weather_day("will it rain in Boston tomorrow?", TODAY) == date(2026, 12, 28)
    assert weather_day("will it rain in Boston?", TODAY) is None
    assert weather_day("who won yesterday", TODAY) is None


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("Monday, December 28: rain", True),
        ("28 Dec 2026", True),
        ("2026-12-28", True),
        ("Dec. 28th, 2026", True),
        ("December 28, 2024", False),
        ("Rain tomorrow", False),
        ("December 2", False),
        ("December 27", False),
    ],
)
def test_names_day(text, named):
    assert names_day({"snippet": text}, date(2026, 12, 28)) is named


def test_old_products_are_no_buying_advice() -> None:
    from datetime import date

    from local_ai_search.source_dates import outdated_dropped

    def page(title, snippet, **more):
        return {"title": title, "url": f"https://x.test/{title}", "snippet": snippet, **more}

    lumia = page("Nokia Lumia 1020", "A smartphone first unveiled on 11 July 2013. It runs Windows Phone 8.")
    advice = page("Pixel 10 vs Pixel 8", "Google released the Pixel 10 in August.", published="2025-08-21")
    line = page("MacBook Air", "A line of laptops introduced in 2008. The 2025 model has an M4 chip.")
    guide = page("How to choose a guitar", "The Stratocaster of 1954 is a classic.")
    owned = page("Pixel 4", "The Pixel 4 was released in October 2019.")
    today = date(2026, 12, 29)

    def kept(query, *results):
        return [item["title"] for item in outdated_dropped(query, {"results": list(results)}, today)["results"]]

    assert kept("I need a new phone. thoughts on upgrades?", advice, lumia, line, guide) == [
        "Pixel 10 vs Pixel 8", "MacBook Air", "How to choose a guitar",
    ]
    assert "Pixel 4" in kept("should I replace my pixel 4?", advice, owned)
    # Nothing else to go by, a question that is not about buying, or old is wanted.
    assert kept("which phone should I buy?", lumia) == ["Nokia Lumia 1020"]
    assert len(kept("who made the lumia 1020 camera?", advice, lumia)) == 2
    assert len(kept("which vintage phone should I buy?", advice, lumia)) == 2
