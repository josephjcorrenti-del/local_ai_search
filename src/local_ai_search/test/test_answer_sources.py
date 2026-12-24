from local_ai_search.answer_sources import cited_ranks, sources_lines

EVIDENCE = {
    "results": [
        {"rank": 1, "title": "How high can a cat jump?", "url": "https://www.quora.com/How-high-can-a-cat-jump"},
        {"rank": 2, "title": "How High Can Cats Jump?", "url": "https://fluffytamer.com/how-high-can-cats-jump"},
    ]
}


def test_sources_list_links_and_marks_uncited_sources() -> None:
    lines = sources_lines("Cats jump five to six times their height [1].", EVIDENCE)

    assert lines == [
        "Sources:",
        "[1] How high can a cat jump?",
        "    https://www.quora.com/How-high-can-a-cat-jump",
        "[2] How High Can Cats Jump?  (not cited)",
        "    https://fluffytamer.com/how-high-can-cats-jump",
    ]


def test_uncited_answer_gets_a_warning() -> None:
    # [7] is not one of the sources, so it does not count as citing them.
    lines = sources_lines("The USS Enterprise fought in the Civil War [7].", EVIDENCE)

    assert lines[-1] == "Note: the answer cites none of these sources; check its claims."
    assert "[1] How high can a cat jump?  (not cited)" in lines


def test_no_sources_means_no_list() -> None:
    assert sources_lines("Canberra.", {"results": []}) == []
    assert cited_ranks("a [1][3] b [10]") == {1, 3, 10}
