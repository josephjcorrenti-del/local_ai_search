"""Chunk-based relevance and the shared result filter."""

from __future__ import annotations

import pytest

from local_search.provider_contract import SearchProviderResult
from local_search.query_relevance import (
    chunks_needed,
    query_chunks,
    query_search_text,
    same_question,
    text_relevant,
    text_words,
    word_normalize,
)
from local_search.result_filter import (
    ResultFilterSettings,
    domain_excluded,
    domains_parse,
    dropped_text,
    non_latin_share,
    results_filter,
)

# --- chunks ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("question", "chunks"),
    [
        ("where do i find oak trees in Minecraft?", (("oak", "tree"), ("minecraft",))),
        ("what is the difference between TCP and UDP", (("tcp",), ("udp",))),
        (
            "how do I create a python virtual environment?",
            (("python", "virtual", "environment"),),
        ),
        ("how many presidents had pets?", (("president",), ("pet",))),
        ("Linux Mint", (("linux", "mint"),)),
        ("chmod 600", (("chmod", "600"),)),
        ("what is sqlite?", (("sqlite",),)),
    ],
)
def test_query_chunks(question, chunks):
    assert query_chunks(question) == chunks


def test_query_chunks_fall_back_to_asking_words():
    assert query_chunks("how does it work") == (("work",),)


def test_query_chunks_drop_number_only_chunks():
    chunks = query_chunks("I owe $2,000 at 18% APR")

    assert ("2", "000") not in chunks
    assert ("18", "apr") in chunks


def test_query_chunks_of_nothing_meaningful_are_empty():
    assert query_chunks("is it?") == ()
    assert not text_relevant("is it?", "anything at all")


@pytest.mark.parametrize(
    ("word", "normalized"),
    [("trees", "tree"), ("cities", "city"), ("glass", "glass"), ("bus", "bus"),
     ("analysis", "analysis"), ("pets", "pet"), ("tcp", "tcp")],
)
def test_word_normalize(word, normalized):
    assert word_normalize(word) == normalized


def test_chunks_needed_relaxes_only_long_questions():
    assert [chunks_needed(n) for n in range(1, 7)] == [1, 2, 3, 2, 3, 3]


# --- relevance -------------------------------------------------------------

RELEVANCE_CASES = [
    ("where do i find oak trees in Minecraft?", "Oak trees in your garden",
     "Where to find oak trees and how to plant them.", False),
    ("where do i find oak trees in Minecraft?", "Minecraft servers",
     "Find the best Minecraft servers to join.", False),
    ("where do i find oak trees in Minecraft?", "Minecraft oak tree guide",
     "Oak trees grow in forest and plains biomes.", True),
    ("what is the difference between TCP and UDP", "Black, green, and white tea",
     "What is the difference between black and green tea?", False),
    ("what is the difference between TCP and UDP", "TCP vs UDP",
     "TCP is connection-oriented; UDP is connectionless.", True),
    ("how do I create a python virtual environment?",
     "How to Create a New Text File in Python", "Create a text file with open().", False),
    ("how do I create a python virtual environment?", "venv",
     "Create a virtual environment for Python with python -m venv.", True),
    ("how many presidents had pets?", "Springtails as pets",
     "Springtails are tiny insects some people keep as pets.", False),
    ("how many presidents had pets?", "Presidential pets",
     "Most U.S. presidents kept pets in the White House.", True),
    ("Linux Mint", "Mint tea", "Fresh mint leaves in hot water.", False),
    ("Linux Mint", "Linux Mint", "A Linux distribution based on Ubuntu.", True),
    # Every word of a two-word chunk is required since 2026-12-23: the
    # synonym "moving" no longer stands in for "converting". Since
    # 2026-12-24 a title that carries the rest of the topic ("people",
    # "windows 11") may miss that chunk, so this page is kept again.
    ("are people converting to windows 11",
     "3 reasons people are moving from Windows 11 back to Windows 10", "", True),
    # Without such a title the chunk is still required.
    ("are people converting to windows 11",
     "", "3 reasons people are moving from Windows 11 back to Windows 10", False),
    ("are people converting to windows 11",
     "People converting to Windows 11 slowly", "", True),
    # Regression: stock photos of cats answered "how high can a cat jump".
    ("How high can a cat jump?",
     "487,283 Cats Stock Photos and High-Res Images - Getty Images",
     "Browse authentic cats stock photos, high-res images, and pictures.", False),
    ("How high can a cat jump?", "How High Can Cats Jump? - Fluffy Tamer",
     "According to experts, the average cat can jump up to six times its height.", True),
    # Regression: "recommend" was a topic word and rejected every tea guide.
    ("Can you recommend a tea that for winter?",
     "Seasonal Teas: Top 10 Best Teas For Winter And Summer", "", True),
    ("Can you suggest a tea for winter?", "Winter tires buying guide", "", False),
]


