"""Completing a follow-up question from its conversation."""

from datetime import datetime, timedelta, timezone

import pytest

from local_ai import chat, followup, memory
from local_ai.runtime import model_timing

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
MARCH = "tell me about shermans march to the sea."
ANSWER = "Sherman's March to the Sea was conducted by William T. Sherman."
CONVERSATION = f"{MARCH} {ANSWER}"


@pytest.mark.parametrize(
    ("question", "rewrite", "reason"),
    [
        ("how many cities were burnt?", "how many cities were burned during Sherman's March to the Sea?", "completed"),
        ("why did he do it?", "why did Sherman conduct his March to the Sea?", "completed"),
        # Nothing added: it was complete, spelling aside.
        ("is Savanna Georgia around Iran?", "is Savannah Georgia around Iran?", "complete"),
        # A fact that the conversation does not have.
        ("how many cities were burnt?", "how many cities were burnt in Atlanta by Grant?", "new_words"),
        ("how many cities were burnt?", "how many soldiers were in Sherman's march?", "lost_words"),
        ("who led the march?", "when was Sherman's march led?", "other_question"),
        ("how many cities were burnt?", "how many cities were burnt " + "in Sherman's march " * 15, "too_long"),
    ],
)
def test_a_rewrite_is_used_only_when_it_asks_the_same(question, rewrite, reason) -> None:
    resolved, why = followup.rewrite_check(question, rewrite, CONVERSATION)

    assert why == reason
    assert resolved == (rewrite if reason == "completed" else question)


def session(monkeypatch, *messages, at=NOW):
    data = [
        {"role": role, "content": text, "timestamp_utc": at.isoformat(), **more}
        for role, text, more in messages
    ]
    monkeypatch.setattr(followup, "session_load", lambda name: {"messages": data})


def model(monkeypatch, reply):
    sent = []
    monkeypatch.setattr(followup, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(
        followup,
        "ollama_chat",
        lambda payload, **_: sent.append(payload) or {"message": {"content": reply}},
    )
    return sent


def test_the_model_sees_what_earlier_questions_meant(monkeypatch) -> None:
    session(
        monkeypatch,
        ("user", MARCH, {}),
        ("assistant", ANSWER, {}),
        ("user", "why?", {}),
        ("assistant", "To end the war.", {"details": {"understood_as": "why did Sherman march to the sea?"}}),
    )
    sent = model(monkeypatch, "did Sherman's march to the sea work?")

    assert followup.followup_resolve("did it work?", now=NOW) == "did Sherman's march to the sea work?"
    asked = sent[0]["messages"][-1]["content"]
    assert "why did Sherman march to the sea?" in asked and "To end the war." in asked


def test_no_model_call_without_a_recent_conversation(monkeypatch) -> None:
    sent = model(monkeypatch, "x")
    session(monkeypatch)
    assert followup.followup_resolve("why?", now=NOW) == "why?"

    session(monkeypatch, ("user", MARCH, {}), ("assistant", ANSWER, {}), at=NOW - timedelta(hours=3))
    assert followup.followup_resolve("why?", now=NOW) == "why?"
    assert sent == []


def test_a_follow_up_shows_short_recent_turns_and_saves_the_users_words(monkeypatch) -> None:
    for number in range(4):
        memory.session_append("user", f"question {number}", "s")
        memory.session_append("assistant", "long " * 500, "s")

    sent = []
    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(
        chat, "ollama_chat",
        lambda payload, **_: sent.append(payload) or {"message": {"content": "It did."}},
    )
    chat.chat_answer_get(
        "did the march work?", "s", history="followup", saved_prompt="did it work?",
        orchestrator_context="sources",
    )

    shown = sent[0]["messages"]
    assert [item["role"] for item in shown] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert max(len(item["content"]) for item in shown) <= chat.SOURCED_TURN_CHARS + 4
    assert shown[-1]["content"] == "did the march work?"
    assert memory.session_load("s")["messages"][-2]["content"] == "did it work?"


def test_model_timing_uses_ollamas_counts() -> None:
    result = {"load_duration": 2_471_271_345, "prompt_eval_duration": 440_226_579,
              "prompt_eval_count": 31, "eval_duration": 161_921_381, "eval_count": 5}

    assert model_timing(result, task="answer", seeded=False) == {
        "task": "answer", "seeded": False, "load_ms": 2471, "read_ms": 440,
        "read_tokens": 31, "write_ms": 162, "write_tokens": 5,
    }
    assert model_timing({}, task="other", seeded=True)["write_ms"] == 0


def test_code_and_headings_are_left_out_of_the_last_answer() -> None:
    answer = "Here are Python and Java.\n### Python:\n```python\nprint(1)\n```\n```java\nclass A"

    assert followup._answer_start(answer) == "Here are Python and Java."


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("how might that look in a 3d world?", "how might that look in a 3d world? (about: 4th dimension)"),
        ("is it safe to eat raw eggs?", None),
        ("why did they build the pyramids?", None),
        ("was this year warmer?", None),
        ("tell me about their properties.", "tell me about their properties. (about: 4th dimension)"),
        ("how do lions raise their cubs?", None),
        ("any with a time axis?", "any with a time axis? (about: 4th dimension)"),
        ("what about the fifth?", "what about the fifth? (about: 4th dimension)"),
        ("any good pie recipes?", None),
        ("some people say cats are liquid, why?", None),
        ("which jaws had the 3d glasses?", None),
    ],
)
def test_a_word_that_points_back_gets_its_subject(monkeypatch, question, expected) -> None:
    session(monkeypatch, ("user", "what is the 4th dimension?", {}), ("assistant", "Often time.", {}))
    model(monkeypatch, question)

    assert followup.followup_resolve(question, now=NOW) == (expected or question)


