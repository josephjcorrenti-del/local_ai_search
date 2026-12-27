import json
from urllib.parse import parse_qs, urlsplit

import pytest

from local_search.ambiguity import (
    ambiguity_check,
    ambiguous_names,
    ambiguous_phrases,
    name_phrases,
)
from local_search.provider_config import wikipedia_settings_load
from local_search.web_page import FetchedResource, WebFetchError
from local_search.wikipedia import WikipediaSettings

SETTINGS = WikipediaSettings()
DISAMBIGUATION = {"disambiguation": ""}


class FakeWikipedia:
    """Answers title lookups, link lists and page views from small tables."""

    def __init__(self, pages, links=None, *, redirects=None, view_parts=1):
        # title -> {"disambiguation": bool, "views": int, "description": str}
        self.pages = pages
        self.links = links or {}
        self.redirects = redirects or {}
        self.view_parts = view_parts
        self.requests = []

    def __call__(self, url, **kwargs):
        params = {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}
        self.requests.append(params)
        body = self.respond(params)
        return FetchedResource(
            url=url,
            content_type="application/json",
            media_type="application/json",
            body=json.dumps(body).encode("utf-8"),
        )

    def resolve(self, titles):
        normalized, redirects, pages = [], [], []

        for title in titles:
            fixed = title[:1].upper() + title[1:]

            if fixed != title:
                normalized.append({"from": title, "to": fixed})

            target = self.redirects.get(fixed, fixed)

            if target != fixed:
                redirects.append({"from": fixed, "to": target})

            info = self.pages.get(target)
            page = {"title": target}

            if info is None:
                page["missing"] = True
            elif info.get("disambiguation"):
                page["pageprops"] = DISAMBIGUATION

            pages.append((page, info))

        return normalized, redirects, pages

    def respond(self, params):
        titles = params["titles"].split("|")
        normalized, redirects, pages = self.resolve(titles)
        query = {"normalized": normalized, "redirects": redirects}

        if params.get("prop") == "links":
            query["pages"] = [
                {**page, "links": [{"ns": 0, "title": t} for t in self.links.get(page["title"], [])]}
                for page, _ in pages
            ]
            return {"query": query}

        if params.get("prop") == "pageprops":
            query["pages"] = [page for page, _ in pages]
            return {"query": query}

        # Page views, delivered in view_parts parts.
        part = int(params.get("continue_part", "0"))
        out = []

        for page, info in pages:
            item = dict(page)

            if info is not None:
                share = info.get("views", 0) // self.view_parts
                item["pageviews"] = {"2026-12-01": share, "2026-12-02": None}

                if part == 0:
                    item["description"] = info.get("description", "")
                    item["fullurl"] = "https://en.wikipedia.org/wiki/" + page["title"].replace(" ", "_")

            out.append(item)

        query["pages"] = out
        body = {"query": query}

        if part + 1 < self.view_parts:
            body["continue"] = {"continue_part": str(part + 1), "continue": "||"}

        return body


PITTSBURG = FakeWikipedia(
    pages={
        "Pittsburg": {"disambiguation": True},
        "DC": {"disambiguation": True},
        "Pittsburgh": {"views": 60000, "description": "City in Pennsylvania"},
        "Pittsburg, Kansas": {"views": 2100, "description": "City in Kansas"},
        "Pittsburg, California": {"views": 2500, "description": "City in California"},
        "Lake Havasu City, Arizona": {"views": 7000, "description": "City in Arizona"},
        "Pittsburgh (disambiguation)": {"disambiguation": True, "views": 170},
    },
    links={
        "Pittsburg": [
            "Pittsburg, Kansas",
            "Lake Havasu City, Arizona",
            "Pittsburgh",
            "Pittsburg, California",
            "Pittsburgh (disambiguation)",
            "List of places named Pittsburg",
        ]
    },
)


def test_only_capitalized_words_that_are_not_abbreviations_are_names():
    phrases = name_phrases("How far is Pittsburg from DC?")

    assert ("Pittsburg",) in phrases.values()
    assert not any("DC" == spellings[0] for spellings in phrases.values())
    # Everyday words have disambiguation pages too ("capital", "today").
    assert name_phrases("what is the capital of mars today?") == {}
    assert name_phrases("difference between TCP and UDP in CK3") == {}


