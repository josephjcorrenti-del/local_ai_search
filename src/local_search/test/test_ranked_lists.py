import pytest

from local_search.provider_contract import SearchProviderResult
from local_search.ranked_lists import (
    asks_for_choices,
    asks_for_list,
    numbered_names,
    page_list,
    ranked_lists_add,
)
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


BOOKS = "how about books written in the 21st century (about: books)"


def table(headers, rows, caption=""):
    def line(tag, cells):
        return "<tr>" + "".join(f"<{tag} id='x'>{cell}</{tag}>" for cell in cells) + "</tr>"

    return f"<table class='w'>{caption}{line('th', headers)}{''.join(line('td', row) for row in rows)}</table>"


def test_a_number_alone_in_a_heading_belongs_to_the_name_after_it():
    page = "".join(
        f"<h2>{n}</h2><h2><strong>Book {n}</strong></h2><h2>by Author {n} (200{n})</h2>" for n in (3, 2, 1)
    )
    assert numbered_names(page + "<h2>More books</h2>") == [
        (n, f"Book {n} by Author {n} (200{n})") for n in (1, 2, 3)
    ]


def test_a_table_with_a_rank_column_is_a_numbered_list():
    rows = [[n, f"<i>Book {n}</i><sup>[{n}]</sup>", "Ann [Lee]; ed.", 2000 + n, "UK"] for n in range(1, 13)]
    listed = page_list(table(["#", "Book", "Author", "Year", "Country"], rows), BOOKS)
    assert listed.startswith(
        "[Numbered list on this page: 1. Book 1, Ann Lee ed., 2001; 2. Book 2, Ann Lee ed., 2002; "
    )
    assert "10. Book 10" in listed and "Book 11" not in listed


def test_a_row_left_out_does_not_shift_the_ranks():
    page = table(["#", "Book"], [[1, "One"], [3, "Three"], [4, "Four"], ["5.", "Five"], [6, "Six"]])
    page = page.replace("</table>", "<tr><td>2</td></tr></table>")
    assert page_list(page, BOOKS) == "[Numbered list on this page: 1. One; 3. Three; 4. Four; 5. Five; 6. Six]"


def test_a_table_without_ranks_is_an_unnumbered_list():
    first = table(["Book", "Sales"], [[f"Top {n}", f"{n} million"] for n in range(5)])
    later = table(["Book", "Sales"], [[f"Low {n}", f"{n} million"] for n in range(9)])
    assert page_list(first + later, BOOKS).startswith(
        "[List on this page: Top 0, Sales: 0 million; Top 1, Sales: 1 million; "
    )


def test_tables_about_something_else_or_too_short_are_no_list():
    rows = [[f"a{n}", "b"] for n in range(6)]
    assert page_list(table(["Edition", "Date"], rows), BOOKS) is None
    assert page_list(table(["Book", "Date"], rows[:4]), BOOKS) is None
    # Merged cells: the names would stand under the wrong column.
    assert page_list(table(["Book", "Date", "Place"], rows), BOOKS) is None


@pytest.mark.parametrize(
    ("query", "asked"),
    [
        (BOOKS, True),
        ("what about movies from the 1980s?", True),
        ("anything after 2000 in popular ska bands?", True),
        ("which skyrim mods add a menu", True),
        ("what are some famous operas?", True),
        ("list of countries in Africa", True),
        ("what are the tallest mountains in the world?", True),
        ("what is the tallest mountain in the world?", False),
        ("what is the best pie?", True),
        ("how about you?", False),
        ("what does chmod 600 do", False),
        ("what was the turning point of the civil war?", False),
        ("which jaws had the 3d glasses?", False),
        ("how do the lists of words work", False),
        ("why did the germans enter world war i?", False),
        ("who is president?", False),
        ("what main issues is going on with justin timberlake", False),
        ("is there a place to buy hats like his?", False),
    ],
)
def test_asks_for_list(query, asked):
    assert asks_for_list(query) is asked


def test_a_table_goes_first_in_the_snippet():
    page = table(["Rank", "Book"], [[n, f"Book {n}"] for n in range(1, 7)])

    def fetcher(url, **kwargs):
        body = "" if url.endswith("robots.txt") else page
        return FetchedResource(url=url, media_type="", content_type="", body=body.encode())

    source = result(title="Top 100 Books of the 21st Century")
    (listed,) = ranked_lists_add(BOOKS, [source], fetcher=fetcher)
    assert listed.snippet.startswith("[Numbered list on this page: 1. Book 1; 2. Book 2;")
    assert listed.snippet.endswith("] Pecan is third.")


def test_a_number_sign_needs_no_full_stop():
    page = "".join(f"<h2>#{n} Band {n}</h2>" for n in (1, 2, 3))
    assert numbered_names(page) == [(n, f"Band {n}") for n in (1, 2, 3)]
    # Without the sign a number is part of the name.
    assert numbered_names("<h2>1 Way</h2><h2>2 Fast</h2><h2>3 Days</h2>") == []


def test_as_many_headings_as_the_title_announces_are_a_list():
    page = "".join(f"<h3>Opera {n} , by Ann</h3>" for n in range(5)) + "<h2>Composers</h2><h3>Read more</h3>"
    question = "what are some famous operas?"
    assert page_list(page, question, "The 5 most famous operas").startswith(
        "[List on this page: Opera 0, by Ann; Opera 1, by Ann;"
    )
    assert "Read more" not in page_list(page, question, "The 5 most famous operas")
    assert page_list(page, question, "The 9 most famous operas") is None
    assert page_list(page, question, "Famous operas") is None


def test_a_second_number_in_brackets_is_left_out():
    page = table(["River", "Length (km)"], [[f"River {n}", "6,650 (7,088)"] for n in range(5)])
    assert "River 0, Length (km): 6,650; River 1" in page_list(page, "what are the longest rivers?")


def test_a_long_row_loses_whole_cells_and_broken_templates_go():
    rows = [["Nile " * 15, "{{cite web | title = x", "a long note " * 5] for _ in range(5)]
    listed = page_list(table(["River", "Source", "Note"], rows), "what are the longest rivers?")
    assert listed == "[List on this page: " + "; ".join([" ".join(["Nile"] * 15)] * 5) + "]"
