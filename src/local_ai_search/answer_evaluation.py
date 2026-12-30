"""Answer evaluation over the fixed question set (Phase 2.3.2).

Asks each question in ``evaluation/questions.json`` through the same path
as an integrated answer (intent gate, evidence, prompt, local_ai) and
checks the answers:

* fact checks from ``evaluation/answer_checks.json``: patterns that must
  match (facts a helpful answer contains) and must not match (claims that
  make it wrong);
* citation checks: every [n] must name an evidence item, and an answer
  with evidence should cite it;
* whether the answer opens by repeating the question.

Patterns see only part of what makes an answer right, so every run also
writes a review file that lists each answer with the question's
must_contain and must_not_contain items for a person to judge.

Evidence is gathered once per question and stored in the run record, then
shared by every model and round, so models are compared on identical
evidence. ``--evidence-from`` reuses the evidence of an earlier run: no
search and no Tavily credits. Each question is asked ``rounds`` times,
because the same model and evidence can give different answers.

Answers use a dedicated session with history excluded, so earlier
questions never leak into later ones.
"""

from __future__ import annotations

import json
import re
import statistics
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from local_ai_search.answer_tidy import repeated_items_merged
from local_ai_search.paths import get_paths, get_repo_root
from local_ai_search.source_check import source_check
from local_ai_search.source_dates import outdated_dropped

QUESTIONS_PATH = get_repo_root() / "evaluation" / "questions.json"
CHECKS_PATH = get_repo_root() / "evaluation" / "answer_checks.json"
EVALUATION_SESSION = "eval-answers"
DEFAULT_ROUNDS = 2

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")
# A short answer that only says the sources or current sources did not
# answer, with no answer of its own ("No current source confirmed the
# answer.").
REFUSAL_MAX_CHARS = 250
_REFUSAL_PATTERN = re.compile(
    r"no (current )?sources? (confirmed|found|cover)|sources? (do not|don't|does not|doesn't|are not|did not)"
    r"|cannot (determine|answer)[^.]{0,40}sources|not (about|in|covered by) the (provided |selected )?sources",
    re.IGNORECASE,
)


def is_refusal(answer: str) -> bool:
    """True for a short answer that only says the sources did not answer."""
    return len(answer.strip()) <= REFUSAL_MAX_CHARS and bool(_REFUSAL_PATTERN.search(answer))
_WORD_PATTERN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Check:
    text: str
    patterns: tuple[re.Pattern[str], ...]
    # The answer qualifies the claim: "43 of 46" beside "sources differ".
    unless: tuple[re.Pattern[str], ...] = ()

    def matches(self, answer: str) -> bool:
        return any(pattern.search(answer) for pattern in self.patterns) and not any(
            pattern.search(answer) for pattern in self.unless
        )


@dataclass(frozen=True)
class AnswerQuestion:
    id: str
    question: str
    must_contain: tuple[str, ...]
    must_not_contain: tuple[str, ...]
    confirmed: bool
    must: tuple[Check, ...] = ()
    must_not: tuple[Check, ...] = ()
    categories: tuple[str, ...] = field(default_factory=tuple)


def _checks_build(items: Sequence[dict[str, Any]], key: str) -> tuple[Check, ...]:
    return tuple(
        Check(
            text=str(item[key]),
            patterns=tuple(re.compile(pattern, re.IGNORECASE) for pattern in item["any"]),
            unless=tuple(re.compile(pattern, re.IGNORECASE) for pattern in item.get("unless", ())),
        )
        for item in items
    )


def questions_load(
    questions_path: Path = QUESTIONS_PATH,
    checks_path: Path = CHECKS_PATH,
) -> list[AnswerQuestion]:
    """Load the question set with its answer checks.

    Fact checks of unconfirmed questions are not used: their expected
    facts still need a person to confirm them.
    """
    questions = json.loads(questions_path.read_text(encoding="utf-8"))["questions"]
    checks = json.loads(checks_path.read_text(encoding="utf-8"))["checks"]
    loaded: list[AnswerQuestion] = []

    for item in questions:
        question_checks = checks.get(item["id"], {})
        confirmed = bool(item.get("confirmed"))
        loaded.append(
            AnswerQuestion(
                id=item["id"],
                question=item["question"],
                must_contain=tuple(item.get("must_contain", ())),
                must_not_contain=tuple(item.get("must_not_contain", ())),
                confirmed=confirmed,
                must=_checks_build(question_checks.get("must", ()), "fact") if confirmed else (),
                must_not=_checks_build(question_checks.get("must_not", ()), "claim"),
                categories=tuple(item.get("categories", ())),
            )
        )

    return loaded


