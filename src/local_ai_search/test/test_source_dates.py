from datetime import date

import pytest

from local_ai_search.source_dates import outdated_dropped, source_date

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
