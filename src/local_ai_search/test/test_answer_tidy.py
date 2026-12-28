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
