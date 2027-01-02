import pytest

from local_ai_search import yes_no_answer as module
from local_ai_search.yes_no_answer import asks_yes_no, closest_sentences, yes_no_answer


def source(rank, title, text):
    return {"rank": rank, "title": title, "url": f"https://s{rank}.test/", "snippet": text}


RESULTS = [
    source(1, "Vice presidents", "| Name | Year |\n|---|---|\n| John Adams | 1797 |\n\nWho became president?"),
    source(2, "US history", "The sky was blue. Fifteen vice presidents have gone on to become president."),
]
ASKED = "did any vice president become president?"


@pytest.mark.parametrize(
    "question",
    [
        ASKED,
        "Was there a president that was elected twice?",
        "did germany win World War I?",
        "is sqlite free to use?",
        "and did spain win the world cup?",
    ],
)
def test_asked(question):
    assert asks_yes_no(question, RESULTS)


@pytest.mark.parametrize(
    "question",
    [
        "who was president?",
        "is coffee bad for you?",
        "is it safe to hold a cup at 136 F?",
        "are people converting to windows 11",
        "are tabs or spaces better for indenting code?",
        "can you tell me about benjamin franklin?",
        "do i chill the dough before baking?",
        "did nixon resign and why?",
        "is pecan the best pie?",
        "will it rain tomorrow?",
    ],
)
def test_not_asked(question):
    assert not asks_yes_no(question, RESULTS)


def test_the_closest_sentence_comes_first_without_tables_and_questions():
    sentences = closest_sentences(ASKED, RESULTS)
    assert sentences[0] == (2, "US history", "Fifteen vice presidents have gone on to become president.")
    assert not any("|" in text or text.endswith("?") for _, _, text in sentences)


def test_yes_and_what_shows_it(monkeypatch):
    monkeypatch.setattr(module.local_ai, "yes_no_decide", lambda question, sentences, model: ("yes", 0))
    assert yes_no_answer(ASKED, RESULTS) == (
        '**Yes.** According to [2]: "Fifteen vice presidents have gone on to become president."'
    )


def test_undecided_or_nothing_close(monkeypatch):
    monkeypatch.setattr(module.local_ai, "yes_no_decide", lambda *_: None)
    assert yes_no_answer(ASKED, RESULTS) is None

    def broken(*_):
        raise RuntimeError("no model")

    monkeypatch.setattr(module.local_ai, "yes_no_decide", broken)
    assert yes_no_answer(ASKED, RESULTS) is None
    monkeypatch.setattr(module.local_ai, "yes_no_decide", lambda *_: pytest.fail("nothing to ask"))
    assert yes_no_answer(ASKED, [source(1, "Cats", "Cats sleep a lot.")]) is None


def test_it_is_the_answer_and_the_chat_model_is_not_asked(monkeypatch):
    from local_ai_search import prompt_builder

    saved = []
    monkeypatch.setattr(module.local_ai, "yes_no_decide", lambda *_: ("yes", 0))
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda *_, **__: pytest.fail("not needed"))
    monkeypatch.setattr(prompt_builder, "fixed_answer_record", lambda *args, **_: saved.append(args[2]))
    answer = prompt_builder.run_query(ASKED, {"results": RESULTS}, "s", history="exclude")
    assert answer.startswith("**Yes.** According to [2]") and saved == [answer]


def test_a_sentence_without_what_was_asked_shows_nothing():
    results = [source(1, "Roger Bannister", "Roger Bannister thought otherwise. He was a British runner.")]
    assert closest_sentences("was roger bannister british?", results) == [
        (1, "Roger Bannister", "He was a British runner.")
    ]


def test_a_scoreboard_is_no_sentence():
    results = [source(1, "1998 World Cup", "France Final \u2022 Match 64 12 Jul 1998 Brazil 0 - 3 France win")]
    assert closest_sentences("did brazil win the 1998 world cup?", results) == []
