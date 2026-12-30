from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
import sys
import time

from local_ai_search.answer_sources import sources_lines
from local_ai_search import prompt_builder
from local_ai_search.adapters import local_ai, local_search
from local_ai_search.adapters.subprocesses import run_external_command
from local_ai_search.artifacts import latest_web_artifact_for_query
from local_ai_search.config import ConfigError, SUPPORTED_SEARCH_PROVIDERS, load_config
from local_ai_search.evidence import (
    EvidenceError,
    evidence_char_count,
    format_evidence_preview,
    load_evidence_from_local_search,
    resolve_evidence,
)
from local_ai_search.intent_gate import decide_intent
from local_ai_search.logging import elapsed_ms_get, log_event
from local_ai_search.output import fail_print, info_print, pass_print, warn_print
from local_ai_search.paths import ensure_runtime_dirs
from local_ai_search.pictures import pictures_evidence, pictures_lines
from local_ai_search.session_evidence import build_session_evidence


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def serve_command(args):
    import uvicorn
    from local_ai_search.api.app import create_app

    try:
        api_config = load_config().api
    except ConfigError as exc:
        fail_print(f"config error: {exc}")
        return 1

    host = args.host or api_config.host
    port = args.port or api_config.port

    if host not in LOOPBACK_HOSTS:
        warn_print(
            f"serving on {host}: other machines on the network can use this "
            "API, and it has no login"
        )

    uvicorn.run(create_app(), host=host, port=port)
    return 0

def cmd_status(args: argparse.Namespace) -> int:
    started_at = time.perf_counter()
    log_event("status.start", command="status", event_outcome="start")

    try:
        paths = ensure_runtime_dirs()

        info_print("local_ai_search status")
        print()
        info_print("paths")
        print(f"[*]   repo_root:    {paths.repo_root}")
        print(f"[*]   data_root:    {paths.data_root}")
        print(f"[*]   log_dir:      {paths.log_dir}")
        print(f"[*]   run_log:      {paths.run_log}")
        print(f"[*]   evidence_dir: {paths.evidence_dir}")
        print(f"[*]   exports_dir:  {paths.exports_dir}")

        exit_code = 0

        if not args.self_only:
            exit_code = _ecosystem_status_run()

        log_event(
            "status.done",
            command="status",
            event_outcome="success" if exit_code == 0 else "failure",
            elapsed_ms=elapsed_ms_get(started_at),
        )

        return exit_code
    except Exception as exc:
        log_event(
            "status.error",
            level="ERROR",
            command="status",
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            elapsed_ms=elapsed_ms_get(started_at),
        )
        raise


def _check_writable_dir(path) -> bool:
    path.mkdir(parents=True, exist_ok=True)
    test_file = path / ".write_test"
    test_file.write_text("ok", encoding="utf-8")
    test_file.unlink()
    return True


def cmd_doctor(args: argparse.Namespace) -> int:
    started_at = time.perf_counter()
    log_event("doctor.start", command="doctor", event_outcome="start")

    try:
        paths = ensure_runtime_dirs()

        info_print("local_ai_search doctor")
        print()

        checks = [
            ("data_root writable", paths.data_root),
            ("log_dir writable", paths.log_dir),
            ("evidence_dir writable", paths.evidence_dir),
            ("exports_dir writable", paths.exports_dir),
        ]

        for label, path in checks:
            _check_writable_dir(path)
            pass_print(label)

        try:
            config = load_config()
        except ConfigError as exc:
            fail_print(f"config loaded: {exc}")
            log_event(
                "doctor.error",
                level="ERROR",
                command="doctor",
                event_outcome="failure",
                error_message=str(exc),
                error_type=type(exc).__name__,
                elapsed_ms=elapsed_ms_get(started_at),
            )
            return 1

        pass_print("config loaded")
        pass_print(f"search_provider valid: {config.search_provider}")
        print()
        info_print("doctor passed")

        exit_code = 0

        if not args.self_only:
            exit_code = _ecosystem_doctor_run()

        log_event(
            "doctor.done",
            command="doctor",
            event_outcome="success" if exit_code == 0 else "failure",
            elapsed_ms=elapsed_ms_get(started_at),
        )

        return exit_code
    except Exception as exc:
        log_event(
            "doctor.error",
            level="ERROR",
            command="doctor",
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            elapsed_ms=elapsed_ms_get(started_at),
        )
        raise


