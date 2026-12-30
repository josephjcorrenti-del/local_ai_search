import pytest

from local_ai_search.source_conflicts import (
    OPINION_LINE,
    conflict_notes,
    different_figures,
    is_opinion,
    opinion_said,
)


def sources(*snippets):
    return [
        {"rank": rank, "title": "T", "url": f"https://{rank}.test/", "snippet": snippet}
        for rank, snippet in enumerate(snippets, start=1)
    ]


PETS = sources(
    "Feb 07, 2023 Most presidents kept pets. 43 out of 46 presidents have had pets.",
    "Dogs are popular. James K. Polk and Donald Trump were the only presidents to not own a pet.",
    "Only James K. Polk and two others did not have any presidential pets.",
    "The US has had 45 presidents and more pets. Of 45, only four presidents were without pets.",
)


@pytest.mark.parametrize(
    "query",
    ["what is the best pie?", "are tabs or spaces better for indenting code?", "is chess overrated", "best laptop 2026"],
)
def test_opinion_questions(query):
    assert is_opinion(query, [])
    assert "matter of opinion" in conflict_notes(query, [])[0]


@pytest.mark.parametrize(
    "query",
    [
        "how many sides does a square have?",
        "best way to clean a cast iron pan",
        "what is the best-selling book",
        "how do I sleep better",
        "I have $500 at 22% APR, which is better to pay off first",
        "which loan is better to pay the least interest",
        "is a whale a fish",
    ],
)
def test_questions_with_an_answer_are_not_opinions(query):
    assert not is_opinion(query, [])


def test_two_sites_calling_it_a_debate_make_a_yes_no_question_an_opinion():
    debated = sources("The great debate.", "A controversial question.", "A sausage in a bun.")
    assert is_opinion("is a hot dog a sandwich?", debated)
    assert not is_opinion("is a hot dog a sandwich?", debated[1:])
    # Only yes/no questions: a page on history mentions debates.
    assert not is_opinion("what is a hot dog", debated)


def test_an_answer_that_reads_as_a_verdict_gets_the_opinion_line():
    pie = "what is the best pie?"
    assert opinion_said(pie, [], "- Pecan [5]") == f"{OPINION_LINE}\n\n- Pecan [5]"
    for answer in ("The best pie is subjective.", "This is a matter of opinion: ...", ""):
        assert opinion_said(pie, [], answer) == answer
    assert opinion_said("how many sides does a square have?", [], "Four.") == "Four."


def test_numbered_lists_are_repeated_next_to_the_question():
    page = "[Numbered list on this page: 1. Sweet Potato Pie; 2. Pumpkin Pie; 3. Pecan Pie; 4. Apple] Pecan is ..."
    notes = conflict_notes("what is the best pie?", sources("Pies are baked.", page))
    assert notes[-1] == "- [2] lists: 1. Sweet Potato Pie; 2. Pumpkin Pie; 3. Pecan Pie"
    assert len(conflict_notes("what is the best pie?", sources("Pies are baked."))) == 1


def test_different_counts_are_quoted_from_each_source():
    """Regression: "all 46 presidents", which no source said."""
    assert different_figures("how many presidents had pets?", PETS) == [
        (1, "43 out of 46 presidents have had pets."),
        (2, "James K. Polk and Donald Trump were the only presidents to not own a pet."),
        (3, "Only James K. Polk and two others did not have any presidential pets."),
        (4, "Of 45, only four presidents were without pets."),
    ]
    notes = conflict_notes("how many presidents had pets?", PETS)
    assert '- [1] says: "43 out of 46 presidents have had pets."' in notes