@pytest.mark.parametrize(("question", "title", "text", "expected"), RELEVANCE_CASES)
def test_text_relevant(question, title, text, expected):
    assert text_relevant(question, text, title=title) is expected


def test_chunks_must_meet_in_one_passage():
    text = "Minecraft has many biomes.\nOak trees are common in parks."

    assert not text_relevant("where do i find oak trees in Minecraft?", text)


def test_long_question_needs_about_half_its_chunks():
    question = (
        "I have three credit cards: $500 at 22% APR, $2,000 at 18% APR, and "
        "$4,000 at 25% APR. If I want to pay the least total interest, which "
        "card should I pay off first, and why?"
    )

    assert text_relevant(
        question,
        "Pay off the card with the highest APR first to save on total interest.",
        title="Which credit card should you pay off first?",
    )
    assert not text_relevant(question, "Earn rewards on every purchase.", title="Credit cards")


# --- result filter ---------------------------------------------------------


def test_domains_parse_normalizes_and_dedupes():
    assert domains_parse(" www.Instagram.com, tiktok.com,\n x.com , tiktok.com,") == (
        "instagram.com",
        "tiktok.com",
        "x.com",
    )


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.instagram.com/p/1", True),
        ("https://instagram.com/", True),
        ("https://notinstagram.com/", False),
        ("https://example.com/instagram.com", False),
        ("not a url", False),
    ],
)
def test_domain_excluded(url, expected):
    assert domain_excluded(url, ("instagram.com",)) is expected


def test_non_latin_share():
    assert non_latin_share("Linux Mint and café") == 0.0
    assert non_latin_share("llama.cpp vs Ollama 深度对比：谁才是本地大模型部署的最优解") > 0.3
    assert non_latin_share("123 !!") == 0.0


def result(title, url, snippet=""):
    return SearchProviderResult(title=title, url=url, snippet=snippet)


def test_results_filter_drops_by_reason_and_keeps_order():
    results = [
        result("Ollama vs llama.cpp", "https://good.test/a", "Ollama and llama.cpp compared."),
        result("Ollama vs llama.cpp tips", "https://www.instagram.com/p/1", "Ollama llama.cpp"),
        result("llama.cpp vs Ollama 深度对比：谁才是本地大模型部署的最优解", "https://zh.test/b",
               "Ollama llama.cpp 本地大模型部署"),
        result("Cooking with llamas", "https://farm.test/c", "Llamas eat grass."),
        result("Ollama or llama.cpp?", "https://good.test/d", "Choosing Ollama or llama.cpp."),
    ]

    outcome = results_filter("ollama vs llama.cpp", results, ResultFilterSettings())

    assert [r.url for r in outcome.kept] == ["https://good.test/a", "https://good.test/d"]
    assert outcome.dropped == (
        ("excluded_domain", 1),
        ("non_latin_script", 1),
        ("not_relevant", 1),
    )
    assert dropped_text(outcome.dropped) == (
        "filtered out 3 results (excluded domain 1, non latin script 1, not relevant 1)"
    )
    # Each removed result and its reason, for `trace`.
    assert outcome.dropped_urls == (
        ("https://www.instagram.com/p/1", "excluded_domain"),
        ("https://zh.test/b", "non_latin_script"),
        ("https://farm.test/c", "not_relevant"),
    )


