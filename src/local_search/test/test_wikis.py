import json

import pytest

from local_search.discovery import HostThrottle
from local_search.provider_contract import SearchProviderResult
from local_search.web_page import FetchedResource, WebFetchError
from local_search.wikis import (
    WikiRules,
    WikisProvider,
    WikiSite,
    infobox_facts_get,
    paragraphs_get,
    table_rows_get,
)

MINECRAFT = WikiSite("Minecraft Wiki", ("minecraft",), "https://minecraft.test/w/")
ARCH = WikiSite(
    "Arch Linux Wiki", ("arch linux", "aur"), "https://arch.test/title/", "https://arch.test/api.php"
)
LABELS = {"minecraft.test": "Minecraft Wiki"}


def html_page(title, *paragraphs):
    body = "".join(f"<p>{text}</p>" for text in paragraphs)
    return f"<html><title>{title}</title><body><div>menu</div>{body}</body></html>"


def provider(pages, *sites):
    calls = []

    def fetcher(url, **kwargs):
        calls.append(url)

        if url not in pages:
            raise WebFetchError("not found", status=404)

        final, media, body = pages[url]
        return FetchedResource(url=final, media_type=media, content_type=media, body=body.encode())

    throttle = HostThrottle(0.0, sleep=lambda seconds: None)
    return WikisProvider(sites or (MINECRAFT,), fetcher=fetcher, throttle=throttle), calls


OAK = (
    "https://minecraft.test/w/Oak",
    "text/html",
    html_page(
        "Oak \u2013 Minecraft Wiki",
        "An oak is the most common tree in the game, found in many biomes.",
        "Oak trees grow from saplings in forests and plains.",
    ),
)


def test_page_is_found_by_title_and_keeps_the_subject_in_its_title():
    wiki, calls = provider({"https://minecraft.test/w/Oak_tree": OAK})

    response = wiki.search("where do i find oak trees in Minecraft?", limit=5)

    assert [(r.title, r.url) for r in response.results] == [
        ("Oak - Minecraft Wiki", "https://minecraft.test/w/Oak")
    ]
    assert "forests and plains" in response.results[0].snippet
    assert "menu" not in response.results[0].snippet


def test_the_same_page_under_two_titles_is_one_result():
    wiki, _ = provider(
        {"https://minecraft.test/w/Oak_tree": OAK, "https://minecraft.test/w/Oak": OAK}
    )
    assert len(wiki.search("oak trees in minecraft", limit=5).results) == 1


def test_only_wikis_the_question_names_are_asked():
    wiki, calls = provider({}, MINECRAFT, ARCH)

    assert not wiki.handles("how tall is an oak tree")
    assert not wiki.handles("aurora borealis over a stone arch")
    assert wiki.handles("Install a package from the AUR")
    assert wiki.search("creeper in minecraft", limit=5).outcome == "zero_results"
    assert all("minecraft.test" in url for url in calls)


def test_robots_txt_is_followed():
    robots = ("https://minecraft.test/robots.txt", "text/plain", "User-agent: *\nDisallow: /w/")
    wiki, calls = provider(
        {"https://minecraft.test/robots.txt": robots, "https://minecraft.test/w/Oak_tree": OAK}
    )

    assert wiki.search("oak trees in minecraft", limit=5).outcome == "zero_results"
    assert calls == ["https://minecraft.test/robots.txt"]


def test_the_api_is_searched_when_no_title_exists():
    found = json.dumps({"query": {"search": [{"title": "Systemd/Timers"}]}})
    page = html_page("systemd/Timers - ArchWiki", "Timers can replace cron jobs on Arch Linux.")
    wiki, calls = provider(
        {
            "https://arch.test/api.php?action=query&list=search&format=json&srsearch=cron+job&srlimit=2": (
                "https://arch.test/api.php", "application/json", found),
            "https://arch.test/title/Systemd/Timers": (
                "https://arch.test/title/Systemd/Timers", "text/html", page),
        },
        ARCH,
    )

    response = wiki.search("cron jobs on Arch Linux", limit=5)
    assert [r.title for r in response.results] == ["systemd/Timers - Arch Linux Wiki"]


