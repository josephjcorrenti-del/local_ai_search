"""Pictures beside an answer, and replies to a request for some."""

import pytest

from local_ai import memory
from local_ai_search import pictures, prompt_builder


def picture(title):
    return {"title": title, "file": title, "image": "https://thumb.wikimedia.org/a.jpg", "page": f"https://commons.wikimedia.org/wiki/File:{title}.jpg"}


def evidence(*urls):
    return {
        "artifact_type": "web_search_results",
        "web_retrieval": {"status": "fresh", "warnings": []},
        "results": [
            {"rank": rank, "title": f"Page {rank}", "url": url, "snippet": "An abacus counts."}
            for rank, url in enumerate(urls, 1)
        ],
    }


@pytest.mark.parametrize(
    ("query", "subject"),
    [
        ("pictures please for Pepe the Frog", "Pepe the Frog"),
        ("can you show me some pictures of the abacus?", "abacus"),
        ("photos of cats please", "cats"),
        ("any pictures? (about: ska bands)", "ska bands"),
        ("pictures please", None),
        ("what pictures did Picasso paint?", None),
        ("how do I take pictures of the moon?", None),
        ("how do I resize an image?", None),
        ("who won best picture in 2020?", None),
        ("image of", None),
    ],
)
def test_a_request_for_pictures_is_told_from_a_question(query, subject) -> None:
    assert pictures.picture_subject(query) == subject


def test_only_cited_articles_about_the_subject_give_a_picture(monkeypatch) -> None:
    monkeypatch.setattr(
        pictures.local_search, "pictures", lambda titles, subject=None: [picture(title) for title in titles]
    )
    wiki = "https://en.wikipedia.org/wiki/"
    found = evidence(
        wiki + "Abacus", wiki + "Decimal", wiki + "Matt_Furie", wiki + "Suanpan", "https://abacus.test/", wiki + "List_of_abacuses"
    )

    def chosen(answer):
        return [item["title"] for item in pictures.PictureLookup(found).chosen("how do i use an abacus?", answer)]

    assert chosen("It is decimal [1][2], drawn by Matt Furie [3]. [5][6]") == ["Abacus", "Matt Furie"]
    assert chosen("Beads [5].") == []


def run(monkeypatch, query, found, written="unused", pictures_on=True):
    def chat(query, *, session_name=None, **kwargs):
        memory.session_append("user", query, session_name)
        memory.session_append("assistant", written, session_name)
        return written

    monkeypatch.setattr(prompt_builder.local_ai, "chat", chat)
    return prompt_builder.run_query(query, found, session_name="s", pictures=pictures_on)


def test_an_answers_pictures_are_shown_and_saved(monkeypatch) -> None:
    monkeypatch.setattr(pictures.local_search, "pictures", lambda titles, subject=None: [picture("Abacus")])
    found = evidence("https://en.wikipedia.org/wiki/Abacus")
    answer = run(monkeypatch, "what is an abacus?", found, "It counts [1]. ![x](https://made.up/x.jpg)")

    assert "made.up" not in answer
    assert found["pictures"] == [picture("Abacus")]
    assert memory.session_page_get("s")["messages"][1]["details"]["pictures"] == found["pictures"]

    plain = evidence("https://en.wikipedia.org/wiki/Abacus")
    run(monkeypatch, "what is an abacus?", plain, "It counts [1].", pictures_on=False)
    assert "pictures" not in plain


def test_pictures_please_is_answered_without_the_model(monkeypatch) -> None:
    def no_model(*args, **kwargs):
        raise AssertionError("the model makes picture addresses up")

    found = evidence("https://gallery.test/")
    monkeypatch.setattr(pictures.local_search, "pictures", lambda titles, subject=None: [picture("Cat")] * 2)
    monkeypatch.setattr(prompt_builder.local_ai, "chat", no_model)
    ready = pictures.pictures_evidence("pictures of cats")
    answer = prompt_builder.run_query("pictures of cats", ready, session_name="s", pictures=True)
    assert answer == "Here are 2 pictures of Cat from Wikipedia."
    assert len(ready["pictures"]) == 2
    assert pictures.pictures_evidence("why do cats meow?") is None

    monkeypatch.setattr(pictures.local_search, "pictures", lambda titles, subject=None: [])
    answer = prompt_builder.run_query("pictures of Pepe the Frog", found, session_name="s", pictures=True)
    assert answer.startswith("I found no freely licensed pictures of Pepe the Frog")
    assert answer.endswith("- Page 1 [1]")


def test_code_keeps_its_picture_links() -> None:
    assert pictures.model_pictures_removed("a ![b](c) `![d](e)`") == "a  `![d](e)`"


def test_the_found_article_is_used_when_the_subject_is_no_title(monkeypatch) -> None:
    def lookup(titles, subject=None):
        return [] if subject else [picture(title) for title in titles]

    monkeypatch.setattr(pictures.local_search, "pictures", lookup)
    found = evidence("https://en.wikipedia.org/wiki/Meow", "https://en.wikipedia.org/wiki/Dog")
    assert pictures.pictures_answer("cats meow", found) == (
        "Here is a picture of Meow from Wikipedia.", [picture("Meow")]
    )