def questions_select(
    questions: Sequence[AnswerQuestion],
    ids: Sequence[str] = (),
) -> list[AnswerQuestion]:
    if not ids:
        return list(questions)

    known = {question.id: question for question in questions}
    unknown = [question_id for question_id in ids if question_id not in known]

    if unknown:
        raise ValueError(f"unknown question id: {', '.join(unknown)}")

    return [known[question_id] for question_id in ids]


def _words(text: str) -> list[str]:
    return _WORD_PATTERN.findall(text.lower())


def repeats_question(question: str, answer: str) -> bool:
    """True when the answer opens with the question's own words."""
    question_words = _words(question)

    if not question_words:
        return False

    return _words(answer)[: len(question_words)] == question_words


def answer_check(
    question: AnswerQuestion,
    answer: str,
    evidence_ranks: Sequence[int],
    *,
    results: list[dict[str, Any]] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Score one answer with the automatic checks.

    With ``results``, its names and numbers are also looked up in them.
    """
    cited = [int(number) for number in _CITATION_PATTERN.findall(answer)]
    allowed = set(evidence_ranks)
    facts = {check.text: check.matches(answer) for check in question.must}
    claims = [check.text for check in question.must_not if check.matches(answer)]

    return {
        "facts": facts,
        "facts_found": sum(facts.values()),
        "facts_checked": len(facts),
        "forbidden_found": claims,
        "citations": sorted(set(cited)),
        "invalid_citations": sorted({number for number in cited if number not in allowed}),
        "uncited_evidence": bool(allowed) and not cited,
        "repeats_question": repeats_question(question.question, answer),
        "repeats_list_item": repeated_items_merged(answer) != answer,
        "refusal": is_refusal(answer),
        "chars": len(answer),
        **(
            {"sources": source_check(question.question, results, answer, today=today)}
            if results
            else {}
        ),
    }


# -- evidence ---------------------------------------------------------------

EvidenceGet = Callable[[str], dict[str, Any] | None]
AnswerGet = Callable[..., str]


def evidence_get_default(query: str, *, paid: bool = True) -> dict[str, Any] | None:
    """Evidence for a question, as an integrated answer would get it."""
    from local_ai_search.evidence import resolve_evidence
    from local_ai_search.intent_gate import decide_intent

    decision = decide_intent(query, mode="integrated", session_name=EVALUATION_SESSION)

    if decision.route in ("insufficient_context", "about_app"):
        return {"results": [], "route": decision.route}

    evidence = resolve_evidence(
        query,
        decision=decision,
        session_name=EVALUATION_SESSION,
        paid=paid,
    )

    if evidence is not None:
        evidence = {**evidence, "route": decision.route}

    return evidence


def answer_get_default(
    query: str,
    evidence: dict[str, Any],
    *,
    model: str | None,
    seed: int | None = None,
    today: date | None = None,
) -> str:
    from local_ai_search import prompt_builder

    return prompt_builder.run_query(
        query,
        evidence,
        session_name=EVALUATION_SESSION,
        history="exclude",
        model=model,
        seed=seed,
        today=today,
    )


WARM_UP_PROMPT = "Reply with the word OK."


def warm_up_default(model: str | None) -> None:
    """One fixed request before a model's answers.

    With a fixed seed, an answer still depended on the request Ollama ran
    before it: the first question of a run (robots-txt) changed from run to
    run, while the same question asked second repeated exactly. A fixed
    first request makes that state the same in every run (2026-12-26).
    """
    from local_ai_search.adapters import local_ai

    local_ai.chat(
        WARM_UP_PROMPT,
        session_name=EVALUATION_SESSION,
        history="exclude",
        seed=0,
        **({"model": model} if model is not None else {}),
    )


def round_seed(round_number: int) -> int:
    """The sampling seed for a round: fixed, so a rerun repeats each answer.

    Answers are sampled (temperature 0.2), and identical evidence and
    prompt gave 78 and 72 facts of 106 on two runs (2026-12-26), more than
    most changes the evaluation judges. Each round has its own seed, so
    rounds are still two samples.
    """
    return round_number


def models_loaded_default() -> dict[str, int]:
    from local_ai.runtime import ollama_models_loaded

    return ollama_models_loaded()


class ModelWatch:
    """Notes every model Ollama has in memory while the answers are made.

    Another program's model on the same graphics card made one run twice as
    slow and its answers differ (2026-12-27). Requests by another program
    to the evaluated model itself are not seen.
    """

    def __init__(
        self, models_loaded: Callable[[], dict[str, int]], *, interval_seconds: float = 2.0
    ) -> None:
        self.models_loaded = models_loaded
        self.interval_seconds = interval_seconds
        # Model name -> the different amounts of graphics memory it had.
        self.seen: dict[str, set[int]] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def check(self) -> None:
        try:
            loaded = self.models_loaded()
        except Exception:  # noqa: BLE001 - never stops the run
            return

        for name, vram_bytes in loaded.items():
            self.seen.setdefault(name, set()).add(vram_bytes)

    def _run(self) -> None:
        while not self._stop.wait(self.interval_seconds):
            self.check()

    def __enter__(self) -> ModelWatch:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=10)
        self.check()

    def record(self) -> dict[str, list[int]]:
        return {name: sorted(sizes) for name, sizes in sorted(self.seen.items())}


def session_clear() -> None:
    subprocess.run(
        ["local-ai", "clear", "--session", EVALUATION_SESSION],
        check=False,
        capture_output=True,
        text=True,
    )


def evidence_ranks(evidence: dict[str, Any] | None) -> list[int]:
    return [int(result["rank"]) for result in (evidence or {}).get("results", [])]


def evidence_summary(evidence: dict[str, Any] | None) -> dict[str, Any]:
    if evidence is None:
        return {"status": "error", "provider": None, "result_count": 0, "urls": []}

    info = evidence.get("web_retrieval") or {}
    results = evidence.get("results", [])

    return {
        "status": info.get("status") or evidence.get("route"),
        "provider": evidence.get("provider") or info.get("provider"),
        "result_count": len(results),
        "urls": [result.get("url") for result in results],
    }


def paid_search_credits(evidence: dict[str, Any] | None) -> int:
    """Credits a question's evidence cost: 1 per new Tavily search.

    local_search reports ``paid_searches``, every Tavily request that was
    not answered from its cache, results or not. Judging by the provider
    name counted 1 credit in a run that spent 15: combined results are
    "discovery+tavily", and searches whose results were all filtered out
    carry no provider. Cached and reused evidence cost nothing. Tavily's
    basic search depth costs 1 credit (config.ini [tavily] search_depth).
    """
    info = (evidence or {}).get("web_retrieval") or {}
    return int(info.get("paid_searches") or 0)


# -- run ----------------------------------------------------------------------


def answer_evaluation_run(
    questions: Sequence[AnswerQuestion],
    models: Sequence[str | None],
    *,
    rounds: int = DEFAULT_ROUNDS,
    saved_evidence: dict[str, Any] | None = None,
    max_credits: int | None = None,
    today: date | None = None,
    evidence_get: EvidenceGet = evidence_get_default,
    answer_get: AnswerGet = answer_get_default,
    warm_up: Callable[[str | None], None] | None = None,
    models_loaded: Callable[[], dict[str, int]] | None = None,
    progress: Callable[[str], None] = lambda message: None,
    clock: Callable[[], float] = time.perf_counter,
) -> dict[str, Any]:
    """Run the questions for each model and return the run record.

    ``today`` is the date the prompt gives the model. Reused evidence keeps
    the day it was gathered, so a rerun has the same prompts and "latest"
    still fits the sources. ``models_loaded`` is asked during the answers
    which models Ollama has in memory (ModelWatch).
    """
    if rounds < 1:
        raise ValueError("rounds must be at least 1")

    if max_credits is not None and max_credits < 0:
        raise ValueError("max_credits cannot be negative")

    started_at = datetime.now(timezone.utc)
    evidence_by_id: dict[str, Any] = {}
    credits_used = 0

    for question in questions:
        if saved_evidence is not None:
            if question.id not in saved_evidence:
                raise ValueError(f"no saved evidence for question: {question.id}")
            evidence = saved_evidence[question.id]

            # Done by resolve_evidence for new evidence.
            if evidence and today is not None:
                evidence = outdated_dropped(question.question, evidence, today)

            evidence_by_id[question.id] = evidence
            continue

        progress(f"evidence: {question.id}")
        capped = max_credits is not None and credits_used >= max_credits

        try:
            evidence = (
                evidence_get(question.question, paid=False)
                if capped
                else evidence_get(question.question)
            )
        except Exception as exc:  # noqa: BLE001 - recorded, the run goes on
            evidence = {"results": [], "error": str(exc)}

        evidence_by_id[question.id] = evidence
        credits_used += paid_search_credits(evidence)

    answers: list[dict[str, Any]] = []

    watch = ModelWatch(models_loaded or dict)

    with watch:
        for model in models:
            try:
                (warm_up or warm_up_default)(model)
            except Exception:  # noqa: BLE001 - only makes reruns repeatable
                pass

            for question in questions:
                evidence = evidence_by_id[question.id]
                ranks = evidence_ranks(evidence)

                for round_number in range(1, rounds + 1):
                    progress(f"{model or 'default'}: {question.id} (round {round_number})")
                    start = clock()

                    try:
                        answer = answer_get(
                            question.question,
                            evidence or {"results": []},
                            model=model,
                            seed=round_seed(round_number),
                            **({"today": today} if today is not None else {}),
                        )
                        error = None
                    except Exception as exc:  # noqa: BLE001 - recorded, the run goes on
                        answer = ""
                        error = str(exc)

                    seconds = round(clock() - start, 1)
                    entry = {
                        "model": model,
                        "id": question.id,
                        "round": round_number,
                        "seconds": seconds,
                        "answer": answer,
                        "error": error,
                    }

                    if error is None:
                        entry["checks"] = answer_check(
                            question,
                            answer,
                            ranks,
                            results=(evidence or {}).get("results"),
                            today=today,
                        )

                    answers.append(entry)

    return {
        "run_type": "answers",
        "started_at": started_at.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "settings": {
            "models": list(models),
            "rounds": rounds,
            "question_ids": [question.id for question in questions],
            "evidence_reused": saved_evidence is not None,
            "seeds": [round_seed(n) for n in range(1, rounds + 1)],
            "today": today.isoformat() if today is not None else None,
            "max_credits": max_credits,
            "credits_used": credits_used,
            "models_loaded": watch.record(),
        },
        "summary": run_summary(answers, models),
        "evidence": evidence_by_id,
        "answers": answers,
    }


def run_summary(
    answers: Sequence[dict[str, Any]],
    models: Sequence[str | None],
) -> dict[str, Any]:
    """Per-model totals: facts found, forbidden claims, citations, time."""
    summary: dict[str, Any] = {}

    for model in models:
        entries = [entry for entry in answers if entry["model"] == model]
        checked = [entry for entry in entries if "checks" in entry]
        facts_found = sum(entry["checks"]["facts_found"] for entry in checked)
        facts_checked = sum(entry["checks"]["facts_checked"] for entry in checked)
        by_question: dict[str, list[int]] = {}

        for entry in checked:
            by_question.setdefault(entry["id"], []).append(entry["checks"]["facts_found"])

        summary[model or "default"] = {
            "answers": len(entries),
            "errors": len(entries) - len(checked),
            "facts_found": facts_found,
            "facts_checked": facts_checked,
            "fact_rate": round(facts_found / facts_checked, 3) if facts_checked else None,
            "forbidden_claims": sum(len(entry["checks"]["forbidden_found"]) for entry in checked),
            "answers_with_invalid_citations": sum(
                1 for entry in checked if entry["checks"]["invalid_citations"]
            ),
            "answers_ignoring_evidence": sum(
                1 for entry in checked if entry["checks"]["uncited_evidence"]
            ),
            "answers_repeating_question": sum(
                1 for entry in checked if entry["checks"]["repeats_question"]
            ),
            "answers_repeating_list_items": sum(
                1 for entry in checked if entry["checks"]["repeats_list_item"]
            ),
            **{
                f"claims_{key}": sum(
                    count if isinstance(count := entry["checks"]["sources"][name], int) else len(count)
                    for entry in checked
                    if "sources" in entry["checks"]
                )
                for key, name in (
                    ("checked", "claims"),
                    ("in_no_source", "unsupported"),
                    ("wrong_source", "wrong_source"),
                    ("uncited", "uncited"),
                )
            },
            "refusals": sum(1 for entry in checked if entry["checks"].get("refusal")),
            "inconsistent_questions": sorted(
                question_id
                for question_id, found in by_question.items()
                if len(set(found)) > 1
            ),
            "median_seconds": (
                statistics.median(entry["seconds"] for entry in entries) if entries else None
            ),
        }

    return summary


# -- output -------------------------------------------------------------------


def evaluation_dir() -> Path:
    return get_paths().data_root / "evaluation"


def run_record_save(record: dict[str, Any], directory: Path | None = None) -> Path:
    directory = directory or evaluation_dir()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    path = directory / f"answers_{stamp}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def review_markdown(record: dict[str, Any], questions: Sequence[AnswerQuestion]) -> str:
    """A file for a person to judge what the patterns cannot."""
    by_id = {question.id: question for question in questions}
    lines = [
        f"# Answer review: {record['started_at']}",
        "",
        "Mark each must_contain item present or absent, and each must_not_contain",
        "item found or not. Automatic checks are shown after each answer.",
        "",
    ]

    for question_id in record["settings"]["question_ids"]:
        question = by_id[question_id]
        evidence = evidence_summary(record["evidence"].get(question_id))
        lines += [
            f"## {question.id}: {question.question}",
            "",
            f"Evidence: {evidence['result_count']} results"
            f" ({evidence['status']}, {evidence['provider']})",
            *[f"- {url}" for url in evidence["urls"]],
            "",
            "Must contain:",
            *[f"- [ ] {item}" for item in question.must_contain],
            "",
            "Must not contain:",
            *[f"- [ ] {item}" for item in question.must_not_contain],
            "",
        ]

        for entry in record["answers"]:
            if entry["id"] != question_id:
                continue

            lines += [
                f"### {entry['model'] or 'default'}, round {entry['round']} ({entry['seconds']} s)",
                "",
            ]

            if entry["error"]:
                lines += [f"ERROR: {entry['error']}", ""]
                continue

            checks = entry["checks"]
            facts = ", ".join(
                f"{'+' if found else '-'} {fact}" for fact, found in checks["facts"].items()
            )
            lines += [
                *[f"> {line}" if line else ">" for line in entry["answer"].splitlines()],
                "",
                f"Checks: facts {checks['facts_found']}/{checks['facts_checked']}"
                + (f" ({facts})" if facts else ""),
            ]

            if checks["forbidden_found"]:
                lines.append(f"Forbidden: {'; '.join(checks['forbidden_found'])}")
            if checks["invalid_citations"]:
                lines.append(f"Invalid citations: {checks['invalid_citations']}")
            if checks["uncited_evidence"]:
                lines.append("Evidence was given but not cited.")
            if checks["repeats_question"]:
                lines.append("Opens by repeating the question.")
            if checks.get("refusal"):
                lines.append("Refuses: says the sources did not answer, and gives no answer.")

            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def model_warnings(record: dict[str, Any]) -> list[str]:
    """Why this run's answers and times may not compare with other runs."""
    settings = record.get("settings") or {}
    loaded = settings.get("models_loaded") or {}
    warnings = []

    # The default model has no name here, so more models than were asked for
    # means another program loaded one.
    if len(loaded) > len(settings.get("models") or []):
        warnings.append(
            "WARNING: another program used Ollama during this run (models loaded: "
            + ", ".join(loaded)
            + "); do not compare its answers or times"
        )

    for name, sizes in loaded.items():
        if len(sizes) > 1:
            warnings.append(
                f"WARNING: {name} was loaded in {len(sizes)} different ways during this run;"
                " seeded answers may not repeat"
            )

    return warnings


def summary_lines(record: dict[str, Any]) -> list[str]:
    lines = model_warnings(record)

    for model, totals in record["summary"].items():
        rate = totals["fact_rate"]
        lines.append(
            f"{model}: facts {totals['facts_found']}/{totals['facts_checked']}"
            f" ({'n/a' if rate is None else f'{rate:.0%}'}),"
            f" forbidden {totals['forbidden_claims']},"
            f" invalid citations {totals['answers_with_invalid_citations']},"
            f" uncited evidence {totals['answers_ignoring_evidence']},"
            f" repeats question {totals['answers_repeating_question']},"
            f" repeats list items {totals['answers_repeating_list_items']},"
            f" refusals {totals.get('refusals', 0)},"
            f" errors {totals['errors']},"
            f" median {totals['median_seconds']} s"
        )

        # Not in records from before 2026-12-30.
        if totals.get("claims_checked"):
            lines.append(
                f"  names, quotes, amounts and numbers {totals['claims_checked']}:"
                f" in no source {totals['claims_in_no_source']},"
                f" cited to the wrong source {totals['claims_wrong_source']},"
                f" uncited {totals['claims_uncited']}"
            )

        if totals["inconsistent_questions"]:
            lines.append(
                f"  inconsistent across rounds: {', '.join(totals['inconsistent_questions'])}"
            )

    settings = record.get("settings") or {}

    if not settings.get("evidence_reused"):
        cap = settings.get("max_credits")
        lines.append(
            f"Paid searches (Tavily, Exa): {settings.get('credits_used', 0)}"
            + (f" (cap {cap})" if cap is not None else "")
        )

    return lines
