"""Sub-question search: more searches when one search finds too few sources.

Some questions no single page answers in their own words: "what franchise
is concerned about winter coming" (pages say "winter is coming" and "Game
of Thrones"), "are people converting to windows 11" (pages say "adoption"
and "upgrading"). When the normal search comes back thin, the chat model
proposes up to three other searches (`local-ai plan`). As with spelling,
the model only proposes: the checks here decide which searches run. Each
runs through the usual evidence path (saved evidence, then a web search),
one after another, and the sources are merged with the original search's
first. Design and the planner experiment: docs/sub-question-search.md.
"""

from __future__ import annotations

import re
from typing import Any, Callable
from urllib.parse import urlsplit

from local_ai_search.adapters import local_ai
from local_ai_search.logging import log_event

MAX_SEARCHES = 3
MIN_WORDS = 2
# Ten, not eight: "percentage of Windows 10 users upgrading to Windows 11"
# has nine words and is a good search.
MAX_WORDS = 10
MAX_PER_SITE = 2

# Questions whose answer changes by the day: one more search for the same
# thing is the better retry, and splitting would mix pages from different
# days. Kept here rather than imported from local_search (its
# `query_is_freshness_critical`): the packages do not use each other.
_TIME_CRITICAL = re.compile(
    r"\b(today|tonight|tomorrow|yesterday|now|right now|currently|current|"
    r"latest|newest|recent|recently|breaking|this (week|month|year)|"
    r"price|prices|cost of|stock|stocks|exchange rate|weather|forecast|"
    r"score|scores|standings|schedule|election|news|release date|"
    r"released|outage|status of)\b"
)

# Words that say nothing about the topic. A search must share at least one
# other word with the question.
_STOP_WORDS = frozenset(
    """a an the is are was were be been do does did of in on at to for from
    by with and or not no can could may might will would should how what who
    whom which when where why there that this these those it its i me my you
    your he she they them we us our any some about into than then as if so
    up out help explain people tell know find""".split()
)

_WORD = re.compile(r"[a-z0-9][a-z0-9.'+#-]*")


def time_critical(question: str) -> bool:
    """True when the answer likely depends on today's facts."""
    return bool(_TIME_CRITICAL.search(question.lower()))


def _words(text: str) -> list[str]:
    return [word.strip(".'-") for word in _WORD.findall(text.lower())]


def _stem(word: str) -> str:
    # Five letters match "colonization" to "colony" and "presidents" to
    # "presidential", without a stemmer.
    return word[:5]


def _topic_stems(text: str) -> set[str]:
    return {
        _stem(word)
        for word in _words(text)
        if word and word not in _STOP_WORDS and len(word) > 2
    }


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def question_names(question: str) -> set[str]:
    """Names in the question that every plan must keep.

    A name is a word with a digit or an inner dot (CK3, llama.cpp, 11), a
    capitalized word after the first, or a word with an inner capital
    (iPhone). Lowercase names ("ollama") cannot be told from other words;
    one-letter words ("I") are not names.
    """
    names = set()

    for index, token in enumerate(question.split()):
        word = token.strip("?!,.;:\"()'’").removesuffix("'s").removesuffix("’s")

        if len(word) < 2:
            continue

        if (
            any(char.isdigit() for char in word)
            or "." in word
            or (index > 0 and word[0].isupper())
            or word[1:] != word[1:].lower()
        ):
            names.add(word)

    return names


def plan_check(question: str, searches: list[str]) -> tuple[list[str], list[list[str]]]:
    """Return the searches to run and the dropped ones with a reason.

    A search is kept when it has 2 to 10 words, is not the question again,
    shares a topic word with the question, and repeats no kept search. At
    most three are kept, and together they must keep every name in the
    question, or none is: a plan that loses "Putin" or "Ukraine" answers
    another question.
    """
    question_key = " ".join(_words(question))
    question_stems = _topic_stems(question)
    kept: list[str] = []
    dropped: list[list[str]] = []
    seen: set[str] = set()

    for search in searches:
        search = " ".join(search.split())
        key = " ".join(_words(search))
        count = len(search.split())

        if not MIN_WORDS <= count <= MAX_WORDS:
            dropped.append([search, f"{count} words"])
        elif key == question_key:
            dropped.append([search, "the question again"])
        elif not _topic_stems(search) & question_stems:
            dropped.append([search, "no topic word from the question"])
        elif key in seen:
            dropped.append([search, "duplicate"])
        elif len(kept) >= MAX_SEARCHES:
            dropped.append([search, "more than three"])
        else:
            seen.add(key)
            kept.append(search)

    joined = _squash(" ".join(kept))
    missing = sorted(name for name in question_names(question) if _squash(name) not in joined)

    if kept and missing:
        dropped.extend([search, f"plan misses {', '.join(missing)}"] for search in kept)
        kept = []

    return kept, dropped