def test_results_filter_keeps_at_most_two_results_per_site():
    """Regression: four of five results for "What is the longest day of
    the year?" were near-copies from cgaa.org."""
    results = [
        result("Longest day of the year", f"https://{host}/{n}", "The longest day of the year is the solstice.")
        for n, host in enumerate(["www.cgaa.org", "cgaa.org", "cgaa.org", "other.test", "cgaa.org"])
    ]

    outcome = results_filter("What is the longest day of the year?", results, ResultFilterSettings())

    assert [r.url for r in outcome.kept] == [
        "https://www.cgaa.org/0", "https://cgaa.org/1", "https://other.test/3",
    ]
    assert outcome.dropped == (("same_site", 2),)

    one = results_filter("What is the longest day of the year?", results, ResultFilterSettings(max_per_site=1))
    assert [r.url for r in one.kept] == ["https://www.cgaa.org/0", "https://other.test/3"]


def test_results_filter_keeps_non_latin_results_for_non_latin_questions():
    results = [result("東京タワー", "https://jp.test/", "東京タワーの高さ")]

    outcome = results_filter("東京タワーの高さ", results, ResultFilterSettings())

    # The chunk rule cannot read this question, so relevance is not judged.
    assert [r.url for r in outcome.kept] == ["https://jp.test/"]
    assert outcome.dropped == ()


def test_results_filter_script_check_can_be_disabled():
    results = [result("Ollama vs llama.cpp 深度对比本地大模型部署最优解", "https://zh.test/",
                      "Ollama llama.cpp 深度对比本地大模型部署")]

    outcome = results_filter(
        "ollama vs llama.cpp",
        results,
        ResultFilterSettings(excluded_domains=(), latin_script_only=False),
    )

    assert len(outcome.kept) == 1
    assert dropped_text(outcome.dropped) is None


# --- names are required ------------------------------------------------------

CK3_QUESTION = "is there a playable character in CK3 that may help explain Putin's invasion of Ukraine?"


def test_names_are_found_by_digits_capitals_and_capitalization():
    from local_search.query_relevance import query_chunks

    chunks = query_chunks(CK3_QUESTION)
    names = set().union(*chunks.key_words.values())

    assert names == {"ck3", "putin", "ukraine"}
    assert set().union(*query_chunks("what is the difference between TCP and UDP").key_words.values()) == {"tcp", "udp"}
    # The first word is capitalized because it starts the sentence.
    assert query_chunks("Where do i find oak logs in minecraft?").key_words == {}


def test_long_question_needs_its_names_not_just_half_the_chunks():
    """Regression: Ukraine articles covered half the chunks without CK3."""
    from local_search.query_relevance import text_relevant

    ukraine_article = (
        "Here are three maps that explain why Ukraine is so important to Putin "
        "and how a Russian invasion might play out."
    )
    ck3_page = "Rurik is a playable character in CK3; Putin cites the Rus when he claims Ukraine."

    assert not text_relevant(CK3_QUESTION, ukraine_article, title="Putin's invasion explained")
    assert text_relevant(CK3_QUESTION, ck3_page, title="Rurik in CK3")


def test_names_do_not_change_short_questions_that_already_need_every_chunk():
    from local_search.query_relevance import text_relevant

    assert text_relevant(
        "will it rain in Boston tomorrow?",
        "Rain is likely in Boston tomorrow afternoon.",
        title="Boston weather",
    )
    assert not text_relevant(
        "will it rain in Boston tomorrow?",
        "Rain is likely tomorrow afternoon.",
        title="Weather",
    )


def test_result_filter_drops_off_subject_results_for_long_questions():
    results = [
        result("Russia-Ukraine crisis: Putin's invasion explained", "https://smh.test/",
               "Here are three maps that explain why Ukraine is so important to Putin."),
        result("Rurik - CK3 Wiki", "https://ck3.test/rurik",
               "Rurik is a playable character in CK3 whose heirs found Kievan Rus; Putin claims Ukraine through that history."),
    ]

    outcome = results_filter(
        CK3_QUESTION,
        results,
        ResultFilterSettings(excluded_domains=(), latin_script_only=False),
    )

    assert [r.url for r in outcome.kept] == ["https://ck3.test/rurik"]