def cmd_config_show(_args: argparse.Namespace) -> int:
    started_at = time.perf_counter()
    log_event("config_show.start", command="config-show", event_outcome="start")

    try:
        config = load_config()

        info_print("local_ai_search config")
        print()
        print(f"[*] search_provider: {config.search_provider}")
        print()
        info_print("supported providers")
        for provider in SUPPORTED_SEARCH_PROVIDERS:
            info_print(f"  - {provider}")

        log_event(
            "config_show.done",
            command="config-show",
            event_outcome="success",
            elapsed_ms=elapsed_ms_get(started_at),
        )
        return 0
    except Exception as exc:
        log_event(
            "config_show.error",
            level="ERROR",
            command="config-show",
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            elapsed_ms=elapsed_ms_get(started_at),
        )
        raise


def cmd_inspect_evidence(args: argparse.Namespace) -> int:
    started_at = time.perf_counter()
    log_event("evidence.inspect.start", command="inspect-evidence", event_outcome="start")

    try:
        if not Path(args.path).is_file():
            # A question here went to local-search as a path and crashed.
            raise EvidenceError(
                f"not an evidence artifact file: {args.path} "
                "(inspect-evidence takes a saved artifact path; "
                "use `trace QUESTION` to see a question's sources)"
            )

        evidence = load_evidence_from_local_search(
            Path(args.path),
            limit=args.limit,
            max_chars=args.max_chars,
        )

        if args.json:
            print(json.dumps(evidence, indent=2))
        else:
            info_print("local_ai_search evidence")
            print()
            print(f"[*] retrieval_version: {evidence.get('retrieval_version')}")
            print(f"[*] artifact_type:      {evidence.get('artifact_type')}")
            print(f"[*] provider:           {evidence.get('provider')}")
            print(f"[*] query:              {evidence.get('query')}")
            print(f"[*] result_count:       {len(evidence.get('results', []))}")
            print(f"[*] char_count:         {evidence_char_count(evidence)}")
            print()
            print(format_evidence_preview(evidence))

        log_event(
            "evidence.inspect.done",
            command="inspect-evidence",
            event_outcome="success",
            elapsed_ms=elapsed_ms_get(started_at),
            result_count=len(evidence.get("results", [])),
            #char_count=evidence_char_count(evidence),
        )
        return 0

    except EvidenceError as exc:
        fail_print(str(exc))
        log_event(
            "evidence.inspect.error",
            level="ERROR",
            command="inspect-evidence",
            event_outcome="failure",
            error_message=str(exc),
            error_type=type(exc).__name__,
            elapsed_ms=elapsed_ms_get(started_at),
        )
        return 1


def _external_command_run(command: list[str]) -> int:
    print()
    info_print(" ".join(command))

    exit_code = run_external_command(command)

    if exit_code == 127:
        fail_print(f"command not found: {command[0]}")
        return 1

    return exit_code


def _adapter_exit_code_normalize(exit_code: int, command_name: str) -> int:
    if exit_code == 127:
        fail_print(f"command not found: {command_name}")
        return 1

    return exit_code


def _ecosystem_status_run() -> int:
    exit_code = 0
    print()
    info_print("local-search status")
    exit_code = max(exit_code, _adapter_exit_code_normalize(local_search.run_status(), "local-search"))
    print()
    info_print("local-ai status")
    exit_code = max(exit_code, _adapter_exit_code_normalize(local_ai.run_status(), "local-ai"))
    return exit_code


