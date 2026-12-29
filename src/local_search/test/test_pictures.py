"""Free pictures from Wikipedia articles."""

import json
from urllib.parse import parse_qs, urlsplit

from local_search.pictures import gallery_pictures, page_pictures, pictures_find
from local_search.web_page import FetchedResource, WebFetchError
from local_search.wikipedia import WikipediaSettings

SETTINGS = WikipediaSettings()


def file(name, *, repository="shared", mime="image/jpeg", width=2000, maker="<a>Ann</a> &amp; Bo"):
    return {
        "title": f"File:{name}",
        "imagerepository": repository,
        "imageinfo": [{
            "mime": mime, "width": width, "thumbwidth": 400, "thumbheight": 300,
            "thumburl": f"https://thumb.wikimedia.org/{name.replace(' ', '_')}?utm_source=x",
            "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{name.replace(' ', '_')}",
            "extmetadata": {"Artist": {"value": maker}, "LicenseShortName": {"value": "CC0"}},
        }],
    }


def wikipedia(*answers):
    """Gives these answers in turn, and keeps the questions."""
    asked, left = [], list(answers)

    def fetcher(url, **kwargs):
        asked.append({key: value[0] for key, value in parse_qs(urlsplit(url).query).items()})
        body = json.dumps({"query": left.pop(0)}).encode()
        return FetchedResource(url, "application/json", "application/json", body)

    fetcher.asked = asked
    return fetcher


def test_the_main_picture_of_each_article_with_its_credit() -> None:
    fetcher = wikipedia(
        {
            "redirects": [{"from": "Cats", "to": "Cat"}],
            "normalized": [{"from": "cats", "to": "Cats"}],
            "pages": [
                {"title": "Mercury", "pageimage": "M.jpg", "pageprops": {"disambiguation": ""}},
                {"title": "Pepe the Frog"},
                {"title": "Cat", "pageimage": "A_cat.jpg"},
            ],
        },
        {"pages": [file("A cat.jpg")]},
    )
    [picture] = page_pictures(["Pepe the Frog", "cats", "Mercury"], settings=SETTINGS, fetcher=fetcher)

    assert picture == {
        "title": "Cat", "file": "A cat", "maker": "Ann & Bo", "license": "CC0",
        "image": "https://thumb.wikimedia.org/A_cat.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:A_cat.jpg",
        "width": 400, "height": 300,
    }
    assert fetcher.asked[0]["pilicense"] == "free"


def test_a_gallery_has_only_free_photos_named_after_the_subject() -> None:
    fetcher = wikipedia(
        {"pages": [{"title": "Abacus", "pageimage": "Abacus.png"}]},
        {"pages": [file("Abacus.png", mime="image/png")]},
        {"pages": [
            file("Abacus.png", mime="image/png"), file("Roman abacus.jpg"), file("Demonstration.jpg"),
            file("Abacus logo.svg", mime="image/svg+xml"), file("Abacus cover.jpg", repository="local"),
            file("Abacus icon.png", mime="image/png", width=40), file("Dead abacus.jpg"),
        ]},
    )
    found = gallery_pictures("abacus", settings=SETTINGS, fetcher=fetcher)
    assert [item["file"] for item in found] == ["Abacus", "Roman abacus"]


def test_wikipedia_down_or_switched_off_gives_no_pictures() -> None:
    def down(url, **kwargs):
        raise WebFetchError("no answer")

    assert pictures_find(["Cat"], settings=SETTINGS, fetcher=down)["status"] == "unavailable"
    off = WikipediaSettings(pictures=False)
    assert pictures_find(["Cat"], settings=off, fetcher=down) == {"status": "disabled", "pictures": []}