def test_search_text_keeps_topic_words_as_written():
    from local_search.query_relevance import query_search_text

    assert query_search_text("Tell me about the uss enterprise") == "uss enterprise"
    # Not stemmed: "mars" stays "mars".
    assert query_search_text("who was the first governor of the mars colony?") == (
        "first governor mars colony"
    )
    assert query_search_text("ollama vs llama.cpp") == "ollama llama.cpp"
    assert query_search_text("what does chmod 600 do") == "chmod 600"
    # Only asking words: they are the topic.
    assert query_search_text("how does it work") == "work"


def test_search_text_keeps_two_letter_abbreviations():
    from local_search.query_relevance import query_search_text

    # "DC" is what says which Pittsburg.
    assert query_search_text("How far is Pittsburg from DC?") == "Pittsburg DC"
    assert query_search_text("what is AI?") == "AI"
    assert query_search_text("is it ok to go") == "is it ok to go"


def test_title_carrying_the_topic_may_miss_one_chunk():
    from local_search.query_relevance import text_relevant

    question = "are people converting to windows 11"
    snippet = "Windows 11's market share is now at 73 percent."

    assert text_relevant(question, snippet, title="Windows 11 has finally taken over")
    # Without the title carrying "windows 11", the missing chunk drops it.
    assert not text_relevant(question, snippet, title="Market report")
    # One title word is not enough.
    assert not text_relevant(
        "Where do i find oak logs in minecraft?",
        "Craft a fence from planks in Minecraft.",
        title="How to make a fence in Minecraft",
    )


def test_title_must_carry_each_chunk_as_a_phrase():
    from local_search.query_relevance import text_relevant

    question = "why did Jefferson davis get his land back?"

    assert not text_relevant(question, "", title="Davis v. Jefferson Sav. & Loan Ass'n :: 1991")
    assert not text_relevant(question, "", title="Jefferson v. Davis, 25 N.J.Super. 135")
    # Ignored words inside the phrase are skipped: "winter is coming".
    assert text_relevant(
        "what franchise is concerned about winter coming",
        "",
        title="HBO shows, Game of Thrones franchise news - Winter is Coming",
    )


def test_roman_numerals_and_number_words_read_as_digits():
    from local_search.query_relevance import query_chunks, text_relevant, word_normalize

    assert [word_normalize(w) for w in ("ii", "viii", "two", "twelve")] == ["2", "8", "2", "12"]
    # Single letters and "one" are left alone.
    assert [word_normalize(w) for w in ("i", "v", "x", "one")] == ["i", "v", "x", "one"]
    assert list(query_chunks("who won world war ii")) == list(query_chunks("Who won World war 2?"))
    assert text_relevant("world war two", "", title="World War II")


@pytest.mark.parametrize(
    ("query", "other"),
    [
        ("When is the longest day of the year?", "What is the longest day of the year?"),
        ("how do I use an abacus", "How do you use an abacus?"),
        ("who won world war ii", "Who won World war 2?"),
    ],
)
def test_same_question_in_other_words(query, other):
    assert same_question(query, other)
    assert same_question(other, query)


@pytest.mark.parametrize(
    ("query", "other"),
    [
        # Each was answered from pages saved for the other.
        ("How far is Pittsburgh from DC?", "How far is Pittsburg, California from DC?"),
        ("what is today?", "what is the price of bitcoin today"),
        ("Game of Thrones winter coming", "what franchise is concerned about winter coming"),
        # Words that are not topics but change the answer.
        ("How far is Pluto?", "How old is Pluto?"),
        ("is coffee good for you", "is coffee bad for you"),
        ("rain in Boston tomorrow", "rain in Boston yesterday"),
        ("what is python", "what is the latest python"),
        ("most populous state", "least populous state"),
        ("How far is Pittsburgh from DC?", "How far is Pittsburgh from LA?"),
        ("what is C", "what is C++"),
        # No topic to compare.
        ("what is it?", "what is this?"),
    ],
)
def test_different_questions_are_not_the_same(query, other):
    assert not same_question(query, other)
    assert not same_question(other, query)


def test_stable_version_question_keeps_the_release_page():
    """Regression: all five postgresql.org pages were dropped."""
    assert text_relevant(
        "what is the latest stable version of PostgreSQL?",
        "The PostgreSQL Global Development Group today announced the release of PostgreSQL 19, the latest version.",
        title="PostgreSQL 19 Released!",
    )


