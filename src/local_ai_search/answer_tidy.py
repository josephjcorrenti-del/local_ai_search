"""Corrections to an answer that code can make safely.

Prompt rules did not stop these in the 3B chat model's answers (2026-12-28):

* "SkyUI" twice in one list: the repeat goes, its source numbers are kept
* "the consensus among these sources is that pecan pie ...", on a question
  of opinion whose only ranking put sweet potato first: the sentence goes
* a list's first choice left out: the list's first names are added
"""

from __future__ import annotations

import re
from typing import Any

from local_ai_search.source_conflicts import is_opinion, list_lines, opinion_said

_BULLET = re.compile(r"^(\s*)[-*\u2022]\s+(.*\S)\s*$")
_CITATION = re.compile(r"\[\d+\]")
# "... Patch" and "... Patch (USSEP)" are the same mod.
_ACRONYM = re.compile(r"\([A-Z0-9]{2,}\)")
_CONSENSUS = re.compile(
    r"\bconsensus\b|\b(seems?|appears?) to be (the )?(most )?favou?r(ed|ite)\b|\boverall (favou?rite|winner)\b",
    re.IGNORECASE,
)
_NO_CONSENSUS = re.compile(
    r"\b(no|not|without|lack\w*|never|any|nor|neither)\b|n't\b", re.IGNORECASE
)
# Not after an initial or a list number: "James K. Polk", "1. Pecan".
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\b\d\.)(?<!\b\d\d\.)\s+")


def _item_key(text: str) -> str:
    return " ".join(re.findall(r"\w+", _ACRONYM.sub("", _CITATION.sub("", text)).lower()))


def repeated_items_merged(answer: str) -> str:
    """The answer without bullets that repeat an earlier one of the same list.

    Only bullets that are equal apart from their source numbers. An item
    with lines indented under it is kept, and so is everything in code.
    """
    lines = answer.split("\n")
    kept: list[str] = []
    seen: dict[tuple[int, str], int] = {}
    code = False

    for index, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            code = not code

        match = None if code else _BULLET.match(line)

        if match is None:
            # Text between bullets starts another list.
            if line.strip():
                seen = {}

            kept.append(line)
            continue

        indent = len(match.group(1))
        key = (indent, _item_key(match.group(2)))
        following = next((item for item in lines[index + 1:] if item.strip()), "")
        has_children = len(following) - len(following.lstrip()) > indent

        # Items under another parent may repeat ("Pros", "Cons").
        seen = {item: at for item, at in seen.items() if item[0] <= indent}

        if key[1] and key in seen and not has_children:
            at = seen[key]
            new = [
                number for number in dict.fromkeys(_CITATION.findall(line)) if number not in kept[at]
            ]
            kept[at] = kept[at].rstrip() + (" " if new else "") + "".join(new)
            continue

        if not has_children:
            seen[key] = len(kept)

        kept.append(line)

    return "\n".join(kept)


def claims_consensus(sentence: str) -> bool:
    return bool(_CONSENSUS.search(sentence)) and not _NO_CONSENSUS.search(sentence)


def consensus_removed(answer: str) -> str:
    """The answer without sentences that claim a consensus or a winner."""
    if not _CONSENSUS.search(answer):
        return answer

    lines = []

    for line in answer.split("\n"):
        sentences = _SENTENCE_END.split(line)
        left = [sentence for sentence in sentences if not claims_consensus(sentence)]

        if len(left) == len(sentences):
            lines.append(line)
        elif left:
            lines.append(" ".join(left))

    return "\n".join(lines).strip()


def _missing_lists(answer: str, results: list[dict[str, Any]]) -> list[str]:
    """The lines of lists whose first choice the answer does not name."""
    said = " ".join(re.findall(r"\w+", answer.lower()))
    return [
        line
        for line in list_lines(results)
        if " ".join(re.findall(r"\w+", re.split(r"lists: \d+\. |; ", line)[1].lower())) not in said
    ]


def answer_tidy(query: str, results: list[dict[str, Any]], answer: str) -> str:
    """The answer with the corrections that apply to a web question."""
    tidy = repeated_items_merged(answer)

    if is_opinion(query, results):
        # Only that sentence: better a claim too many than no answer.
        tidy = consensus_removed(tidy) or tidy
        missing = _missing_lists(tidy, results)

        if missing and tidy.strip():
            tidy = "\n".join([tidy.rstrip(), "", "Also in the sources:", "", *missing])

    return opinion_said(query, results, tidy)
