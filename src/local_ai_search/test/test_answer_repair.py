from datetime import date

import pytest

from local_ai_search.answer_repair import answer_repaired

ENGINEERS = "how many engineers are in the US?"
SOURCES = [
    {"rank": 1, "title": "Engineer", "snippet": "An engineer practises engineering."},
    {"rank": 3, "title": "List", "snippet": "There are 15685 companies, 13% in Texas. Median pay is $184,300."},
    {"rank": 5, "title": "How many", "snippet": "Employers reported 1,800,740 jobs in May 2025. In all 2.7 million."},
]
DAY = date(2026, 12, 30)


def repaired(answer, question=ENGINEERS):
    return answer_repaired(question, SOURCES, answer, today=DAY)


@pytest.mark.parametrize(
    ("written", "right"),
    [
        ("[1] There were 1,800,740 jobs.", "[5] There were 1,800,740 jobs."),
        ("There were 1,800,740 jobs [1][3].", "There were 1,800,740 jobs [5]."),
        ("There were 1,800,740 jobs. [1] More follow.", "There were 1,800,740 jobs [5]. More follow."),
        # Each number has its own statement.
        ("- 15,685 firms [1] and 2.7 million people [5].", "- 15,685 firms [3] and 2.7 million people [5]."),
        # One of the two is right, the other half is missing.
        ("Of 15,685 firms, 2.7 million people [3].", "Of 15,685 firms, 2.7 million people [3][5]."),
    ],
)
def test_a_wrong_source_number_is_corrected(written, right):
    assert repaired(written) == right


@pytest.mark.parametrize(
    "answer",
    [
        "There were 1,800,740 jobs [5].",
        "Engineers build things [3].",
        "About 1.8 million work there [5].",
        "Today is 30 December 2026, tomorrow December 31.",
        "In the 21st century, 100% of them count.",
        "```\nx = 98765 [1]\n```",
        "| Texas | 98,765 |",
    ],
)
def test_what_is_right_or_in_doubt_stays(answer):
    assert repaired(answer) == answer


def test_a_made_up_number_goes_with_its_heading():
    answer = "## Jobs\nThere were 1,800,740 jobs [5]. Pay is over $180,000.\n\n## Pay\n- It is $99,123 a year.\n\nThe end."
    assert repaired(answer) == "## Jobs\nThere were 1,800,740 jobs [5].\n\nThe end."


def test_an_answer_is_not_emptied():
    assert repaired("It is 98,765.") == "It is 98,765."


def test_examples_and_calculations_stay():
    example = "Move the beads. Add 283 and 157."
    assert repaired(example, "how do i use an abacus?") == example
    assert repaired("Rest. Bake at 375\u00b0F.", "how do i use an oven?") == "Rest."
    owed = "Pay first. That leaves 3,350."
    assert repaired(owed, "i owe 5,000 at 24% and pay 1,650. what is left?") == owed


def test_only_the_made_up_end_goes_when_the_rest_is_right():
    assert repaired("There are 1,800,740 jobs, 13% in Texas and 6.53% in Maine [5].") == (
        "There are 1,800,740 jobs, 13% in Texas [3][5]."
    )
    assert repaired("Texas has 98,765 of the 1,800,740 jobs. Yes.") == "Yes."


def test_an_uncited_answer_gets_its_source_or_a_note():
    from local_ai_search.answer_repair import UNCITED_NOTE, uncited_answer_marked

    def marked(answer):
        return uncited_answer_marked(ENGINEERS, SOURCES, answer, today=DAY)

    assert marked("Employers reported 1,800,740 jobs in May. Nice.") == (
        "Employers reported 1,800,740 jobs in May [5]. Nice."
    )
    assert marked("It is \"median pay is $184,300\" now, as they write.") .endswith("[3].")
    assert marked("Walk on your hands every day.") == f"{UNCITED_NOTE}\n\nWalk on your hands every day."
    # Only the question's own words are shared.
    assert marked("Many engineers are in the US.").startswith(UNCITED_NOTE)
    for same in ("Yes [1].", "The sources do not say how many."):
        assert marked(same) == same


def test_a_range_must_be_one_range_of_the_source():
    sleep = [
        {"rank": 3, "title": "A", "snippet": "| Toddler | 1-2 years | 11-14 hours | | School | 6-12 years | 9-12 hours |"},
        {"rank": 5, "title": "B", "snippet": "School-age children (6-13 years) need 9-11 hours."},
    ]
    written = "- School-age (6-13 years): 9-11 hours [3]"
    assert answer_repaired("how much sleep?", sleep, written, today=DAY) == written.replace("[3]", "[5]")
    right = "- School-age (6-12 years): 9-12 hours [3]"
    assert answer_repaired("how much sleep?", sleep, right, today=DAY) == right


@pytest.mark.parametrize(
    ("sentence", "stays"),
    [
        ("Engineers in general (excluding electrical or electronics) earn $125,040.", False),
        ("Electrical and electronics engineers earn $125,040.", True),
        ("Electrical engineers earn $120,630.", True),
        ("Engineers earn $108,620 on the median.", True),
        ("Engineers earn between $108,620 and $125,040.", True),
        # No row of its own to compare with.
        ("Some specialists earn $125,040.", True),
    ],
)
def test_the_figure_of_another_row_is_removed(sentence, stays):
    table = [{"rank": 4, "title": "Pay", "snippet": (
        "2025 Median Pay | $125,040 per year. Electrical and electronics engineers : $125,040 "
        "Electrical engineers : $120,630 Engineers : $108,620 Total, all occupations : $50,980"
    )}]
    answer = f"Pay varies. {sentence}"
    assert answer_repaired("how much do they make?", table, answer, today=DAY) == (answer if stays else "Pay varies.")


def test_one_stray_citation_does_not_hide_an_answer_from_memory():
    from local_ai_search.answer_repair import MOSTLY_OWN_NOTE, uncited_answer_marked

    hands = [{"rank": 1, "title": "run hands", "snippet": "Run hands is slang for a fist fight between two people."}]
    own = (
        "This needs strong shoulders, flexible wrists and patience.\n"
        "- Begin with short periods near a padded wall.\n"
        "- Increase the distance slowly every single week.\n"
        "- Rest whenever your elbows or shoulders hurt badly.\n"
        "It is described in [1]."
    )
    question = "what if i would like to run on my hands?"
    assert uncited_answer_marked(question, hands, own, today=DAY) == f"{MOSTLY_OWN_NOTE}\n\n{own}"
    # The same words with a source that has them, and an answer too short to judge.
    backed = [{"rank": 1, "title": "Handstands", "snippet": own}]
    assert uncited_answer_marked(question, backed, own, today=DAY) == own
    short = "This needs strong shoulders, flexible wrists and patience [1]."
    assert uncited_answer_marked(question, hands, short, today=DAY) == short


def test_a_source_number_that_is_the_subject_stays_with_its_sentence():
    results = [
        {"rank": 1, "title": "A", "url": "https://a.test", "snippet": "Nixon was elected in 1968."},
        {"rank": 2, "title": "B", "url": "https://b.test", "snippet": "The office dates from 1789."},
    ]
    answer = "Nixon was elected in 1968 [1]. He cost $7,700 in all. [2] provides the history of the office since 1789."
    assert answer_repaired("tell me about nixon", results, answer) == (
        "Nixon was elected in 1968 [1]. [2] provides the history of the office since 1789."
    )
