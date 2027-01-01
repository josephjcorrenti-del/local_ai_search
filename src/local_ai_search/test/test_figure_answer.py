import pytest

from local_ai_search import prompt_builder
from local_ai_search.figure_answer import (
    Quote,
    answer_kind,
    evidence_quotes,
    figure_answered,
    figure_prompt,
    figure_quotes,
)


def source(rank, title, snippet):
    return {"rank": rank, "title": title, "url": f"https://s{rank}.test/", "snippet": snippet}


CATS = [
    source(1, "How much do cats sleep?", "How much sleep do cats need? Most adult cats sleep between 12 and 16 hours each day."),
    source(2, "Cat sleep", "Most adult cats need 12 to 16 hours of sleep. They play for 2 hours."),
    source(3, "Why do cats sleep so much", "| Cat | Hours |\n| --- | --- |\n| Adult cat | 14 to 16 hours |\n| Senior cat (over 11 years) | 16 to 20 hours |"),
]
ASKED = "how much sleep do cats need?"


@pytest.mark.parametrize(
    "question",
    [
        "how do i bake bread?",
        "who wrote moby dick",
        "will 136 degrees F burn my skin?",
        "how many hours did i sleep last night?",
        "how much sleep do cats need and why?",
        "how tall is Everest and who climbed it first?",
    ],
)
def test_other_questions_are_left_alone(question):
    assert answer_kind(question) is None


def test_each_source_is_quoted_unless_it_says_nothing_new():
    assert figure_quotes(ASKED, CATS) == [
        Quote(2, "Most adult cats need 12 to 16 hours of sleep."),
        Quote(3, "", ("Adult cat: 14 to 16 hours", "Senior cat (over 11 years): 16 to 20 hours")),
    ]


def test_a_figure_of_something_near_is_not_the_answer():
    everest = source(1, "Mount Everest", "The closest sea to Mount Everest is the Bay of Bengal, almost 700 km away.")
    assert figure_quotes("how tall is Mount Everest?", [everest]) == []
    everest["snippet"] += " Mount Everest, at 8,848.86 m, is Earth's highest mountain."
    assert [quote.text for quote in figure_quotes("how tall is Mount Everest?", [everest])] == [
        "Mount Everest, at 8,848.86 m, is Earth's highest mountain."
    ]


def test_a_count_is_of_the_thing_asked_for():
    text = "The human body has 78 organs, if each bone is included. An adult has a bone mass of 10 kg."
    assert figure_quotes("how many bones are in the human body?", [source(1, "Human body", text)]) == []


def test_the_count_said_together_with_the_question_goes_first():
    results = [
        source(1, "Pets", "Owned by 33 out of 45 presidents, dogs are the most popular pet. Two presidents had pet alligators."),
        source(2, "Presidents", "Of them all, 43 out of 46 presidents have had pets at the White House."),
    ]
    assert [quote.rank for quote in figure_quotes("how many presidents had pets?", results)] == [2, 1]


def test_a_wider_area_is_not_the_city():
    results = [
        source(1, "Philadelphia", "Philadelphia is the core of a metropolitan area with a population of 6,330,422."),
        source(2, "Philadelphia", "The population of Philadelphia is about 1.57 million."),
    ]
    assert [quote.rank for quote in figure_quotes("what is the population of Philadelphia?", results)] == [2]


def test_the_newest_figure_goes_first_for_what_changes():
    results = [
        source(1, "Washington", "Washington has a population of 7.6 million people."),
        source(2, "Washington", "The population of Washington was estimated at 7,958,180 in 2024."),
        source(3, "Washington", "The population of Washington was estimated at 7,705,281 in 2020."),
    ]
    quotes = figure_quotes("what is the population of washington?", results)
    assert quotes[0].rank == 2


def test_a_time_is_not_the_name_of_a_race():
    text = "Bannister broke the 4-minute mile. Bannister held the mile record for 46 days. Bannister ran the mile in 3:59.4."
    assert [quote.text for quote in figure_quotes("how fast did Bannister run the mile?", [source(1, "Mile", text)])] == [
        "Bannister ran the mile in 3:59.4."
    ]


def test_the_model_sees_the_first_quote_only():
    prompt = figure_prompt(ASKED, figure_quotes(ASKED, CATS))
    assert "need 12 to 16 hours" in prompt and "Senior" not in prompt


def test_the_sentence_gets_its_source_and_the_quotes_follow():
    answer = figure_answered(ASKED, figure_quotes(ASKED, CATS), "Adult cats sleep **12 to 16 hours** a day [9]. Kittens more.")
    assert answer == (
        "Adult cats sleep 12 to 16 hours a day [2].\n\n"
        "What the sources say:\n\n"
        '- "Most adult cats need 12 to 16 hours of sleep." [2]\n'
        "- By group [3]:\n  - Adult cat: 14 to 16 hours\n  - Senior cat (over 11 years): 16 to 20 hours"
    )


@pytest.mark.parametrize(
    "written",
    ["Cats need 18 hours of sleep.", "Cats need a lot of sleep.", "", "Broken by John Accola after 12 hours."],
)
def test_a_sentence_with_what_the_quote_lacks_is_left_out(written):
    assert figure_answered(ASKED, figure_quotes(ASKED, CATS), written).startswith("What the sources say:")


