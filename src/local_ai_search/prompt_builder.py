from __future__ import annotations

from pathlib import Path
from typing import Any


from local_ai_search.adapters import local_ai
from local_ai_search.config import EVIDENCE_LIMIT, EVIDENCE_MAX_CHARS
from local_ai_search.evidence import load_evidence_from_local_search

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

    if not has_results and status == "zero_results":
        return [
            "- A web search found no relevant results for this question. "
            "Answer from general knowledge and say that no current source "
            f"confirmed the answer.{exception}"
        ]

    if not has_results and status == "unavailable":
        return [
            "- Current web sources could not be checked for this question. "
            "Answer from general knowledge and say that the answer could "
            f"not be checked against current sources.{exception}"
        ]

    return []


def build_prompt(
    query: str,
    evidence: dict[str, Any],
    session_name: str | None = None,
) -> str:
    del session_name
    parts = [
        "You are a helpful AI assistant.",
        "",
        "Your primary goal is to answer the user's question accurately, concisely, and conversationally.",
        "",
        "Evidence:",
        "- The evidence below has been selected for you.",
        "- Use it as your primary source of factual information when it is relevant.",
        "- Evidence supplied by the application may not be exhaustive.",
        "- If the evidence is insufficient, combine it with general model knowledge when appropriate.",
        "",
        "Uncertainty and competing evidence:",
        "- Compare the evidence items for agreement, disagreement, and missing detail before answering.",
        "- When evidence conflicts, describe the competing claims and the disagreement explicitly.",
        "- Do not silently choose one conflicting claim.",
        "- If one claim is better supported, explain why and qualify the conclusion.",
        "- When evidence is incomplete, separate what is established, what is uncertain, and what information is missing.",
        '- Use clear language such as "the evidence suggests," "the sources disagree," or "the available evidence does not establish this."',
        "- Do not present uncertain information as fact.",
        "- Prefer acknowledging uncertainty over guessing.",
        "",
        "Inline evidence references:",
        "- Cite factual claims supported by the selected evidence.",
        "- Use the evidence rank in square brackets, such as [1].",
        "- Cite multiple sources separately, such as [1][3].",
        "- Place each reference immediately after the claim it supports.",
        "- If you use selected evidence, include at least one valid reference.",
        "- Reference only ranks that appear in the selected evidence.",
        "- Do not cite unsupported claims or invent references.",
        "- Example: SQLite is an embedded database [1]. DuckDB is designed for analytical workloads [2][3].",
        "- Do not describe how many sources you used.",
        "- Do not describe the retrieval process.",
        "- Do not explain which evidence items you received.",
        "",
        "Conversation:",
        "- Answer the user's question first.",
        "- Avoid unnecessary preambles.",
        "- Do not repeat the question.",
        "- Prefer complete answers over verbose answers.",
        "",
        "Code:",
        "- When asked for code, produce working code.",
        "- Include only the explanation necessary to understand it.",
        "- Do not attribute common programming constructs to individual sources.",
        "",
    ]

    freshness_notes = evidence_freshness_notes(evidence)

    if freshness_notes:
        parts.extend(["Evidence freshness:", *freshness_notes, ""])

    parts.extend(["Selected evidence:", ""])

    for result in evidence.get("results", []):
        parts.append(f"[{result['rank']}] {result['title']}")
        parts.append(f"URL: {result['url']}")
        parts.append("Snippet:")
        parts.append(result["snippet"])
        parts.append("")

    parts.append(f"Current question: {query}")

    return "\n".join(parts).rstrip()


def run_query(
    query: str,
    evidence: dict,
    session_name: str | None = None,
    *,
    history: str = "auto",
    model: str | None = None,
) -> str:
    """Answer a query from an evidence package through local_ai.

    ``history`` and ``model`` default to what integrated answers use (only
    related session turns; the configured chat model). The answer
    evaluation passes ``history="exclude"`` and a model to compare.
    """
    orchestrator_context = build_prompt(
        query,
        evidence,
        session_name=session_name,
    )

    citation_ranks = tuple(
        int(result["rank"])
        for result in evidence.get("results", [])
    )
    citation_options = (
        {"citation_ranks": citation_ranks}
        if citation_ranks
        else {}
    )

    # Integrated answers show session history only when the question looks
    # related: with weak or missing evidence, an unrelated history can be
    # answered instead of the question.
    return local_ai.chat(
        query,
        session_name=session_name,
        orchestrator_context=orchestrator_context,
        history=history,
        **({"model": model} if model is not None else {}),
        **citation_options,
    )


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