def test_the_added_topic_leaves_out_years_and_popular() -> None:
    assert (
        followup.subject_added("any with a baritone sax?", "anything after 2000 in popular ska bands?")
        == "any with a baritone sax? (about: ska bands)"
    )


@pytest.mark.parametrize(
    ("question", "earlier", "completed"),
    [
        ("can i see some pictures of it?", "how do i use an abacus?", "pictures of abacus"),
        ("pictures please", "who is pepe the frog", "pictures of pepe the frog"),
        ("more photos", "pictures of pepe the frog", "pictures of pepe the frog"),
        ("pics?", "any with a sax? (about: ska bands)", "pictures of ska bands"),
        ("pictures of cats", "how do i use an abacus?", None),
        ("which picture won?", "who won the 2020 oscars?", None),
    ],
)
def test_pictures_of_it_are_of_the_last_topic(question, earlier, completed) -> None:
    assert followup.pictures_completed(question, earlier) == completed


def test_pictures_please_after_a_picture_is_about_that_picture() -> None:
    memory.session_append("user", "why do cats meow", "s")
    memory.session_append("assistant", "They want food [1].", "s")
    memory.session_answer_update(
        "s", written="They want food [1].", answer="They want food [1].",
        details={"sources": [], "pictures": [{"title": "Meow"}]},
    )
    assert followup.followup_resolve("pictures please", "s") == "pictures of Meow"


def test_the_names_may_replace_the_noun_of_either_phone() -> None:
    known = "Upgrades for a Pixel 8? Consider the Pixel 10 or the Nokia Lumia 1020."
    question = "are there known issue with either phone?"
    rewrite = "are there known issues with either the Pixel 10 or the Nokia Lumia 1020?"
    assert followup.rewrite_check(question, rewrite, known) == (rewrite, "completed")
    # Only that noun: "issue" is what was asked.
    lost = "are there either the Pixel 10 or the Nokia Lumia 1020?"
    assert followup.rewrite_check(question, lost, known)[1] == "lost_words"


def test_a_topic_is_passed_on_without_the_words_of_the_question_before() -> None:
    earlier = "mine has 2 and 5 on a row. is that base ? (about: abacus)"
    assert followup.subject_added("is that base 16?", earlier) == "is that base 16? (about: abacus)"


COOKIES = "Mix the dough. Chilling the dough for 2 hours helps. Drop balls onto a baking sheet and bake."


@pytest.mark.parametrize(
    ("question", "belongs"),
    [
        ("do i chill the dough before or after put in on the baking sheet?", True),
        # Names its subject, or something the answer did not.
        ("do i chill the chocolate dough on the baking sheet?", False),
        ("how far is the moon?", False),
        ("who baked the longest bread on a sheet?", False),
        ("can dough go on a baking sheet if chilled?", False),
    ],
)
def test_a_question_about_the_last_answer_gets_its_subject(question, belongs):
    added = followup.subject_added(question, "how do i make chocolate chip cookies?", COOKIES)
    assert added == (f"{question} (about: chocolate chip cookies)" if belongs else question)


@pytest.mark.parametrize(
    ("question", "answer", "name"),
    [
        (
            "any vp and president twice?",
            "Based on the information from [1][5], Richard Nixon was elected Vice President in both 1952 and 1956.",
            "Richard Nixon",
        ),
        ("who wrote Middlemarch?", "The novel **Middlemarch** was written by George Eliot [1].", "George Eliot"),
        ("who is president?", "The president of the United States is Donald J. Trump [1].", "Donald J. Trump"),
        ("who wrote Moby Dick?", "Herman Melville wrote Moby-Dick. [1]", "Herman Melville"),
        ("who was the first president?", "President George Washington (1732) was the first.", "George Washington"),
        # It has its subject already, or asks for no name.
        ("who was kit Carson?", "Kit Carson was an officer of the army led by John Fremont.", None),
        ("tell me about the abacus", "It was described by Robert Recorde.", None),
        # Not said to be the answer, a body, the question's own name, a list.
        ("who won World war 2?", "The Allied Powers, consisting of many countries, won it.", None),
        ("who started it?", "The United States was attacked first.", None),
        ("which Kit Carson books are good?", "Kit Carson is in many.", None),
        ("who are the most famous horses?", "The most famous are:\n\n1. Man O War is one\n2. Sea Biscuit", None),
    ],
)
def test_the_name_an_answer_gives(question, answer, name) -> None:
    assert followup.name_answered(question, answer) == name


def test_a_picture_is_of_the_person_just_named() -> None:
    memory.session_append("user", "any vp and president twice?", "s")
    memory.session_append("assistant", "Richard Nixon was elected twice as both [1].", "s")
    assert followup.followup_resolve("can i get a picture?", "s") == "pictures of Richard Nixon"


@pytest.mark.parametrize(
    ("earlier", "question", "completed"),
    [
        (
            "What are some good browsers for privacy?",
            "how about chrome?",
            "how about chrome? (about: good browsers privacy)",
        ),
        # The next one after that.
        (
            "how about chrome? (about: good browsers privacy)",
            "and what about safari?",
            "and what about safari? (about: good browsers privacy)",
        ),
        ("what is the TCP protocol?", "how about UDP?", "how about UDP? (about: TCP protocol)"),
    ],
)
def test_another_one_after_good_ones_is_asked_as_a_good_one(earlier, question, completed):
    assert followup.subject_added(question, earlier) == completed
