import pytest

from local_search.provider_contract import SearchProviderResult
from local_search.ranked_lists import asks_for_choices, numbered_names, ranked_lists_add
from local_search.web_page import FetchedResource, WebFetchError

PAGE = """<h1>The 10 Best Pies</h1><h3>10. CHERRY PIE</h3><h3>2. <b>PUMPKIN</b> PIE</h3>
<h2>#1: Mom&#39;s [sweet] potato pie</h2><h3>Comments</h3>"""


def result(title="The 10 Best Pies, Ranked", url="https://pies.test/best"):
    return SearchProviderResult(title=title, url=url, snippet="Pecan is third.")


def fetcher_for(robots="", calls=None):
    def fetcher(url, **kwargs):
        if calls is not None:
            calls.append(url)
        if url.endswith("/robots.txt"):
            body = robots
        elif url == "https://pies.test/best":
            body = PAGE
        else:
            raise WebFetchError("forbidden", status=403)
        return FetchedResource(url=url, media_type="text/html", content_type="", body=body.encode())

    return fetcher


def test_numbered_headings_become_names_in_order():
    assert numbered_names(PAGE) == [(1, "Mom's sweet potato pie"), (2, "Pumpkin Pie"), (10, "Cherry Pie")]
    # Too few, or not from 1.
    assert numbered_names("<h2>1. Intro</h2><h2>2. Method</h2>") == []
    assert numbered_names("<h2>3. a</h2><h2>4. b</h2><h2>5. c</h2>") == []


def test_the_list_goes_first_in_the_snippet():
    other = result(title="Pie", url="https://other.test/")
    listed, same = ranked_lists_add("what is the best pie?", [result(), other], fetcher=fetcher_for())
    assert listed.snippet == (
        "[Numbered list on this page: 1. Mom's sweet potato pie; 2. Pumpkin Pie; 10. Cherry Pie] "
        "Pecan is third."
    )
    assert same is other


def test_shops_are_listed_only_when_places_are_asked_for():
    shops = "".join(f"<h3>{n}. Shop {n} | Dallas, TX</h3>" for n in (1, 2, 3))

    def fetcher(url, **kwargs):
        body = "" if url.endswith("robots.txt") else shops
        return FetchedResource(url=url, media_type="", content_type="", body=body.encode())

    assert ranked_lists_add("what is the best pie?", [result()], fetcher=fetcher) == (result(),)
    assert ranked_lists_add("best pie in Texas", [result()], fetcher=fetcher) != (result(),)


def test_robots_txt_and_refusals_keep_the_excerpt():
    calls = []
    blocked = fetcher_for("User-agent: *\nDisallow: /", calls)
    assert ranked_lists_add("best pie", [result()], fetcher=blocked) == (result(),)
    assert calls == ["https://pies.test/robots.txt"]

    refused = result(url="https://no.test/best")
    assert ranked_lists_add("best pie", [refused], fetcher=fetcher_for()) == (refused,)


@pytest.mark.parametrize(
    ("query", "choices"),
    [
        ("what is the best pie?", True),
        ("top movies of 2026", True),
        ("What are some popular skyrim mods?", True),
        ("recommended linux distros for old laptops", True),
        ("who won the popular vote in 2000", False),
        ("why are some popular songs short", False),
        ("is chess popular", False),
        ("best way to clean a pan", False),
        ("how do I pick the best laptop", False),
        ("how many sides does a square have?", False),
    ],
)
def test_only_questions_about_choices_read_pages(query, choices):
    assert asks_for_choices(query) is choices
    calls = []
    ranked_lists_add(query, [result()], fetcher=fetcher_for(calls=calls))
    assert bool(calls) is choices
