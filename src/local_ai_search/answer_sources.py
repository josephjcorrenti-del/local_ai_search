"""The numbered source list printed under an evidence-backed answer.

Each source the model was given is listed with its number, title, and
link, so a reader can open what an answer's [n] points to. Sources the
answer did not cite are marked: a reader can see that a claim came from
the model rather than from them. An answer that cites none of them gets
a warning line: "Tell me about the uss enterprise" cited nothing, and its
errors read as if they were backed by the list.
"""

from __future__ import annotations

import re
from typing import Any

# Kept here rather than imported from local_ai: the packages do not use
# each other.
_REFERENCE_PATTERN = re.compile(r"\[(\d+)\]")


def cited_ranks(answer: str) -> set[int]:
    """Ranks the answer cites as [n]."""
    return {int(match.group(1)) for match in _REFERENCE_PATTERN.finditer(answer)}


def sources_lines(answer: str, evidence: dict[str, Any]) -> list[str]:
    """Return the source list for an answer, or nothing without sources."""
    results = evidence.get("results") or []

    if not results:
        return []

    cited = cited_ranks(answer)
    lines = ["Sources:"]

    for result in results:
        rank = result.get("rank")
        mark = "" if rank in cited else "  (not cited)"
        lines.append(f"[{rank}] {result.get('title')}{mark}")
        lines.append(f"    {result.get('url')}")

    ranks = {result.get("rank") for result in results}

    if not cited & ranks:
        lines.append("Note: the answer cites none of these sources; check its claims.")

    return lines
