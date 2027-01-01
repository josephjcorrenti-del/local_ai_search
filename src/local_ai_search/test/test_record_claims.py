import pytest

from local_ai_search.record_claims import record_get, record_unbacked, records_repaired

ASKED = "any vp and president twice?"
NIXON = "Richard Nixon is the only American President in the history of the US elected twice as Vice President and President."


def source(rank, text):
    return {"rank": rank, "title": f"Page {rank}", "url": f"https://s{rank}.test/", "snippet": text}


SOURCES = [source(1, f"# {NIXON}"), source(2, "The president is the head of state.")]


def test_a_claim_that_lost_its_condition_is_given_as_the_source_has_it():
    answer = (
        "Richard Nixon was elected to both twice [1]. He is the only person who has been both Vice President "
        "and President of the United States [2].\n\n- Another line [2]."
    )
    assert records_repaired(ASKED, SOURCES, answer) == (
        f'Richard Nixon was elected to both twice [1]. According to [1]: "{NIXON}"\n\n- Another line [2].'
    )


@pytest.mark.parametrize(
    "sentence",
    [
        "This makes him the only individual to have been elected as both Vice President and President twice in U.S. history.",
        NIXON,
        # No claim about the world.
        "It was the first time he ran.",
        "The first step is to run.",
        "This should not be relied upon as the sole security measure.",
        "He was among the first.",
    ],
)
def test_what_stays(sentence):
    assert not record_unbacked(ASKED, SOURCES, sentence)
    assert records_repaired(ASKED, SOURCES, sentence + " More.") == sentence + " More."


@pytest.mark.parametrize(
    ("text", "sentence", "backed"),
    [
        (
            "It makes them the first nation to hold the men's and women's World Cups at the same time.",
            "This made them the first nation to hold both the men's and women's World Cups simultaneously.",
            True,
        ),
        (
            "Trump was the first president since William McKinley to not own a dog (115 years).",
            "Trump was the only president since William McKinley who did not own a dog (and so no pet).",
            True,
        ),
        ("Sally Ride was the first American woman in space.", "Sally Ride was the first woman in space.", False),
        ("Sally Ride was the first American woman in space.", "Sally Ride was the first U.S. woman in space.", True),
        (
            "Harrison died and Tyler became the first vice president to become president upon a death.",
            "John Adams was the first vice president to become president upon a death.",
            False,
        ),
        (
            "In 1841 he became the first vice president to become president upon a death.",
            "John Tyler was the first vice president to become president upon a death.",
            True,
        ),
        ("Yuri Gagarin flew into space in 1961.", "Yuri Gagarin became the first human in space.", False),
    ],
)
def test_a_source_must_say_it_of_the_same(text, sentence, backed):
    assert record_unbacked("tell me about it", [source(1, text)], sentence) is not backed


def test_the_question_asked_for_the_first():
    results = [source(1, "First governor on the planet became Paul Bremer.")]
    assert not record_unbacked("who was the first governor of mars?", results, "Bremer was the first governor of Mars.")


def test_only_the_end_of_a_sentence_goes_when_the_claim_is_there():
    results = [source(1, "Yuri Gagarin flew into space in 1961.")]
    answer = "Gagarin flew into space in 1961, becoming the first human in space [1]. He was 27."
    assert records_repaired("tell me about gagarin", results, answer) == "Gagarin flew into space in 1961 [1]. He was 27."


def test_a_line_goes_but_never_the_whole_answer_nor_code():
    results = [source(1, "Yuri Gagarin flew into space in 1961.")]
    claim = "Gagarin was the first human in space."
    assert records_repaired("gagarin?", results, f"- He flew in 1961 [1]\n- {claim}") == "- He flew in 1961 [1]"
    assert records_repaired("gagarin?", results, claim) == claim
    assert records_repaired("gagarin?", results, f"Run:\n```\n{claim}\n```\nDone.") == f"Run:\n```\n{claim}\n```\nDone."


def test_no_record():
    assert record_get("He had only two dogs.") is None


TYLER = "Harrison died and Tyler became the first vice president in history to become president upon a death."
BUSH = "Bush was the first sitting vice president to be elected president of the United States [1]."


def test_the_quote_is_about_the_same_person():
    results = [
        source(1, TYLER),
        {
            **source(2, "He became the first sitting vice president since Martin Van Buren to be elected president."),
            "title": "George H.W. Bush declares himself elected",
        },
    ]
    answer = f"George H. W. {BUSH} He presided over the count [2]."
    assert records_repaired("any vp who became president?", results, answer) == (
        'According to [2], about George H. W. Bush: "He became the first sitting vice president since Martin Van '
        'Buren to be elected president." He presided over the count [2].'
    )
    # "He" is the one named before.
    answer = "George H. W. Bush won. He was the first sitting vice president to be elected president."
    assert TYLER not in records_repaired("any vp who became president?", results[:1], answer)


def test_what_follows_a_removed_sentence_keeps_its_subject():
    results = [source(1, TYLER)]
    assert records_repaired("any vp?", results, f"George H. W. {BUSH} He presided over the count.") == (
        "George H. W. Bush presided over the count."
    )
    assert records_repaired("any vp?", results, f"George H. W. {BUSH} His term ended in 1993.") == (
        "George H. W. Bush's term ended in 1993."
    )
    assert records_repaired("which ship?", results, "The ship was the first nuclear carrier [1]. It sailed in 1962.") == (
        "The ship was the first nuclear carrier (none of the pages I found says so) [1]. It sailed in 1962."
    )
