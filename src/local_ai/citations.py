from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable


_INLINE_REFERENCE_PATTERN = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class CitationValidation:
    cited_ranks: tuple[int, ...]
    invalid_ranks: tuple[int, ...]
    citation_required: bool

    @property
    def citation_missing(self) -> bool:
        return self.citation_required and not self.cited_ranks

    @property
    def valid(self) -> bool:
        return not self.citation_missing and not self.invalid_ranks


def citation_ranks_get(answer: str) -> tuple[int, ...]:
    return tuple(
        int(match.group(1))
        for match in _INLINE_REFERENCE_PATTERN.finditer(answer)
    )


def citation_validation_get(
    answer: str,
    allowed_ranks: Iterable[int],
    *,
    citation_required: bool,
) -> CitationValidation:
    allowed = set(allowed_ranks)
    cited = citation_ranks_get(answer)

    invalid = tuple(
        sorted({
            rank
            for rank in cited
            if rank not in allowed
        })
    )

    return CitationValidation(
        cited_ranks=cited,
        invalid_ranks=invalid,
        citation_required=citation_required,
    )


_UNALLOWED_SPACING = re.compile(r"[ \t]+([.,;:!?)])")

# Code is never cleaned: fenced blocks, inline code, and indexing such as
# arr[1] (a reference follows a space or punctuation, not a name).
_CODE_PATTERN = re.compile(r"```.*?(?:```|$)|`[^`\n]*`", re.DOTALL)
# A run of references such as [1][4], not preceded by a name or a closing
# bracket, so arr[1][2] is indexing and is kept.
_REFERENCE_RUN_PATTERN = re.compile(r"(?<![\w\])])(?:\[\d+\])+")


def _prose_clean(text: str, allowed: set[int]) -> str:
    def keep(match: re.Match[str]) -> str:
        return "".join(
            reference.group(0)
            for reference in _INLINE_REFERENCE_PATTERN.finditer(match.group(0))
            if int(reference.group(1)) in allowed
        )

    cleaned = _REFERENCE_RUN_PATTERN.sub(keep, text)

    if cleaned == text:
        return text

    cleaned = _UNALLOWED_SPACING.sub(r"\1", cleaned)
    return "\n".join(line.rstrip() for line in cleaned.split("\n"))


def citations_clean(answer: str, allowed_ranks: Iterable[int]) -> str:
    """Remove references to evidence the answer was not given.

    Replaces a second model call that asked for a revised answer: that call
    doubled the time and sometimes leaked into the answer ("Here is your
    revised itinerary with inline references"). With no allowed ranks,
    every [n] is removed. Code is left as written.
    """
    allowed = set(allowed_ranks)
    parts: list[str] = []
    position = 0

    for match in _CODE_PATTERN.finditer(answer):
        parts.append(_prose_clean(answer[position:match.start()], allowed))
        parts.append(match.group(0))
        position = match.end()

    parts.append(_prose_clean(answer[position:], allowed))
    return "".join(parts)