def _ecosystem_doctor_run() -> int:
    exit_code = 0
    print()
    info_print("local-search doctor")
    exit_code = max(exit_code, _adapter_exit_code_normalize(local_search.run_doctor(), "local-search"))
    print()
    info_print("local-ai doctor")
    exit_code = max(exit_code, _adapter_exit_code_normalize(local_ai.run_doctor(), "local-ai"))
    return exit_code


def _ecosystem_config_show_run() -> int:
    exit_code = 0
    exit_code = max(exit_code, _external_command_run(["local-search", "config-show"]))
    exit_code = max(exit_code, _external_command_run(["local-ai", "config-show"]))
    return exit_code


def cmd_local_ai(args: argparse.Namespace) -> int:
    if not args.args:
        fail_print("missing local-ai command")
        return 2

    return _external_command_run(["local-ai", *args.args])


def cmd_local_search(args: argparse.Namespace) -> int:
    if not args.args:
        fail_print("missing local-search command")
        return 2

    return _external_command_run(["local-search", *args.args])


def sub_search_lines(info: dict) -> list[str]:
    """The extra searches run because the first found too few sources."""
    sub_searches = info.get("sub_searches") or []

    if not sub_searches:
        return []

    lines = ["too few sources; also searched for:"]

    for item in sub_searches:
        count = item.get("result_count") or 0
        lines.append(
            f'  "{item.get("search")}": {count} source{"" if count == 1 else "s"}'
        )

    return lines


def web_retrieval_report(evidence: dict) -> None:
    """Tell the user how current the web evidence is, on stderr."""
    info = evidence.get("web_retrieval")

    if not isinstance(info, dict):
        return

    if info.get("searched_for"):
        info_print(f"spelling corrected; searched for: {info['searched_for']}")

    for line in sub_search_lines(info):
        info_print(line)

    status = info.get("status")

    if status == "stale":
        warn_print(
            "using older saved web results"
            + (f" from {info['fetched_at']}" if info.get("fetched_at") else "")
        )
    elif status in {"unavailable", "zero_results"} and not evidence.get("results"):
        warn_print(
            "no web evidence found"
            if prompt_builder.nothing_found(evidence)
            else "no web evidence found; answering from model knowledge"
        )

    for warning in info.get("warnings") or []:
        warn_print(str(warning))


def cmd_query(args: argparse.Namespace) -> int:
    if args.session is not None:
        try:
            args.session = local_ai.session_name_validate(args.session)
        except ValueError as exc:
            fail_print(str(exc))
            return 2

    if args.ai_only:
        answer = local_ai.chat(
            args.query,
            session_name=args.session,
        )
        print(answer)
        return 0

    if args.web_only:
        return local_search.search(args.query)

    from local_ai_search.conversation import question_resolve
    from local_ai_search.timing import AnswerTiming

    decision = decide_intent(
        args.query,
        mode="integrated",
        session_name=args.session,
    )
    timing = AnswerTiming()

    with timing.part("followup"):
        question, decision = question_resolve(args.query, decision, args.session)

    asked = {"asked": args.query} if question != args.query else {}

    if asked:
        info_print(f"understood as: {question}")

    if decision.route == "insufficient_context":
        print(
            "I don't have enough conversation context to answer that. "
            "Use --session with the relevant session, or restate the context."
        )
        return 0

    if decision.route == "about_app":
        from local_ai_search.about_app import about_answer

        print(about_answer(args.query))
        return 0

    from local_ai_search.clarify import clarification_needed

    clarification = clarification_needed(
        question, decision=decision, session_name=args.session
    )

    if clarification:
        print(clarification)
        return 0

    with timing.part("search"):
        evidence = pictures_evidence(question) or resolve_evidence(
            question,
            decision=decision,
            session_name=args.session,
            limit=args.limit,
            max_chars=args.max_chars,
            **asked,
        )

    if evidence is None:
        return 1

    web_retrieval_report(evidence)

    print()

    with timing.part("answer"):
        answer = prompt_builder.run_query(
            question,
            evidence,
            session_name=args.session,
            pictures=True,
            **asked,
        )

    timing.log(route=decision.route, evidence=evidence, follow_up=bool(asked))
    print(answer)

    for lines in (pictures_lines(evidence), sources_lines(answer, evidence)):
        if lines:
            print()
            print("\n".join(lines))

    return 0


