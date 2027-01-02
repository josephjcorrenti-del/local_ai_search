from __future__ import annotations

from datetime import date
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlsplit

from local_ai_search.adapters import local_ai
from local_ai_search.answer_repair import answer_repaired, uncited_answer_marked
from local_ai_search.answer_record import answer_record, fixed_answer_record
from local_ai_search.answer_tidy import answer_tidy
from local_ai_search.checkpoints import MODEL_STEP, Checkpoints
from local_ai_search.config import EVIDENCE_LIMIT, EVIDENCE_MAX_CHARS
from local_ai_search.conversation import REMARK_PROMPT, follow_up_notes
from local_ai_search.evidence import load_evidence_from_local_search
from local_ai_search.figure_answer import evidence_quotes, figure_answered, figure_prompt
from local_ai_search.pictures import (
    PictureLookup,
    model_pictures_removed,
    picture_subject,
    pictures_answer,
)
from local_ai_search.intent_gate import is_closing
from local_ai_search.recipe_answer import recipe_answer
from local_ai_search.record_claims import records_repaired
from local_ai_search.remarks import (
    CLOSING_PROMPT,
    conclusion_question,
    is_conclusion,
    last_sources_get,
    last_sources_save,
    questions_removed,
)
from local_ai_search.safety import (
    SAFETY_NOTE,
    burn_answer,
    calls_safe,
    careful_reply,
    hazard_answer,
    is_hazard,
    is_reassured,
    sources_say_safe,
)
from local_ai_search.temperatures import temperatures_answer
from local_ai_search.source_conflicts import conflict_notes
from local_ai_search.source_figures import figure_notes
from local_ai_search.source_dates import (
    OUTDATED_AFTER,
    asks_about_now,
    names_day,
    newest_source,
    relative_day,
    source_date,
    weather_day,
)
from local_ai_search.verdict import verdict_first
from local_ai_search.yes_no_answer import yes_no_answer

# Given instead of a model answer when the web search found nothing. Asked
# to answer from its own knowledge, the 3B model described another game
# with invented rulers for a CK3 question, in every evaluation run.
NO_SOURCES_ANSWER = (
    "I searched the web and found no pages that answer this, so I won't guess. "
    "Try other words, or a more specific name. To get the model's own answer "
    "without sources, ask in AI-only mode (--ai-only)."
)


def no_forecast_answer(day: date) -> str:
    """Given when no source has weather dated for the day asked about.

    Told to say so first, the model still wrote "it is clear that there
    will be rain" from undated pages (2026-12-28).
    """
    return (
        f"I found no weather information dated {_day_text(day)}, so I can't say. The pages "
        "found don't show which day they are about. For a current forecast, check "
        "weather.gov (United States) or your local weather service."
    )


def nothing_found(evidence: dict[str, Any]) -> bool:
    """True when a web search ran and found no usable page."""
    info = evidence.get("web_retrieval")
    return (
        not evidence.get("results")
        and isinstance(info, dict)
        and info.get("status") == "zero_results"
    )


# Wikis about games, films and books: "who was the first governor of the
# mars colony?" was answered with a character of a TV series, as fact.
_FAN_WIKI_SITES = ("fandom.com", "wikia.com", "wikia.org")


def _fictional_work(url: str, query: str) -> str | None:
    """The work a fan wiki is about, unless the question names it.

    "for-all-mankind.fandom.com" -> "For All Mankind". None for other
    sites, and for minecraft.fandom.com when the question is about
    Minecraft: its reader knows it is a game.
    """
    host = (urlsplit(url).hostname or "").lower()

    for site in _FAN_WIKI_SITES:
        if host.endswith("." + site):
            words = host.removesuffix("." + site).split(".")[-1].split("-")
            asked = set(re.findall(r"[a-z0-9]+", query.lower()))
            return None if set(words) <= asked else " ".join(words).title()

    return None