def test_network_failure_is_not_zero_results():
    def fetcher(url, **kwargs):
        if url.endswith("robots.txt"):
            raise WebFetchError("none", status=404)
        raise WebFetchError("busy", status=429)

    wiki = WikisProvider((MINECRAFT,), fetcher=fetcher, throttle=HostThrottle(0.0))
    assert wiki.search("oak in minecraft", limit=5).outcome == "rate_limited"


def test_paragraphs_skip_infobox_data():
    text = paragraphs_get('<pre>{ "title": "Oak" }</pre><p>An <b>oak</b> tree.</p><pre>pacman -Sc</pre>')
    assert text == "An oak tree.\npacman -Sc"


INFOBOX = (
    '<table class="infobox-rows" cellspacing="1"><tr><th><a>Biomes</a></th><td><ul>'
    "<li><img/><a>Dark Forest</a></li><li>Plains\u200c [ JE only ]</li><li>Unused biomes:<ul><li>Hills</li></ul></li></ul></td></tr>"
    "<tr><th>Colors</th></tr><tr><th>Tool</th><td></td></tr>"
    "<tr><th>Renewable</th><td>Yes</td></tr></table>"
)


def test_infobox_rows_become_facts():
    assert infobox_facts_get(INFOBOX) == "Biomes: Dark Forest, Plains; Renewable: Yes"
    assert infobox_facts_get('<table class="wikitable"><tr><th>a</th><td>b</td></tr></table>') == ""

    long_row = "<tr><th>Biomes</th><td>" + "x" * 900 + "</td></tr>"
    assert len(infobox_facts_get(f'<table class="infobox-rows">{long_row * 2}</table>')) == 400


def test_infobox_facts_are_in_the_snippet():
    url, media, body = OAK
    wiki, _ = provider({"https://minecraft.test/w/Oak_tree": (url, media, body + INFOBOX)})
    snippet = wiki.search("oak trees in minecraft", limit=5).results[0].snippet
    assert snippet.startswith("Oak: Biomes: Dark Forest, Plains; Renewable: Yes. ")


TABLES = (
    '<table class="wikitable" data-description="History"><tr><td>1.0</td><td>diamond pickaxe</td></tr></table>'
    '<table class="wikitable"><tr><th>Tool</th><th>Time</th></tr>'
    "<tr><td>Iron pickaxe</td><td>41.6</td></tr><tr><th>Diamond pickaxe</th><td>9.4{ \"item\": 1 }</td></tr>"
    '<tr><td rowspan="2">Diamond pickaxe</td><td>8</td><td>fast</td></tr></table>'
    '<table class="wikitable"><tr><th>DV</th><th>Description</th></tr>'
    "<tr><td>4</td><td>Diamond Pickaxe</td></tr></table>"
    '<table class="navbox"><tr><td>Diamond</td><td>Pickaxe</td></tr></table>'
)


def test_table_rows_about_the_question_are_read():
    rows = table_rows_get(TABLES, {"diamond", "pickaxe"})
    # Not the row with a cell more than the headers: which is which is unknown.
    assert rows == "Tool: Diamond pickaxe, Time: 9.4"
    assert table_rows_get(TABLES, {"golden"}) == ""
    assert table_rows_get(TABLES, set()) == ""


def test_table_rows_are_in_the_snippet():
    url, media, body = "https://minecraft.test/w/Obsidian", "text/html", html_page(
        "Obsidian \u2013 Minecraft Wiki", "Obsidian is a dark block found near lava in many places."
    )
    wiki, _ = provider({"https://minecraft.test/w/Obsidian": (url, media, body + TABLES)})
    snippet = wiki.search("mine obsidian diamond pickaxe in minecraft", limit=5).results[0].snippet
    assert "Tool: Diamond pickaxe, Time: 9.4" in snippet


def article(title, snippet, url=None):
    return SearchProviderResult(
        title=title, url=url or "https://en.wikipedia.org/wiki/X", snippet=snippet
    )