def test_phrases_are_also_looked_up_with_each_word_capitalized():
    phrases = name_phrases("why did Jefferson davis get his land back?")

    assert ("Jefferson davis", "Jefferson Davis") in phrases.values()


def test_phrases_do_not_start_or_end_with_joining_words():
    phrases = name_phrases("Who won the battle of Trenton?")
    typed = {spellings[0] for spellings in phrases.values()}

    assert "battle of Trenton" in typed
    assert "of Trenton" not in typed
    assert not any(text.startswith("won") for text in typed)


def test_an_article_around_the_name_settles_it():
    fake = FakeWikipedia(
        pages={"Trenton": {"disambiguation": True}, "Battle of Trenton": {"views": 5}}
    )

    assert ambiguous_phrases("Who won the battle of Trenton?", settings=SETTINGS, fetcher=fake) == []


def test_an_article_under_the_capitalized_spelling_settles_it():
    fake = FakeWikipedia(
        pages={"Jefferson": {"disambiguation": True}, "Jefferson Davis": {"views": 5}}
    )

    found = ambiguous_phrases(
        "why did Jefferson davis get his land back?", settings=SETTINGS, fetcher=fake
    )

    assert found == []


def test_a_bare_name_with_a_disambiguation_page_is_ambiguous():
    fake = FakeWikipedia(pages={"Hamilton": {"disambiguation": True}})

    found = ambiguous_phrases("Was Hamilton there?", settings=SETTINGS, fetcher=fake)

    assert found == [("Hamilton", "Hamilton")]
    assert len(fake.requests) == 1
    assert fake.requests[0]["prop"] == "pageprops"


def test_meanings_contain_the_name_and_are_ranked_by_views():
    names = ambiguous_names("How far is Pittsburg from DC?", settings=SETTINGS, fetcher=PITTSBURG)

    assert [name.name for name in names] == ["Pittsburg"]
    assert [m.title for m in names[0].meanings] == [
        "Pittsburgh",
        "Pittsburg, California",
        "Pittsburg, Kansas",
    ]
    assert names[0].meanings[0].description == "City in Pennsylvania"
    assert names[0].meanings[0].url == "https://en.wikipedia.org/wiki/Pittsburgh"


def test_page_views_delivered_in_parts_are_added_up():
    fake = FakeWikipedia(
        pages=PITTSBURG.pages, links=PITTSBURG.links, view_parts=3
    )

    names = ambiguous_names("How far is Pittsburg?", settings=SETTINGS, fetcher=fake)

    assert names[0].meanings[0].views == 60000
    assert names[0].meanings[0].description == "City in Pennsylvania"


def test_a_link_that_redirects_away_from_the_name_is_not_a_meaning():
    fake = FakeWikipedia(
        pages={
            "Mercury": {"disambiguation": True},
            "Mercury (planet)": {"views": 600},
            "Mercury (element)": {"views": 400},
            "The Planets": {"views": 500},
        },
        links={"Mercury": ["Mercury (planet)", "Mercury (element)", "Mercury (Holst)"]},
        redirects={"Mercury (Holst)": "The Planets"},
    )

    names = ambiguous_names("What is Mercury?", settings=SETTINGS, fetcher=fake)

    assert [m.title for m in names[0].meanings] == ["Mercury (planet)", "Mercury (element)"]


def test_a_name_with_one_meaning_is_not_asked_about():
    fake = FakeWikipedia(
        pages={"Zorp": {"disambiguation": True}, "Zorp Inc": {"views": 5}},
        links={"Zorp": ["Zorp Inc"]},
    )

    assert ambiguous_names("Tell me about Zorp", settings=SETTINGS, fetcher=fake) == ()


def test_check_reports_names_and_is_unavailable_when_wikipedia_fails():
    result = ambiguity_check("How far is Pittsburg?", settings=SETTINGS, fetcher=PITTSBURG)

    assert result["status"] == "checked"
    assert result["names"][0]["name"] == "Pittsburg"
    assert result["names"][0]["meanings"][0]["title"] == "Pittsburgh"

    def down(url, **kwargs):
        raise WebFetchError("timed out")

    result = ambiguity_check("How far is Pittsburg?", settings=SETTINGS, fetcher=down)

    assert result == {"status": "unavailable", "names": [], "error": "timed out"}


