import pytest

from local_ai_search.verdict import verdict_first, verdict_quote


def source(rank, title, text):
    return {"rank": rank, "title": title, "url": f"https://s{rank}.test/", "snippet": text}


LEAST = "Safari is the most private of them, and Chrome the least."
RESULTS = [
    source(1, "Chrome review", "Chrome asks at least once. Most people use Chrome on a phone."),
    source(2, "Private browsers ranked", LEAST),
    source(4, "Privacy browsers", "LibreWolf is my top pick for ditching Firefox\u2019s data collection."),
]


def asked(item):
    return f"how about {item}? (about: good browsers privacy)"


def test_the_judging_sentence_comes_first():
    assert verdict_first(asked("chrome"), RESULTS, "Chrome has settings [1].") == (
        f'According to [2]: "{LEAST}"\n\nChrome has settings [1].'
    )
    assert verdict_first(asked("chrome"), RESULTS, f"{LEAST} [2]") == f"{LEAST} [2]"


@pytest.mark.parametrize(
    ("item", "text"),
    [
        ("firefox", "LibreWolf is my top pick for ditching Firefox\u2019s data collection."),
        ("chrome", "Unlike Chrome, Brave is the best of the private browsers."),
        ("chrome", "Brave is a better browser than Chrome for most."),
        ("chrome", "Chrome is the most popular browser in the world."),
        ("chrome", "Is Chrome the best browser for privacy?"),
    ],
)
def test_said_of_another_or_no_judgement(item, text):
    assert verdict_quote(asked(item), [source(1, "Browsers", text)]) is None


def test_only_for_another_one_of_what_is_good():
    for question in ("how about chrome? (about: browsers privacy)", "how about chrome?", "is chrome good?"):
        assert verdict_first(question, RESULTS, "An answer.") == "An answer."
