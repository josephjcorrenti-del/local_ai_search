import pytest

from local_ai_search.answer_tidy import answer_tidy, consensus_removed, repeated_items_merged

PIE = "what is the best pie?"
RANKED = [
    {
        "rank": 2,
        "title": "Best Pies, Ranked",
        "url": "https://pies.test/",
        "snippet": "[Numbered list on this page: 1. Sweet Potato Pie; 2. Pumpkin Pie; 3. Pecan Pie] Pies.",
    }
]


def test_a_repeated_bullet_goes_and_its_sources_stay():
    """Regression: SkyUI twice in one list."""
    answer = "Mods:\n\n- SkyUI (by SkyUI Team) - [1]\n- USSEP [2]\n- SkyUI (by SkyUI Team) - [1] [5]\n\nDone."
    assert repeated_items_merged(answer) == (
        "Mods:\n\n- SkyUI (by SkyUI Team) - [1] [5]\n- USSEP [2]\n\nDone."
    )


def test_a_name_with_its_acronym_is_the_same_name():
    assert repeated_items_merged("- The Patch [1]\n- The Patch (USSEP) [1][3]") == "- The Patch [1] [3]"


@pytest.mark.parametrize(
    "answer",
    [
        "- SkyUI [1]\n- SkyUI for LE [1]",
        # Another list, another parent, items with their own lines, and code.
        "Windows:\n- Install it\n\nLinux:\n- Install it",
        "- Tabs\n  - Simple\n- Spaces\n  - Simple",
        "- Pros\n  - a\n- Pros\n  - b",
        "```yaml\n- run: a\n- run: a\n```",
        "No list.",
    ],
)
def test_other_bullets_stay(answer):
    assert repeated_items_merged(answer) == answer


def test_a_claimed_consensus_goes():
    assert consensus_removed("Pecan [4]. The consensus is that pecan wins.\n\nEnd.") == "Pecan [4].\n\nEnd."
    assert consensus_removed("Pecan [4]. So pecan pie seems to be favored over apple.") == "Pecan [4]."
    for kept in ("There is no consensus.", "There isn't a single consensus on pie.", "Pecan [4]."):
        assert consensus_removed(kept) == kept


def test_pie_keeps_the_ranking_the_answer_left_out():
    answer = (
        "This is a matter of opinion.\n\n- Pecan is best [4].\n\n"
        "While sweet potato pie is number 1 [2], the consensus is that pecan pie is special."
    )
    assert answer_tidy(PIE, RANKED, answer) == (
        "This is a matter of opinion.\n\n- Pecan is best [4].\n\nAlso in the sources:\n\n"
        "- [2] lists: 1. Sweet Potato Pie; 2. Pumpkin Pie; 3. Pecan Pie"
    )
    complete = "This is a matter of opinion: sweet potato pie [2] or pecan [4]."
    assert answer_tidy(PIE, RANKED, complete) == complete


def test_factual_answers_may_report_a_consensus():
    answer = "The scientific consensus is that the climate is warming."
    assert answer_tidy("what do scientists say about climate change", [], answer) == answer


LISTS = [
    {"rank": 1, "url": "https://a.test/", "snippet": "[Numbered list on this page: 1. The Road, Ann, 2006; "
     "2. Gilead by Bo (2004); 3. Autumn; 4. Atonement; 5. Austerlitz; 6. Sixth] Text."},
    {"rank": 2, "url": "https://b.test/", "snippet": "[List on this page: Venus; Mars] Text."},
]
BOOKS = "how about books written in the 21st century"


def test_a_short_list_gets_more_names_from_the_list_it_used():
    assert answer_tidy(BOOKS, LISTS, "- Gilead by Bo, 2004 [1][2]") == (
        "- Gilead by Bo, 2004 [1][2]\n\nMore from the same list:\n\n"
        "- The Road, Ann, 2006 [1]\n- Autumn [1]\n- Atonement [1]\n- Austerlitz [1]"
    )


def test_a_list_is_left_alone_when_long_enough_or_not_used():
    full = "- The Road [1]\n- Gilead [1]\n- Autumn [1]\n- Atonement [1]\n- Austerlitz [1]"
    assert answer_tidy(BOOKS, LISTS, full) == full
    # No name of the list in the answer: it did not fit the question.
    assert answer_tidy(BOOKS, LISTS, "None of them [1].") == "None of them [1]."
    assert answer_tidy("which books have a road in them", LISTS, "- The Road [1]") == "- The Road [1]"


def test_an_uncited_remark_after_a_list_goes():
    full = "Books:\n\n- The Road [1]\n- Gilead [1]\n- Autumn [1]\n- Atonement [1]\n- Austerlitz [1]\n  a novel"
    assert answer_tidy(BOOKS, LISTS, f"{full}\n\nSome are from earlier centuries.") == full
    cited = f"{full}\n\nThe Road won a prize [1]."
    assert answer_tidy(BOOKS, LISTS, cited) == cited
    # Without a list from the pages, answers keep their last words.
    plain = "- Gilead [1]\n\nThat is all."
    assert answer_tidy(BOOKS, [{"rank": 1, "url": "", "snippet": "Text."}], plain) == plain
