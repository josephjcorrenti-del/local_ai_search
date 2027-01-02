import json

import pytest

from local_ai import yes_no

SENTENCES = [("Linux Mint", "Linux Mint is based on Ubuntu."), ("Mint", "It can run programs designed for Microsoft.")]


@pytest.fixture
def asked(monkeypatch):
    """Replies in turn; the prompts are kept."""
    prompts, replies = [], []

    def chat(payload, *, task):
        prompts.append(payload["messages"][0]["content"])
        return {"message": {"content": replies.pop(0)}}

    monkeypatch.setattr(yes_no, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(yes_no, "ollama_chat", chat)
    return prompts, replies


def test_decided_when_the_sentence_alone_says_the_same(asked):
    prompts, replies = asked
    replies += [json.dumps({"sentence": 1, "answer": "yes"}), json.dumps({"answer": "yes"})]
    assert yes_no.yes_no_decide("is mint based on ubuntu?", SENTENCES) == {"answer": "yes", "sentence": 0}
    assert "programs designed" in prompts[0] and "programs designed" not in prompts[1]


@pytest.mark.parametrize(
    "said",
    [
        [{"sentence": 2, "answer": "no"}, {"answer": "not said"}],
        [{"sentence": 2, "answer": "no"}, {"answer": "yes"}],
        [{"sentence": 1, "answer": "not said"}],
        [{"sentence": 0, "answer": "no"}],
        [{"sentence": 3, "answer": "no"}],
        [{}],
        ["cut off"],
    ],
)
def test_no_decision(asked, said):
    _, replies = asked
    replies += [item if isinstance(item, str) else json.dumps(item) for item in said]
    assert yes_no.yes_no_decide("is mint made by microsoft?", SENTENCES) is None
    assert not replies


def test_nothing_to_decide_from(asked):
    assert yes_no.yes_no_decide("is it?", []) is None