def cmd_timings(args: argparse.Namespace) -> int:
    from local_ai_search.timing import timing_lines

    print("\n".join(timing_lines(days=args.days)))
    return 0


def cmd_checks(args: argparse.Namespace) -> int:
    from local_ai_search.checkpoints import summary_lines

    print("\n".join(summary_lines(days=args.days)))
    return 0


def cmd_eval_answers(args: argparse.Namespace) -> int:
    from local_ai_search import answer_evaluation as evaluation

    try:
        questions = evaluation.questions_select(evaluation.questions_load(), args.ids)
    except (OSError, ValueError, KeyError) as exc:
        fail_print(f"cannot load the evaluation questions: {exc}")
        return 2

    saved_evidence = None
    today = date.today()

    if args.evidence_from:
        try:
            saved = json.loads(Path(args.evidence_from).read_text(encoding="utf-8"))
            saved_evidence = saved["evidence"]
            # The day the evidence was gathered (see answer_evaluation_run).
            today = date.fromisoformat(
                saved["settings"].get("today") or saved["started_at"][:10]
            )
        except (OSError, ValueError, KeyError) as exc:
            fail_print(f"cannot read evidence from {args.evidence_from}: {exc}")
            return 2

    models = args.models or [None]
    evaluation.session_clear()

    try:
        record = evaluation.answer_evaluation_run(
            questions,
            models,
            rounds=args.rounds,
            saved_evidence=saved_evidence,
            max_credits=args.max_credits,
            today=today,
            models_loaded=evaluation.models_loaded_default,
            progress=lambda message: print(message, file=sys.stderr, flush=True),
        )
    except ValueError as exc:
        fail_print(str(exc))
        return 2
    finally:
        evaluation.session_clear()

    record_path = evaluation.run_record_save(record)
    review_path = record_path.with_suffix(".md")
    review_path.write_text(evaluation.review_markdown(record, questions), encoding="utf-8")

    for line in evaluation.summary_lines(record):
        info_print(line)

    info_print(f"run record: {record_path}")
    info_print(f"review: {review_path}")
    return 0


