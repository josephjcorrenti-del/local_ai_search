"""The relevance rule against hand-labeled search results.

evaluation/relevance_labels.json holds saved results for the evaluation
questions, including ones the filter removed, each labeled by hand: would
its title and snippet help answer the question? A rule change must not
keep more junk or drop more good results than these floors allow.

2026-12-23: the rule before the AND change kept 80 of 82 good results and
48 of 52 junk; after it, 78 good and 31 junk. Most junk left cannot be
told apart by words: an IT company named Abacus, pages in other
languages, "Field of Mars" in Sydney, other people's breakfasts.

2026-12-23, later: ten Tavily results added for "Can you recommend a tea
that for winter?" (5 good) and "what franchise is concerned about winter
coming" (2 good). Letting a three-chunk question miss one chunk kept 2
more good and 4 more junk (Walking Dead and restaurant franchises), so
every chunk is still required.

2026-12-24: 25 results added: five from Exa for "are people converting
to windows 11" (4 good, all dropped: none says "people converting") and
20 junk Wikipedia articles (Mars, franchise). With the old rule: 83 of 93
good, 31 of 76 junk. Letting a two- or three-chunk question miss one
chunk when the title carries the rest with two or more words: 91 good,
34 junk (Windows 11 on a PS5, the German chip.de page, Walking Dead).

2026-12-25: two court cases added (junk) that the title rule kept for
"why did Jefferson davis get his land back?" ("Davis v. Jefferson Sav. &
Loan", "Jefferson v. Davis"). Requiring each chunk as a phrase in the
title drops both; it also drops "Weather tomorrow - Boston, MA" (good),
so 90 of 93 good and 34 of 78 junk.

2026-12-27: 15 good results from Exa added for "who wrote pride and
prejudice", "is coffee bad for you" and "will it rain in Boston
tomorrow?"; the rule kept 2, since pages do not repeat "wrote", "bad" or
"tomorrow". With those as asking words: 13 of the 15, and 3 more junk
(other articles on a Jane Austen site).
"""

import json
from pathlib import Path

from local_search.query_relevance import text_relevant

LABELS = Path(__file__).resolve().parents[3] / "evaluation" / "relevance_labels.json"


def _kept_counts() -> tuple[int, int, int, int]:
    labels = json.loads(LABELS.read_text(encoding="utf-8"))["labels"]
    good = [item for item in labels if item["relevant"]]
    junk = [item for item in labels if not item["relevant"]]

    def kept(item):
        return text_relevant(item["question"], item["snippet"], title=item["title"])

    return sum(map(kept, good)), len(good), sum(map(kept, junk)), len(junk)


def test_rule_keeps_good_results_and_drops_junk() -> None:
    good_kept, good_total, junk_kept, junk_total = _kept_counts()

    assert (good_total, junk_total) == (108, 78)
    assert good_kept >= 103
    assert junk_kept <= 37


def test_cat_jump_keeps_jumping_pages_and_drops_stock_photos() -> None:
    labels = json.loads(LABELS.read_text(encoding="utf-8"))["labels"]

    for item in labels:
        if item["id"] == "cat-jump-height":
            assert text_relevant(item["question"], item["snippet"], title=item["title"]) == item[
                "relevant"
            ], item["title"]