def test_distances_match_in_any_spelling():
    """Regression: "8k" was dropped as too short, and records pages with it."""
    from local_search.query_relevance import (
        distances_joined,
        query_chunks,
        query_search_text,
        same_question,
        text_relevant,
    )

    question = "What is the fastest 8k ever run?"
    assert list(query_chunks(question)) == [("8km",)]
    assert query_search_text(question) == "fastest 8k run"

    for title in ("All-Time 8 km Road : World Men", "National Records- 8 kilometers Road", "Women's 8-kilometer record"):
        assert text_relevant(question, "22:01.1 Stephen Sambu", title=title), title

    for title in ("Fastest lap", "Can you outrun the world's fastest animals?", "Fastest 5k run", "Fastest 18 km run"):
        assert not text_relevant(question, "The fastest ever run.", title=title), title

    assert text_relevant("best 10k run in Ohio", "The best 10 km run in Ohio")
    assert same_question("fastest 8k run", "fastest 8 km run")
    assert distances_joined("a 3.1 mile run") == "a 3p1mile run"

    for text in ("$8k", "10,000 km", "v2.8k", "8 kings", "4 minutes"):
        assert distances_joined(text) == text


def test_get_started_is_not_a_topic() -> None:
    question = "how do i get started modding in minecraft?"

    assert query_chunks(question) == (("modding",), ("minecraft",))
    assert query_chunks("Getting started with Python") == (("python",),)
    assert query_search_text(question) == "modding minecraft"
    assert text_relevant(
        question, "To begin modding, install Java.", title="Minecraft Forge documentation"
    )
    assert not text_relevant(question, "The best seeds.", title="Minecraft seeds")
    # Still a topic word by itself, and still a different question.
    assert query_chunks("who started the chicago fire") == (("started",), ("chicago", "fire"))
    assert not same_question("get started with python", "what is python")


@pytest.mark.parametrize(
    "title",
    ["Four-dimensional space", "Is there a fourth dimension?", "4D spacetime", "The 4th dimension"],
)
def test_the_4th_dimension_is_found_however_it_is_written(title) -> None:
    assert text_relevant("what is the 4th dimension?", "", title=title)


def test_other_numbers_of_dimensions_do_not_match() -> None:
    assert not text_relevant("what is the 4th dimension?", "", title="Three-dimensional space")
    assert not text_relevant("best 3d printer", "", title="Best laser printer")
    assert text_words("vitamin D 3 dose") == ["vitamin", "d", "3", "dose"]


def test_a_sax_is_a_saxophone() -> None:
    assert text_relevant("ska bands with a baritone sax", "", title="Baritone saxophonists in ska bands")


def test_a_follow_up_with_its_topic_needs_the_topic_and_one_other_part() -> None:
    from local_search.query_relevance import best_passage_score, query_chunks, score_relevant

    def relevant(query, title, text):
        chunks = query_chunks(query)
        return score_relevant(chunks, best_passage_score(chunks, text, title=title), title=title)

    query = "mine has 2 and 5 on a row. is that base 16? (about: abacus)"
    assert relevant(query, "Suanpan", "The Chinese abacus was also used for counting in base-16.")
    assert not relevant(query, "Hexadecimal", "Base 16 uses the digits 0 to 9 and A to F.")
    assert not relevant(query, "Abacus", "A calculating tool.")
    # Its one other part is still needed.
    assert not relevant("any with a baritone sax? (about: ska bands)", "Ska bands", "Madness and The Specials.")
    # Written by a user, not a topic: nothing changes.
    assert not getattr(query_chunks("what is a sonnet about"), "with_topic")


def test_another_one_needs_any_word_of_the_topic():
    query = "how about chrome? (about: good browsers privacy)"
    assert text_relevant(query, "Chrome settings that enhance your online privacy")
    assert text_relevant(query, "Chrome is a web browser")
    assert not text_relevant(query, "Chrome plating protects steel")
    assert not text_relevant(query, "Firefox is a browser with more privacy")
    # Asked about the topic itself, all of it is still needed.
    assert not text_relevant("does that have 2 rows? (about: iron cross)", "2 rows of iron nails")