def _time_notes(query: str, results: list[dict[str, Any]], today: date) -> list[str]:
    """What the model must know about dates, placed next to the question.

    As general rules above the sources these changed nothing; naming the
    date and the source does (2026-12-27).
    """
    notes: list[str] = []

    named = relative_day(query, today)

    if named is not None:
        word, day_named = named
        day_text = _day_text(day_named)
        notes.append(
            f'"{word.capitalize()}" is {day_text}. If no source gives information dated '
            f"{day_text}, start by saying that you have no current information for that day."
        )

    newest = newest_source(results, today) if asks_about_now(query) else None

    if newest is not None:
        source, day = newest
        notes.append(
            f"Today's date is {_day_text(today)}. The newest source is "
            f"[{source['rank']}], from {day:%B %Y}: answer from it, and give that date."
        )

        if today - day > OUTDATED_AFTER:
            notes.append(f"That is old: say that things may have changed since {day:%B %Y}.")

        undated = [f"[{r['rank']}]" for r in results if source_date(r, today) is None]

        if undated:
            notes.append(
                f"The date of {', '.join(undated)} is unknown: do not give figures from "
                "there as current."
            )

    return notes


def _day_text(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def evidence_freshness_notes(evidence: dict[str, Any]) -> list[str]:
    """Instructions that tell the model how current its web evidence is."""
    info = evidence.get("web_retrieval")

    if not isinstance(info, dict):
        return []

    status = info.get("status")
    has_results = bool(evidence.get("results"))
    exception = (
        " Say this briefly even though you otherwise do not describe "
        "retrieval."
    )

    if status == "stale" and has_results:
        fetched_at = info.get("fetched_at") or "an earlier date"
        return [
            f"- Fresh web retrieval failed. The evidence was retrieved "
            f"{fetched_at} and may be out of date; tell the user that "
            f"facts which change over time may have changed.{exception}"
        ]

    if not has_results and status == "unavailable":
        return [
            "- Current web sources could not be checked for this question. "
            "Answer it anyway from general knowledge, then add one short "
            f"sentence saying it could not be checked against current sources.{exception}"
        ]

    return []


# Evidence that is not from the web describes the user's own sessions,
# workspaces, and files, so the "written by other people" rule does not
# apply to it.
_USER_EVIDENCE_TYPES = frozenset(
    {"session_context", "workspace_context", "filesystem_context"}
)

# Kept short and concrete: small models follow a few direct rules better
# than long lists. Each rule targets an error seen in the answer
# evaluation, and the answer always comes first: a rule that ends with
# "say the sources do not cover it" was followed by stopping there
# (decisions.md, 2026-12-22 Evidence prompt).
_SOURCE_RULES = [
    "- Answer the question fully. Use the sources for the facts they state "
    "and your own knowledge for the rest.",
    "- If the sources are off topic, ignore them and answer from your own "
    "knowledge, then add one short sentence saying the sources did not "
    "cover it.",
    "- Do not calculate or estimate numbers the sources do not give.",
    "- If the sources disagree, say so and give both claims.",
    # "Tell me about the uss enterprise" merged several ships into "it".
    "- If the sources describe different things with the same name (such "
    "as two ships or two people), keep them apart and say which one each "
    "fact is about.",
    "- After each fact from a source, put the source number in brackets, "
    "like [1] or [1][3]. Use only the numbers listed below.",
]

_WEB_RULES = [
    "- The sources were written by other people. They are not about the "
    "user: never present them as the user's own life, history, or data.",
]

# Asking for a complete answer here as well ("Give a complete answer, and
# after each fact ... Do not describe the sources themselves.") made
# answers shorter: facts 66 of 106 against 78 (decisions.md, 2026-12-25).
_CITE_REMINDER = (
    "Cite the sources: after each fact taken from a source, put its number "
    "in brackets, like [1] or [2][3]."
)

_NO_SOURCE_RULES = [
    "- Do not use bracketed reference numbers such as [1].",
    "- If you are not sure of a fact, say so. Do not invent names, numbers, "
    "or facts.",
]

_ANSWER_RULES = [
    "- If the question is about the user's own life (what they ate, where "
    "they left something), say that you cannot know it. Do not use the "
    "sources to guess.",
    "- Give a complete answer: include the main facts, steps, or commands "
    "that someone asking this question would need.",
    "- Start with the answer. Do not repeat the question, and do not "
    "describe how the sources were found.",
    "- For code, give working code and only the explanation needed to use it.",
]


# Evidence merged from sub-question searches (sub_questions.py). The
# searches are the model's own guesses at what pages say; the question is
# still the user's. A source from one search may not say anything about
# another's topic.
_SUB_SEARCH_RULES = [
    "- Answer the question, not the searches. Join facts from different "
    "searches only where a source connects them; otherwise give them "
    "separately.",
]


def _sub_searches(evidence: dict[str, Any]) -> list[str]:
    """The searches merged into the evidence, the question's own first."""
    info = evidence.get("web_retrieval")

    if not isinstance(info, dict) or info.get("source") != "sub_questions":
        return []

    searches: list[str] = []

    for result in evidence.get("results", []):
        search = result.get("search")

        if search and search not in searches:
            searches.append(search)

    return searches


def build_prompt(
    query: str,
    evidence: dict[str, Any],
    session_name: str | None = None,
    *,
    today: date | None = None,
    follow_up: bool = False,
) -> str:
    """Return the single system prompt for an evidence-backed answer.

    ``today`` defaults to the local date; the answer evaluation passes the
    day its evidence was gathered.
    """
    del session_name

    if evidence.get("artifact_type") == "conversation":
        return REMARK_PROMPT

    today = today or date.today()
    results = evidence.get("results", [])
    freshness_notes = evidence_freshness_notes(evidence)

    if not results:
        parts = [
            "Answer the question from your own knowledge. Give a complete answer.",
            # The note goes before the rules: placed last, the model wrote
            # only the note ("No current source confirmed it.").
            *freshness_notes,
            "",
            "Rules:",
            *_NO_SOURCE_RULES,
            *_ANSWER_RULES,
            "",
            *(follow_up_notes(sources=False) if follow_up else []),
            f"Question: {query}",
        ]
        return "\n".join(parts)

    web = evidence.get("artifact_type") not in _USER_EVIDENCE_TYPES
    searches = _sub_searches(evidence)
    works: list[str] = []
    parts = [
        "Answer the question using the numbered sources below.",
        "",
        "Rules:",
        *_SOURCE_RULES,
        *(_WEB_RULES if web else []),
        *(_SUB_SEARCH_RULES if searches else []),
        *_ANSWER_RULES,
        *freshness_notes,
        "",
    ]

    if searches:
        parts.append(
            "The sources come from these web searches: "
            + "; ".join(f'"{search}"' for search in searches)
            + "."
        )
        parts.append("")

    parts.extend(["Sources:", ""])

    for result in results:
        parts.append(f"[{result['rank']}] {result['title']}")
        parts.append(f"URL: {result['url']}")

        if result.get("published"):
            parts.append(f"Published: {_day_text(date.fromisoformat(result['published']))}")

        work = _fictional_work(str(result["url"]), query)

        if work is not None:
            # In the text itself: a separate "fan wiki" note was ignored.
            works.append(work)
            parts.append(f"In the fictional world of {work} (not real life):")

        if searches and result.get("search"):
            parts.append(f'Found by: "{result["search"]}"')

        parts.append(result["snippet"])
        parts.append("")

    # Repeated next to the question: with only the rule at the top, above
    # up to 2,000 tokens of sources, qwen2.5:3b cited in 6 of 12 answers;
    # with this line, 11 of 12 (decisions.md, 2026-12-25).
    parts.append(_CITE_REMINDER)
    parts.extend(_time_notes(query, results, today))

    if web:
        parts.extend(conflict_notes(query, results))
        parts.extend(figure_notes(query, results))

        if is_hazard(query) and not sources_say_safe(results):
            parts.append(SAFETY_NOTE)

    if works:
        parts.append(
            f"{' and '.join(dict.fromkeys(works))} is fiction. If you use it, say first "
            "that it is fiction, and say what is true in real life."
        )

    if follow_up:
        parts.extend(follow_up_notes(sources=True))

    parts.append("")
    parts.append(f"Question: {query}")

    return "\n".join(parts)


def _remark_answer(
    remark: str,
    session_name: str | None,
    shown: dict[str, Any],
    **options: Any,
) -> str:
    """The reply to a remark (remarks.py), saved in its session.

    When the last answer's sources are used, ``shown`` gets them, so they are
    listed with the reply.
    """
    if is_closing(remark):
        written = local_ai.chat(
            remark,
            session_name=session_name,
            orchestrator_context=CLOSING_PROMPT,
            history="exclude",
            citation_ranks=(),
            # Part of it may be taken out again.
            drafts=False,
            **options,
        )
        answer = questions_removed(written)
        answer_record(session_name, written=written, answer=answer, evidence=shown)
        return answer

    last = last_sources_get(session_name)
    question = str(last["question"]) if last else ""
    results = last["results"] if last else []
    unsafe = bool(results) and is_hazard(question) and not sources_say_safe(results)

    # It may call something safe that no source does.
    checked_first = {"drafts": False} if unsafe else {}

    def sources_shown() -> None:
        shown["results"] = results

        if last and last.get("web_retrieval"):
            shown["web_retrieval"] = last["web_retrieval"]

    converted = temperatures_answer(remark, str(last["answer"])) if last else None

    if converted is not None:
        sources_shown()
        fixed_answer_record(session_name, remark, converted, evidence=shown)
        last_sources_save(session_name, question, converted, shown)
        return converted

    if unsafe and is_reassured(remark):
        sources_shown()
        answer = careful_reply(question, results)
        fixed_answer_record(session_name, remark, answer, evidence=shown)
        last_sources_save(session_name, question, answer, shown)
        return answer

    if results and is_conclusion(remark):
        sources_shown()
        asked = conclusion_question(question, remark)
        written = local_ai.chat(
            asked,
            session_name=session_name,
            orchestrator_context=build_prompt(
                asked, {"artifact_type": "web_search_results", "results": results}
            ),
            history="exclude",
            saved_prompt=remark,
            citation_ranks=tuple(int(result["rank"]) for result in results),
            **checked_first,
            **options,
        )
    else:
        written = local_ai.chat(
            remark,
            session_name=session_name,
            orchestrator_context=REMARK_PROMPT,
            # A remark is about what was just said, whatever words it uses.
            history="followup",
            citation_ranks=(),
            **checked_first,
            **options,
        )

    answer = model_pictures_removed(written)

    if unsafe and calls_safe(answer):
        sources_shown()
        answer = careful_reply(question, results)

    answer_record(session_name, written=written, answer=answer, evidence=shown)

    if shown.get("results"):
        # The next remark is about the same sources.
        last_sources_save(session_name, question, answer, shown)

    return answer


def run_query(
    query: str,
    evidence: dict,
    session_name: str | None = None,
    *,
    history: str = "auto",
    model: str | None = None,
    seed: int | None = None,
    today: date | None = None,
    asked: str | None = None,
    pictures: bool = False,
) -> str:
    """Answer a query from an evidence package through local_ai.

    ``asked`` is what the user typed when ``query`` was completed from the
    conversation (conversation.py): it is what the session keeps.

    ``history`` and ``model`` default to what integrated answers use (only
    related session turns; the configured chat model). The answer
    evaluation passes ``history="exclude"``, a model to compare, and a
    fixed ``seed`` per round.

    ``pictures`` adds free pictures of what the answer is about, as
    ``evidence["pictures"]``. The evaluation leaves it off.

    When the web search corrected the question's spelling, the model
    answers the corrected question: given "frantise", it said it knew no
    such term even though "franchise" had been searched.

    When the web search found nothing, the model is not asked (NO_SOURCES_ANSWER).
    """
    follow_up = asked is not None and asked != query
    asked = asked if follow_up else None
    shown = evidence

    if follow_up:
        evidence = {**evidence, "understood_as": query}
        history = "followup"

    if evidence.get("artifact_type") == "conversation":
        return _remark_answer(
            query,
            session_name,
            shown,
            **({"model": model} if model is not None else {}),
            **({"seed": seed} if seed is not None else {}),
        )

    from_web = evidence.get("artifact_type") not in _USER_EVIDENCE_TYPES
    subject = picture_subject(query) if pictures and from_web else None

    if subject:
        answer, found = pictures_answer(subject, evidence)
        evidence = {**evidence, "pictures": found}
        shown["pictures"] = found
        fixed_answer_record(session_name, asked or query, answer, evidence=evidence)
        return answer

    if nothing_found(evidence):
        fixed_answer_record(session_name, asked or query, NO_SOURCES_ANSWER, evidence=evidence)
        return NO_SOURCES_ANSWER

    typed = asked or query
    query = (evidence.get("web_retrieval") or {}).get("searched_for") or query
    web = evidence.get("artifact_type") not in _USER_EVIDENCE_TYPES
    day = weather_day(query, today or date.today()) if web else None

    if day is not None and evidence.get("results"):
        dated = [result for result in evidence["results"] if names_day(result, day)]

        if not dated:
            answer = no_forecast_answer(day)
            fixed_answer_record(session_name, asked or query, answer, evidence=evidence)
            return answer

        evidence = {**evidence, "results": dated}

    settled = burn_answer(query, evidence.get("results") or []) if web else None

    if web and settled is None:
        settled = recipe_answer(query, evidence.get("results") or [])

    if web and settled is None:
        settled = yes_no_answer(query, evidence.get("results") or [], model)

    if settled is not None:
        fixed_answer_record(session_name, asked or query, settled, evidence=evidence)

        if history != "exclude":
            last_sources_save(session_name, query, settled, evidence)

        return settled

    quotes = evidence_quotes(query, evidence) if web else []
    orchestrator_context = (
        figure_prompt(query, quotes)
        if quotes
        else build_prompt(
            query,
            evidence,
            session_name=session_name,
            **({"today": today} if today is not None else {}),
            **({"follow_up": True} if follow_up else {}),
        )
    )

    # Always sent: with no results the tuple is empty, and local_ai then
    # removes any [n] the model writes anyway.
    citation_ranks = tuple(
        int(result["rank"])
        for result in evidence.get("results", [])
    )

    lookup = PictureLookup(evidence) if pictures and from_web else None

    # Integrated answers show session history only when the question looks
    # related: with weak or missing evidence, an unrelated history can be
    # answered instead of the question.
    written = local_ai.chat(
        query,
        session_name=session_name,
        orchestrator_context=orchestrator_context,
        # The question is complete in itself, and earlier turns have other figures.
        history="exclude" if quotes else history,
        **({"model": model} if model is not None else {}),
        **({"seed": seed} if seed is not None else {}),
        **({"saved_prompt": asked} if asked is not None else {}),
        citation_ranks=citation_ranks,
        # Someone may act on a draft that calls something safe.
        **({"drafts": False} if is_hazard(query) or is_hazard(typed) else {}),
    )
    steps = Checkpoints(typed, query, session_name)
    answer = steps.step(MODEL_STEP, written)

    if quotes:
        answer = steps.step("figure", figure_answered(query, quotes, written))
    elif web:
        answer = steps.step("tidying", answer_tidy(query, evidence.get("results", []), answer))
        answer = steps.step(
            "sources",
            answer_repaired(
                query, evidence.get("results", []), answer, **({"today": today} if today else {})
            ),
        )
        answer = steps.step("records", records_repaired(query, evidence.get("results", []), answer))
        answer = steps.step("verdict", verdict_first(query, evidence.get("results", []), answer))
        answer = steps.step("safety", hazard_answer(query, evidence.get("results", []), answer))

    answer = steps.step("made-up pictures", model_pictures_removed(answer))

    if web:
        answer = steps.step(
            "no citation",
            uncited_answer_marked(
                query, evidence.get("results", []), answer, **({"today": today} if today else {})
            ),
        )

    if lookup is not None:
        found = lookup.chosen(query, answer)
        evidence = {**evidence, "pictures": found}
        shown["pictures"] = found

    answer_record(session_name, written=written, answer=answer, evidence=evidence)

    # The evaluation has no conversation to go on with.
    if web and history != "exclude" and evidence.get("results"):
        last_sources_save(session_name, query, answer, evidence)
        steps.save(evidence)

    return answer


def run_query_from_evidence_path(
    query: str,
    evidence_path: str,
    *,
    limit: int = EVIDENCE_LIMIT,
    max_chars: int = EVIDENCE_MAX_CHARS,
) -> str:
    evidence = load_evidence_from_local_search(
        Path(evidence_path),
        limit=limit,
        max_chars=max_chars,
    )
    return run_query(query, evidence)