def test_check_is_disabled_by_setting_and_skipped_without_network():
    off = WikipediaSettings(ask_ambiguous=False)

    assert ambiguity_check("Was Hamilton there?", settings=off, fetcher=PITTSBURG) == {
        "status": "disabled",
        "names": [],
    }
    # The test conftest sets LOCAL_SEARCH_DISABLE_NETWORK=1.
    assert ambiguity_check("Was Hamilton there?", settings=SETTINGS)["status"] == "unavailable"


def test_ask_ambiguous_is_read_from_config(tmp_path):
    config = tmp_path / "config.ini"
    config.write_text("[wikipedia]\nask_ambiguous = false\n", encoding="utf-8")

    assert wikipedia_settings_load(config).ask_ambiguous is False


@pytest.mark.parametrize("argv_query", ["How far is Pittsburg?"])
def test_ambiguity_is_a_known_command_not_a_search(monkeypatch, capsys, argv_query):
    from local_search import ambiguity, cli

    monkeypatch.setattr(
        ambiguity, "ambiguity_check", lambda query: {"status": "checked", "names": [], "q": query}
    )
    monkeypatch.setattr("sys.argv", ["local-search", "ambiguity", argv_query])

    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out) == {
        "status": "checked",
        "names": [],
        "q": argv_query,
    }


def test_every_subcommand_is_a_known_command():
    """An unknown first word is searched on the web, spending credits.

    "local-search ambiguity ..." once ran seven paid searches for
    "ambiguity <question>" because the command was missing from main's
    list.
    """
    import argparse
    import inspect

    from local_search import cli

    parser = cli.build_parser()
    subparsers = next(
        action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
    )
    source = inspect.getsource(cli.main)

    for command in subparsers.choices:
        assert f'"{command}",' in source, command


def test_a_dominant_meaning_titled_as_typed_is_not_asked_about():
    docker = FakeWikipedia(
        pages={
            "Docker": {"disambiguation": True},
            "Docker (software)": {"views": 17689},
            "Dockers (brand)": {"views": 2133},
        },
        links={"Docker": ["Docker (software)", "Dockers (brand)"]},
    )

    assert ambiguous_names("How do I install Docker?", settings=SETTINGS, fetcher=docker) == ()
    # Pittsburgh dominates too, but is not what was typed.
    names = ambiguous_names("How far is Pittsburg?", settings=SETTINGS, fetcher=PITTSBURG)
    assert names[0].meanings[0].title == "Pittsburgh"


ENTERPRISE = FakeWikipedia(
    pages={
        "Enterprise": {"disambiguation": True},
        "Enterprise, Alabama": {"views": 900, "description": "City in Coffee County, Alabama"},
        "Enterprise resource planning": {"views": 14000, "description": "Corporate task"},
        "Starship Enterprise": {"views": 13000, "description": "Series of fictional Star Trek spaceships"},
        "USS Enterprise (CVN-65)": {"views": 29000, "description": "United States Navy aircraft carrier"},
    },
    links={
        "Enterprise": [
            "Enterprise, Alabama",
            "Enterprise resource planning",
            "Starship Enterprise",
            "USS Enterprise (CVN-65)",
        ]
    },
)


@pytest.mark.parametrize(
    "question",
    ["Tell me about the Enterprise, Alabama?", "Tell me about the USS Enterprise (CVN-65)?"],
)
def test_a_question_naming_one_meaning_is_not_asked_about(question):
    # The question the clarification suggests must not be asked about again.
    assert ambiguous_names(question, settings=SETTINGS, fetcher=ENTERPRISE) == ()


def test_question_words_rank_meanings_before_views():
    names = ambiguous_names("Tell me about the Enterprise?", settings=SETTINGS, fetcher=ENTERPRISE)
    assert names[0].meanings[0].title == "USS Enterprise (CVN-65)"

    # "fiction" matches "fictional".
    names = ambiguous_names(
        "Tell me about the Enterprise, Fiction?", settings=SETTINGS, fetcher=ENTERPRISE
    )
    assert names[0].meanings[0].title == "Starship Enterprise"

    # "population" asks for a place.
    names = ambiguous_names(
        "What is the population of Enterprise?", settings=SETTINGS, fetcher=ENTERPRISE
    )
    assert names[0].meanings[0].title == "Enterprise, Alabama"