def cmd_trace(args: argparse.Namespace) -> int:
    from local_ai_search.trace import trace_text

    print(trace_text(" ".join(args.question)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="local-ai-search")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument(
        "--host",
        default=None,
        help="Address to listen on (default: [api] host, 127.0.0.1)",
    )
    serve_parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port to listen on (default: [api] port, 8765)",
    )
    serve_parser.set_defaults(func=serve_command)

    status_parser = subparsers.add_parser("status")
    status_parser.set_defaults(func=cmd_status)

    status_parser.add_argument(
        "--self",
        action="store_true",
        dest="self_only",
        help="Check only local_ai_search.",
    )

    doctor_parser = subparsers.add_parser("doctor")
    doctor_parser.set_defaults(func=cmd_doctor)

    doctor_parser.add_argument(
        "--self",
        action="store_true",
        dest="self_only",
        help="Check only local_ai_search.",
    )

    config_show_parser = subparsers.add_parser("config-show")
    config_show_parser.set_defaults(func=cmd_config_show)

    inspect_evidence_parser = subparsers.add_parser("inspect-evidence")
    inspect_evidence_parser.add_argument("path")
    inspect_evidence_parser.add_argument("--limit", type=int, default=5)
    inspect_evidence_parser.add_argument("--max-chars", type=int, default=4000)
    inspect_evidence_parser.set_defaults(func=cmd_inspect_evidence)

    eval_answers_parser = subparsers.add_parser(
        "eval-answers",
        help="Answer the evaluation questions and check the answers",
    )
    eval_answers_parser.add_argument(
        "--id",
        dest="ids",
        action="append",
        default=[],
        help="Question id to run (repeatable; default: all)",
    )
    eval_answers_parser.add_argument(
        "--model",
        dest="models",
        action="append",
        default=[],
        help="Model to compare (repeatable; default: the configured chat model)",
    )
    eval_answers_parser.add_argument(
        "--rounds",
        type=int,
        default=2,
        help="Times to ask each question per model (default: 2)",
    )
    eval_answers_parser.add_argument(
        "--evidence-from",
        default=None,
        help=(
            "Reuse the evidence of an earlier answers_*.json run: no search, "
            "no Tavily credits, identical evidence"
        ),
    )
    eval_answers_parser.add_argument(
        "--max-credits",
        type=int,
        default=None,
        help=(
            "Stop new Tavily searches after this many credits; later questions "
            "use discovery and cached results only"
        ),
    )
    eval_answers_parser.set_defaults(func=cmd_eval_answers)

    timings_parser = subparsers.add_parser(
        "timings",
        help="Show how long answers took and where the time went (reads the logs)",
    )
    timings_parser.add_argument("--days", type=float, default=7, help="Days to include (default: 7)")
    timings_parser.set_defaults(func=cmd_timings)

    checks_parser = subparsers.add_parser(
        "checks",
        help="Show how well answers match their sources, and where they go wrong",
    )
    checks_parser.add_argument("--days", type=float, default=7, help="Days to include (default: 7)")
    checks_parser.set_defaults(func=cmd_checks)

    trace_parser = subparsers.add_parser(
        "trace",
        help="Explain where the evidence for a question came from (reads the logs)",
    )
    trace_parser.add_argument("question", nargs="+")
    trace_parser.set_defaults(func=cmd_trace)

    local_ai_parser = subparsers.add_parser(
        "local-ai",
        help="Pass through to local-ai",
    )
    local_ai_parser.add_argument("args", nargs=argparse.REMAINDER)
    local_ai_parser.set_defaults(func=cmd_local_ai)

    local_search_parser = subparsers.add_parser(
        "local-search",
        help="Pass through to local-search",
    )
    local_search_parser.add_argument("args", nargs=argparse.REMAINDER)
    local_search_parser.set_defaults(func=cmd_local_search)

    parser.add_argument("query", nargs="?")
    parser.add_argument("--ai-only", action="store_true")
    parser.add_argument("--web-only", action="store_true")
    parser.add_argument("--session", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--max-chars", type=int, default=None)

    inspect_evidence_parser.add_argument(
        "--json",
        action="store_true",
        help="Print validated evidence JSON.",
    )

    return parser


def main() -> int:
    known_commands = {
        "serve",
        "status",
        "doctor",
        "config-show",
        "inspect-evidence",
        "eval-answers",
        "trace",
        "timings",
        "checks",
        "local-ai",
        "local-search",
    }

    argv = sys.argv[1:]

    if not argv:
        parser = build_parser()
        parser.print_help()
        return 0

    first = argv[0]

    if first in {"-h", "--help"}:
        parser = build_parser()
        parser.print_help()
        return 0

    if first not in known_commands:
        query_parser = argparse.ArgumentParser(add_help=False)
        query_parser.add_argument("query", nargs="+")
        query_parser.add_argument("--ai-only", action="store_true")
        query_parser.add_argument("--web-only", action="store_true")
        query_parser.add_argument("--session", default=None)
        query_parser.add_argument("--limit", type=int, default=None)
        query_parser.add_argument("--max-chars", type=int, default=None)

        query_args = query_parser.parse_args(argv)
        query_args.query = " ".join(query_args.query)

        return cmd_query(query_args)

    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