def test_number_words_and_digits_are_the_same():
    quotes = [Quote(1, "Cats have four legs."), Quote(2, "A cat has 4 legs.")]
    assert figure_answered("how many legs does a cat have?", quotes, "A cat has 4 legs.").startswith(
        "A cat has 4 legs [1].\n\nWhat the sources say:"
    )


def test_a_follow_up_uses_the_sentences_already_found():
    evidence = {"passages": [(4, "Approximately 5 million Iron Crosses were issued ...")], "results": []}
    assert evidence_quotes("how many are out there?", evidence) == [
        Quote(4, "Approximately 5 million Iron Crosses were issued ...")
    ]


def test_run_query_gives_the_model_the_quote_and_no_history(monkeypatch):
    calls = []

    def chat(query, **options):
        calls.append(options)
        return "Most adult cats sleep 12 to 16 hours a day."

    monkeypatch.setattr(prompt_builder.local_ai, "chat", chat)
    monkeypatch.setattr(prompt_builder, "answer_record", lambda *args, **kwargs: None)
    monkeypatch.setattr(prompt_builder, "last_sources_save", lambda *args, **kwargs: None)
    monkeypatch.setattr(prompt_builder.Checkpoints, "save", lambda *args: None)
    answer = prompt_builder.run_query(ASKED, {"artifact_type": "web_search_results", "results": CATS}, session_name="s")
    assert answer.startswith("Most adult cats sleep 12 to 16 hours a day [2].")
    assert calls[0]["history"] == "exclude" and "Sources:" not in calls[0]["orchestrator_context"]


def test_a_table_of_counts_needs_the_thing_as_its_column():
    table = "| Measure | {} |\n|---|---|\n| Employers | 1,800,740 |\n| Licensed (2025) | 537,991 |"
    results = [source(1, "How many engineers are there?", table.format("Engineers"))]
    assert figure_quotes("how many engineers are in the US?", results) == [
        Quote(1, "", ("Employers: 1,800,740", "Licensed (2025): 537,991"))
    ]
    results[0]["snippet"] = table.format("Firms")
    assert figure_quotes("how many engineers are in the US?", results) == []


def test_sources_with_no_figure_in_common_differ():
    quotes = [Quote(1, "There are 1.8 million engineers."), Quote(2, "There are 1.4 million engineers.")]
    assert "The sources differ, or do not all count the same:" in figure_answered("how many engineers?", quotes, "")


def test_an_exception_is_not_the_count():
    text = "Cats, like most mammals, have four legs. Cats with three legs, known as tripod cats, do well."
    assert [quote.text for quote in figure_quotes("how many legs does a cat have?", [source(1, "Cat legs", text)])] == [
        "Cats, like most mammals, have four legs."
    ]


@pytest.mark.parametrize(
    ("question", "title", "text"),
    [
        ("how far is the moon from the earth?", "Moon", "Light from the Moon to the Earth travels 300,000 kilometres per second."),
        ("what is the best temperature for coffee?", "Coffee", "On average the coffee's temperature was 8 \u00b0C less than at the start."),
        ("how much does a gallon of milk cost?", "Milk", "The average price for a gallon of milk sits near $4.On top of that, 00."),
    ],
)
def test_figures_that_are_no_answer(question, title, text):
    assert figure_quotes(question, [source(1, title, text)]) == []


def test_text_before_a_table_is_not_its_first_row():
    text = "Discover the tower and the long history behind all of its figures. Main figures: Height | 1,083 feet |\n| Old height | 1,024 feet |"
    (quote,) = figure_quotes("how tall is the Eiffel Tower?", [source(1, "Eiffel Tower", text)])
    assert quote.rows == ("Height: 1,083 feet", "Old height: 1,024 feet")


BOOMERS = "what percent of property is owned by boomers?"


def test_a_share_is_of_the_thing_and_of_the_group_asked_about():
    results = [
        source(1, "Baby Boomers Own Most Real Estate", "Back then, the Silent Generation owned 65 percent of property."),
        source(2, "Boomers", "Boomers own little property but hold 51.7% of the nation's total wealth."),
        source(
            3,
            "Boomers",
            "WASHINGTON \u2014 Baby boomers go on, owning nearly 41% of all property, almost double that of millennials.",
        ),
    ]
    assert figure_quotes(BOOMERS, results) == [
        Quote(3, "Baby boomers go on, owning nearly 41% of all property, almost double that of millennials.")
    ]
    assert figure_quotes("what share of property do millennials own?", results) == []


@pytest.mark.parametrize(
    ("question", "text", "fits"),
    [
        ("what percent of the population is left-handed?", "About 10% of the population is left-handed.", True),
        ("what percentage of the earth is water?", "About 71 percent of the Earth's surface is water.", True),
        ("what percentage of americans own a home?", "In 2024, 65.6% of Americans own a home.", True),
        ("what percentage of americans own a home?", "In 2024, 65.6% of Americans rent, and few own a home.", False),
        ("what percent of water is used by farms?", "Farms use 70% of water.", True),
        ("what percentage of the human body is water?", "The human brain in the body is 73% water.", False),
        ("boomers, what percent of?", "Boomers own 41% of property.", False),
        ("what percent of\nproperty do boomers own?", "Boomers own 41% of property.", False),
    ],
)
def test_which_sentences_state_a_share(question, text, fits):
    assert bool(figure_quotes(question, [source(1, "A page", text)])) is fits