def test_a_kind_of_thing_counts_once():
    from local_search.ambiguity import Meaning, context_ranked

    town = Meaning("Washington, Rhode Island", "Town in Washington County, Rhode Island", 50, "")
    city = Meaning("Washington, D.C.", "Capital city of the United States", 150000, "")
    person = Meaning("George Washington", "First president of the United States", 228000, "")

    ranked = context_ranked("what is the population of Washington?", "Washington", (person, town, city))

    assert [m.title for m in ranked] == ["Washington, D.C.", "Washington, Rhode Island", "George Washington"]


def test_every_batch_of_meanings_gets_its_views_read():
    titles = [f"Enterprise {n:03}" for n in range(120)]
    pages = {"Enterprise": {"disambiguation": True}}
    pages.update({t: {"views": 10} for t in titles})
    # The last, alphabetically, is the most viewed.
    pages["Enterprise 119"] = {"views": 99999}
    fake = FakeWikipedia(pages=pages, links={"Enterprise": titles}, view_parts=3)

    names = ambiguous_names("Tell me about the Enterprise?", settings=SETTINGS, fetcher=fake)

    assert names[0].meanings[0].title == "Enterprise 119"


class PartialViews(FakeWikipedia):
    """Returns views for one page per request, as Wikipedia does for a few
    pages at a time when it has not cached them."""

    def respond(self, params):
        body = super().respond(params)

        if "pageviews" in params.get("prop", ""):
            part = int(params.get("continue_part", "0"))
            pages = body["query"]["pages"]

            for index, page in enumerate(pages):
                if index != part:
                    page.pop("pageviews", None)

            if part + 1 < len(pages):
                body["continue"] = {"continue_part": str(part + 1), "continue": "||"}

        return body


# Pittsburgh comes last, so its views arrive in the last part.
SLOW_PITTSBURG = {
    "pages": PITTSBURG.pages,
    "links": {
        "Pittsburg": [
            "Pittsburg, California",
            "Pittsburg, Kansas",
            "Pittsburg (disambiguation)",
            "Pittsburg, Nowhere",
            "Pittsburgh",
        ]
    },
}


def test_views_are_read_until_every_meaning_has_them():
    """Regression: only 3 parts were read, so Pittsburgh counted as 0 views."""
    names = ambiguous_names(
        "How far is Pittsburg?", settings=SETTINGS, fetcher=PartialViews(**SLOW_PITTSBURG)
    )

    assert names[0].meanings[0].title == "Pittsburgh"
    assert names[0].views_complete


@pytest.mark.parametrize("limit", [{"MAX_REQUESTS_PER_BATCH": 1}, {"MAX_VIEW_SECONDS": 0.0}])
def test_incomplete_views_are_reported(monkeypatch, limit):
    from local_search import ambiguity

    for name, value in limit.items():
        monkeypatch.setattr(ambiguity, name, value)

    result = ambiguity_check(
        "How far is Pittsburg?", settings=SETTINGS, fetcher=PartialViews(**SLOW_PITTSBURG)
    )

    assert result["names"][0]["views_complete"] is False
    assert "Pittsburgh" in [m["title"] for m in result["names"][0]["meanings"]]


def test_no_meaning_is_dominant_when_views_are_incomplete(monkeypatch):
    from local_search import ambiguity

    pages = {
        "Docker": {"disambiguation": True},
        "Docker (software)": {"views": 17000},
        "Dockers (brand)": {"views": 2000},
    }
    links = {"Docker": ["Docker (software)", "Dockers (brand)"]}

    def ask():
        return ambiguous_names(
            "How do I install Docker?", settings=SETTINGS, fetcher=PartialViews(pages, links)
        )

    assert ask() == ()

    monkeypatch.setattr(ambiguity, "MAX_REQUESTS_PER_BATCH", 1)
    assert [name.name for name in ask()] == ["Docker"]
