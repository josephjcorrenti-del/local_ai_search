import json

import pytest

from local_ai import chat


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (json.dumps({"words": ["franchise"]}), ["franchise"]),
        # Wrong length, wrong shape, or not JSON: the words stay as written.
        (json.dumps({"words": ["franchise", "extra"]}), ["frantise"]),
        (json.dumps({"words": [3]}), ["frantise"]),
        ("not json", ["frantise"]),
    ],
)
def test_spelling_choose_trusts_only_one_string_per_word(monkeypatch, content, expected):
    sent = []
    monkeypatch.setattr(chat, "ollama_ensure_running", lambda: None)
    monkeypatch.setattr(
        chat, "ollama_chat", lambda payload: sent.append(payload) or {"message": {"content": content}}
    )

    words = [("frantise", ["franchise", "frantic"])]
    assert chat.spelling_choose("what frantise is concerned about winter coming", words) == expected
    assert sent[0]["options"] == {"temperature": 0}
    assert "frantise (suggestions: franchise, frantic)" in sent[0]["messages"][-1]["content"]


def test_spelling_choose_without_words_asks_nothing(monkeypatch):
    monkeypatch.setattr(chat, "ollama_chat", lambda payload: pytest.fail("asked the model"))
    assert chat.spelling_choose("what is sqlite", []) == []
