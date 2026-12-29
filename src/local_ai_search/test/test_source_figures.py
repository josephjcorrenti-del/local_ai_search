from local_ai_search.prompt_builder import build_prompt
from local_ai_search.source_figures import closest_figures, figure_lines, figure_notes


def source(rank: int, text: str) -> dict:
    return {"rank": rank, "title": "t", "url": f"https://{rank}.org/", "snippet": text}


GUIDE = source(
    1,
    "Here\u2019s a general guideline: | Temperature (\u00b0F) | Temperature (\u00b0C) | Time to Burn | "
    "| --- | --- | --- | ... | 118\u00b0F | ... | 124\u00b0F | 51\u00b0C | 3 minutes | "
    "| 130\u00b0F | 54\u00b0C | 30 seconds |",
)
SCALDS = source(
    2,
    "Pain starts at 43\u00b0C. A deep scald requires exposure of 60\u00b0C for 5 seconds or 70\u00b0C for "
    "1 second. | Water Temperature (\u00b0C) | Time | ... | 60 | 5 seconds | | 55 | 30 seconds |",
)
BURN = "will 136 degrees F burn my skin?"


def test_the_closest_below_and_above_with_units_converted() -> None:
    lines = figure_lines(BURN, [GUIDE, SCALDS])
    assert lines[0] == (
        '- [2] says: "Water Temperature: 55\u00b0C; Time: 30 seconds" (55 \u00b0C is 131 \u00b0F)'
    )
    assert "60\u00b0C for 5 seconds" in lines[1] and "140 \u00b0F" in lines[1]
    assert len(lines) == 2


def test_a_row_keeps_its_column_names() -> None:
    assert figure_lines(BURN, [GUIDE]) == [
        '- [1] says: "Temperature: 130\u00b0F; Temperature: 54\u00b0C; Time to Burn: 30 seconds"'
    ]


def test_the_same_figure_is_enough() -> None:
    assert [figure.rank for figure in closest_figures("is 140F hot?", [GUIDE, SCALDS])] == [2]


def test_weights() -> None:
    sources = [source(1, "Doses of 0.4 g are common. The limit is 1,200 mg a day. Whales weigh 100 kg.")]
    found = closest_figures("can I take 600 mg of ibuprofen?", sources)
    assert [round(figure.value, 1) for figure in found] == [0.4, 1.2]


def test_nothing_without_one_clear_figure() -> None:
    for query in ("how hot is coffee?", "is 60F or 70F better?", "what happened in 1950?"):
        assert figure_notes(query, [GUIDE, SCALDS]) == []

    assert figure_notes("is 500F hot?", [GUIDE, SCALDS]) == []


def test_the_note_is_next_to_the_question() -> None:
    evidence = {"artifact_type": "web_search_results", "results": [GUIDE, SCALDS]}
    prompt = build_prompt(BURN, evidence)
    assert "closest to the one in the question" in prompt.split("Cite the sources:")[1]
    assert "closest to the one" not in build_prompt("does hot water burn?", evidence)