def _site(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def _text_cap(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text

    cut = text[: max(limit - 3, 0)]
    space = cut.rfind(" ")

    if space > limit // 2:
        cut = cut[:space]

    return cut.rstrip() + "..."


def evidence_merge(
    parts: list[tuple[str, dict[str, Any]]],
    *,
    max_sources: int,
    max_chars: int,
) -> list[dict[str, Any]]:
    """Merge evidence from several searches into one numbered source list.

    ``parts`` pairs each search with its evidence, the original search
    first. Its sources come first; the rest are taken round-robin (each
    search's best first), skipping repeated URLs and a third page from one
    site. Snippets share ``max_chars`` (titles and URLs count too), so the
    package stays within the limit the answer prompt expects. Each source
    keeps the search that found it.
    """
    queues = [
        [dict(result, search=search) for result in evidence.get("results") or []]
        for search, evidence in parts
    ]
    chosen: list[dict[str, Any]] = []
    urls: set[str] = set()
    per_site: dict[str, int] = {}

    def take(result: dict[str, Any]) -> None:
        url = str(result.get("url") or "")
        site = _site(url)

        if url in urls or per_site.get(site, 0) >= MAX_PER_SITE or len(chosen) >= max_sources:
            return

        urls.add(url)
        per_site[site] = per_site.get(site, 0) + 1
        chosen.append(result)

    if queues:
        for result in queues[0]:
            take(result)

    rest = queues[1:]

    while len(chosen) < max_sources and any(rest):
        for queue in rest:
            if queue:
                take(queue.pop(0))

    merged: list[dict[str, Any]] = []
    remaining = max_chars

    for index, result in enumerate(chosen):
        title = str(result.get("title") or "")
        url = str(result.get("url") or "")
        # An even share of what is left, so early sources cannot starve
        # later ones.
        share = remaining // (len(chosen) - index) - len(title) - len(url)

        if share < 40:
            break

        snippet = _text_cap(str(result.get("snippet") or ""), share)
        remaining -= len(title) + len(url) + len(snippet)
        merged.append(
            {
                "rank": len(merged) + 1,
                "title": title,
                "url": url,
                "snippet": snippet,
                **({"published": result["published"]} if result.get("published") else {}),
                "search": result["search"],
            }
        )

    return merged


def _merged_status(parts: list[tuple[str, dict[str, Any]]]) -> str:
    """Stale if any search with sources was stale, else fresh if any was."""
    statuses = {
        (found.get("web_retrieval") or {}).get("status")
        for _, found in parts
        if found.get("results")
    }

    for status in ("stale", "fresh"):
        if status in statuses:
            return status

    return "cached"


EvidenceFetch = Callable[[str], dict[str, Any]]


def sub_question_evidence(
    question: str,
    evidence: dict[str, Any],
    *,
    fetch: EvidenceFetch,
    min_sources: int,
    max_sources: int,
    max_chars: int,
) -> dict[str, Any]:
    """Return ``evidence``, or merged evidence from sub-question searches.

    Splits only when ``evidence`` (from the normal search for
    ``question``) has fewer than ``min_sources`` sources and the question
    is not time-critical. ``fetch`` gets evidence for one search, from
    saved evidence or a new web search. Returns ``evidence`` unchanged
    when nothing was split or the searches found nothing new. Few sources
    are enough when one is the wiki page the question asks about.
    """
    info = evidence.get("web_retrieval") or {}
    results = evidence.get("results") or []
    asked = info.get("searched_for") or question

    # "unavailable": the web search failed, and more searches would too.
    if (
        len(results) >= min_sources
        or evidence.get("answered_by_wiki")
        or time_critical(asked)
        or info.get("status") == "unavailable"
    ):
        return evidence

    try:
        proposed = local_ai.search_plan(asked)
    except RuntimeError as exc:
        log_event(
            "sub_questions.plan",
            event_outcome="unavailable",
            details={"question": asked, "error": str(exc)},
        )
        return evidence

    kept, dropped = plan_check(asked, proposed)
    log_event(
        "sub_questions.plan",
        event_outcome="planned" if kept else "dropped",
        details={"question": asked, "proposed": proposed, "kept": kept, "dropped": dropped},
    )

    if not kept:
        return evidence

    parts: list[tuple[str, dict[str, Any]]] = [(asked, evidence)]
    sub_searches = []
    paid_searches = int(info.get("paid_searches") or 0)
    warnings = list(info.get("warnings") or [])

    for search in kept:
        found = fetch(search)
        found_info = found.get("web_retrieval") or {}
        paid_searches += int(found_info.get("paid_searches") or 0)
        warnings.extend(f"{search}: {warning}" for warning in found_info.get("warnings") or [])
        parts.append((search, found))
        sub_searches.append(
            {
                "search": search,
                "source": found_info.get("source"),
                "status": found_info.get("status"),
                "result_count": len(found.get("results") or []),
            }
        )

    merged = evidence_merge(parts, max_sources=max_sources, max_chars=max_chars)

    if len(merged) <= len(results):
        # Nothing new: keep the original evidence, but record the attempt
        # (and any credits) so the CLI and `trace` can say what was tried.
        unchanged = dict(evidence)
        unchanged["web_retrieval"] = {
            **info,
            "sub_searches": sub_searches,
            "paid_searches": paid_searches,
            "warnings": warnings,
        }
        return unchanged

    # Each part's provider may already be combined ("discovery+tavily").
    providers = sorted(
        {
            name
            for _, found in parts
            if found.get("provider") and found.get("results")
            for name in str(found["provider"]).split("+")
        }
    )
    fetched = [found.get("fetched_at") for _, found in parts if found.get("fetched_at")]

    return {
        "retrieval_version": evidence.get("retrieval_version", 1),
        "artifact_type": "web_search_results",
        "query": asked,
        "provider": "+".join(providers) or None,
        "fetched_at": max(fetched) if fetched else None,
        "results": merged,
        "web_retrieval": {
            **info,
            "status": _merged_status(parts),
            "source": "sub_questions",
            "provider": "+".join(providers) or None,
            "fetched_at": max(fetched) if fetched else None,
            "sub_searches": sub_searches,
            "paid_searches": paid_searches,
            "warnings": warnings,
        },
    }