@pytest.mark.parametrize(
    ("query", "title", "snippet"),
    [
        ("who wrote pride and prejudice", "Pride and Prejudice", "A novel by Jane Austen."),
        ("who wrote the novel Middlemarch?", "Middlemarch", "A novel by George Eliot."),
        ("where is Machu Picchu?", "Machu Picchu", "A citadel in Peru."),
        ("capital of australia", "Australia", "Its capital is Canberra."),
        ("who invented the telephone", "Telephone", "It was invented by Alexander Graham Bell."),
        ("who directed Jaws", "Jaws (film)", "A thriller directed by Steven Spielberg."),
        ("who won the 1998 world cup", "1998 FIFA World Cup", "France won the title."),
    ],
)
def test_wiki_answer(query, title, snippet):
    result = article(title, snippet)
    assert WikiRules({}).answer(query, [result]) is result


@pytest.mark.parametrize(
    ("query", "title", "snippet"),
    [
        ("How high can a cat jump?", "Cat", "Cats jump."),
        ("how does robots.txt work", "Robots.txt", "A file."),
        ("what is the difference between TCP and UDP", "TCP", "Unlike UDP, TCP is reliable."),
        ("how many legs does a cat have?", "Cat", "A cat has legs."),
        ("what is the largest city in Australia", "Australia", "Its largest city is Sydney."),
        # An overview needs more than one page.
        ("what is sqlite?", "SQLite", "A database engine."),
        ("Linux Mint", "Linux Mint", "A Linux distribution."),
        ("tell me about Linux Mint", "Linux Mint", "A Linux distribution."),
        # A topic word the page does not have, or a title about something more.
        ("capital of australia", "Australia", "A country."),
        ("who was the first governor of the mars colony?", "Mars", "A planet and colony."),
        ("who wrote pride and prejudice", "Pride and Prejudice and Zombies", "A parody."),
        ("what is mercury", "Mercury (planet)", "A planet."),
        # The page does not say, or is about every year's event.
        ("who invented the telephone", "Telephone", "A device for talking."),
        ("who won the 1998 world cup", "1998 FIFA World Cup", "It was held in France."),
        ("who won the super bowl", "Super Bowl", "Green Bay won the first one."),
        ("who won the 1998 world cup", "World Cup", "France won in 1998."),
    ],
)
def test_no_wiki_answer(query, title, snippet):
    assert WikiRules({}).answer(query, [article(title, snippet)]) is None


def test_who_won_needs_a_single_fitting_event():
    cups = [article(f"1999 {sport} World Cup", "Australia won.") for sport in ("Cricket", "Rugby")]
    assert WikiRules({}).answer("who won the 1999 world cup", cups) is None
    assert WikiRules({}).answer("who won the 1999 rugby world cup", cups) is cups[1]


def test_only_wiki_pages_can_end_the_search():
    web = article("Emma", "By Jane Austen.", url="https://blog.test/emma")
    assert WikiRules(LABELS).answer("who wrote emma", [web]) is None

    creeper = article("Creeper - Minecraft Wiki", "It drops gunpowder.", url="https://minecraft.test/w/Creeper")
    assert WikiRules(LABELS).answer("creeper gunpowder in minecraft", [creeper]) is creeper
    # The wiki's own name is not a fact asked for.
    assert WikiRules(LABELS).answer("what is a creeper in minecraft", [creeper]) is None


def test_only_pages_about_the_subject_go_above_web_pages():
    rules = WikiRules(LABELS)
    jump = "How high can a cat jump?"
    assert not rules.subject_page(jump, article("Black Cat (manga)", "x"))
    assert not rules.subject_page(jump, article("Red Cat Ramen", "x"))
    assert not rules.subject_page(jump, article("Cat", "x"))
    assert rules.subject_page("How do you use an abacus?", article("Abacus", "x"))
    assert not rules.subject_page("abacus", article("Abacus", "x", url="https://blog.test/"))
    # The question named Minecraft, so all of its wiki is on topic.
    log = article("Log - Minecraft Wiki", "x", url="https://minecraft.test/w/Log")
    assert rules.subject_page("oak logs in minecraft", log)