@pytest.mark.parametrize(
    ("query", "snippets"),
    [
        # The same figure, in digits and words.
        ("how many legs does a cat have?", ("Cats have 4 legs.", "A cat has four legs.")),
        # One source, a year, or a sentence about something else.
        ("how many presidents had pets?", ("43 presidents had pets.", "Presidents like pets.")),
        ("how many presidents had pets?", ("43 presidents had pets.", "In 2023 presidents had pets.")),
        ("how many presidents had pets?", ("43 presidents had pets.", "There are 12 zoos.")),
        # Not a count: the figure near the topic is often something else.
        ("how tall is Everest?", ("Everest is 700 km from the sea.", "Water boils at 160 on Everest.")),
    ],
)
def test_no_note_without_a_conflict(query, snippets):
    assert conflict_notes(query, sources(*snippets)) == []


def test_one_site_does_not_disagree_with_itself():
    pages = [{**page, "url": "https://same.test/"} for page in PETS]
    assert different_figures("how many presidents had pets?", pages) == []


def test_mens_and_womens_records_are_both_asked_for():
    """Regression: the women's 8k record was given as the fastest ever."""
    page = "Home to womens' 8-kilometer world record (24:27.8), and held the men's world record (22:02.2)."
    question = "What is the fastest 8k ever run?"
    [note] = conflict_notes(question, sources("Fast.", page))
    assert "[2] has both" in note and "women's record" in note
    assert conflict_notes("fastest 8k ever run by a woman", sources(page)) == []
    assert conflict_notes(question, sources("The men's record is 22:01.")) == []
    assert conflict_notes("who holds the men's marathon record", sources(page)) == []
    assert conflict_notes("what is the fastest animal", sources("Men and women run slower.")) == []


def test_a_list_question_gets_the_names_as_lines_of_an_answer():
    from local_ai_search.source_conflicts import conflict_notes

    results = [
        {"rank": 1, "url": "https://a.test/", "snippet": "[Numbered list on this page: "
         + "; ".join(f"{n}. Book {n}, Ann" for n in range(1, 10)) + "] Text."},
        {"rank": 2, "url": "https://b.test/", "snippet": "No list."},
        {"rank": 3, "url": "https://c.test/", "snippet": "[List on this page: Gilead; book 1, Ann] Text."},
    ]
    note, *names = conflict_notes("how about books written in 2000", results)
    assert "Answer with a list of all the names" in note
    assert names == ["- Book 1, Ann [1][3]", *(f"- Book {n}, Ann [1]" for n in range(2, 6)), "- Gilead [3]"]


CHILL = "do i chill the dough before or after put in on the baking sheet? (about: cookies)"
CHILLING = [
    {"rank": 1, "url": "", "snippet": "Dough is mixed. Chilling gives flavor before anything else."},
    {"rank": 2, "url": "", "snippet": "- For cookies: scoop the balls first. Place them on a baking sheet, then chill the dough."},
    {"rank": 3, "url": "", "snippet": "You can chill the dough before scooping or after placing it on the baking sheet. Enjoy."},
]


def test_a_choice_is_answered_in_one_sentence_with_the_sources_own_words():
    from local_ai_search.answer_tidy import answer_tidy
    from local_ai_search.source_conflicts import choice_quotes, conflict_notes

    assert choice_quotes(CHILL, CHILLING) == [
        (3, "You can chill the dough before scooping or after placing it on the baking sheet."),
        (2, "For cookies: scoop the balls first. Place them on a baking sheet, then chill the dough."),
    ]
    assert "Answer in one sentence" in conflict_notes(CHILL, CHILLING)[0]
    assert answer_tidy(CHILL, CHILLING, "Either works [3]. But never chill it.") == (
        "Either works [3].\n\nWhat the sources say:\n\n"
        '- "You can chill the dough before scooping or after placing it on the baking sheet." [3]\n'
        '- "For cookies: scoop the balls first. Place them on a baking sheet, then chill the dough." [2]'
    )


def test_other_questions_offer_no_choice():
    from local_ai_search.source_conflicts import choice_quotes

    assert choice_quotes(CHILL, CHILLING[:2]) == []
    for question in ("how do i chill the dough on a baking sheet?", "can dogs eat dough or baking sheets?"):
        assert choice_quotes(question, CHILLING) == []
