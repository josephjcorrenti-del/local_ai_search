"""The Phase 2.3.2 evaluation set must stay well-formed."""

from __future__ import annotations

import json
from pathlib import Path

QUESTIONS_PATH = Path(__file__).resolve().parents[3] / "evaluation" / "questions.json"

REQUIRED_FIELDS = {
    "id": str,
    "question": str,
    "categories": list,
    "freshness_critical": bool,
    "needs_web": bool,
    "must_contain": list,
    "must_not_contain": list,
    "good_sources": list,
    "bad_sources": list,
    "confirmed": bool,
}

KNOWN_CATEGORIES = {
    "stable",
    "freshness",
    "short",
    "long",
    "comparison",
    "no_good_answer",
    "false_premise",
    "no_web_needed",
    "source_quality",
    "regression",
}


def questions_load() -> list[dict]:
    return json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))["questions"]


def test_evaluation_questions_have_required_fields() -> None:
    for question in questions_load():
        for field, field_type in REQUIRED_FIELDS.items():
            assert isinstance(question.get(field), field_type), (
                f"{question.get('id')}: {field} must be {field_type.__name__}"
            )

        assert question["question"].strip()
        assert question["must_contain"], f"{question['id']}: must_contain is empty"
        assert set(question["categories"]) <= KNOWN_CATEGORIES, question["id"]


def test_evaluation_question_ids_are_unique() -> None:
    ids = [question["id"] for question in questions_load()]

    assert len(ids) == len(set(ids))


def test_evaluation_set_covers_required_categories() -> None:
    categories = {
        category
        for question in questions_load()
        for category in question["categories"]
    }

    assert {
        "stable",
        "freshness",
        "short",
        "long",
        "comparison",
        "no_good_answer",
        "regression",
    } <= categories
