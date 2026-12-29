import type { EvidenceResult, QueryResponse, SessionMessage } from "./types";

/** What the reader needs to know to judge an answer. */

export function citedRanks(answer: string | null): Set<number> {
  // "a[1]" in code is no citation.
  const text = (answer ?? "").replace(/```[\s\S]*?(```|$)|`[^`\n]+`/g, "");

  return new Set(
    [...text.matchAll(/\[(\d+)\]/g)].map((match) => Number(match[1])),
  );
}

export function sourcesByUse(response: QueryResponse): {
  cited: EvidenceResult[];
  uncited: EvidenceResult[];
} {
  const ranks = citedRanks(response.answer);
  const results = response.evidence?.results ?? [];

  return {
    cited: results.filter((result) => ranks.has(result.rank)),
    uncited: results.filter((result) => !ranks.has(result.rank)),
  };
}

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

export function ageText(fetchedAt: string, now: Date): string {
  const minutes = Math.floor((now.getTime() - Date.parse(fetchedAt)) / 60000);

  if (!Number.isFinite(minutes)) {
    return "";
  }

  if (minutes < 2) {
    return "just now";
  }

  if (minutes < 60) {
    return `${minutes} minutes ago`;
  }

  const hours = Math.floor(minutes / 60);
  return hours < 48
    ? `${plural(hours, "hour")} ago`
    : `${Math.floor(hours / 24)} days ago`;
}

/** "10 Nov 2017", or "date unknown". */
export function publishedText(result: EvidenceResult): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(result.published ?? "");

  if (!match) {
    return "date unknown";
  }

  const month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[
    Number(match[2]) - 1
  ];
  return month ? `${Number(match[3])} ${month} ${match[1]}` : "date unknown";
}

/** "5 sources · 3 cited · searched 2 hours ago" */
export function trustSummary(response: QueryResponse, now: Date): string {
  const results = response.evidence?.results ?? [];
  const web = response.retrieval;

  if (results.length === 0) {
    if (response.evidence?.pictures?.length) {
      return "Free pictures from Wikipedia";
    }

    if (web?.web_status) {
      return "No web sources found";
    }

    const fromModel =
      response.mode === "ai_only" ||
      (web?.status !== "needs_clarification" &&
        web?.status !== "insufficient_context" &&
        response.intent?.route !== "about_app");

    return fromModel ? "From the model's own knowledge, no sources used" : "";
  }

  const parts = [plural(results.length, "source")];

  if (response.mode !== "web_only") {
    parts.push(`${sourcesByUse(response).cited.length} cited`);
  }

  const age = web?.fetched_at ? ageText(web.fetched_at, now) : "";

  if (age) {
    parts.push(`searched ${age}`);
  }

  return parts.join(" · ");
}

export function trustWarnings(response: QueryResponse): string[] {
  const web = response.retrieval;
  const warnings: string[] = [];

  if (web?.understood_as) {
    warnings.push(`Understood as: ${web.understood_as}`);
  }

  if (web?.searched_for) {
    warnings.push(`Spelling corrected. Searched for: ${web.searched_for}`);
  }

  if (web?.web_status === "stale") {
    warnings.push("A new search was not possible, so these are older saved results.");
  }

  warnings.push(...(web?.warnings ?? []));

  if (
    response.mode === "integrated" &&
    (response.evidence?.results ?? []).length > 0 &&
    sourcesByUse(response).cited.length === 0
  ) {
    warnings.push("The answer cites none of its sources. Check its claims.");
  }

  return warnings;
}

/** A saved answer in the form of a new one, so both are shown alike. */
export function savedResponse(
  message: SessionMessage,
  session: string,
): QueryResponse | null {
  const { details } = message;

  if (!details) {
    return null;
  }

  const { web, route, understood_as } = details;

  return {
    ok: true,
    mode: "integrated",
    query: "",
    session,
    workspace: null,
    answer: message.content,
    evidence: { results: details.sources, pictures: details.pictures },
    accounting: null,
    intent: { route: route ?? "", reason: "" },
    retrieval: {
      status: route === "needs_clarification" ? route : "used",
      reason: null,
      web_status: web ? (web.status ?? "used") : null,
      searched_for: web?.searched_for,
      understood_as,
      fetched_at: web?.fetched_at,
      warnings: web?.warnings ?? [],
    },
    elapsed_ms: 0,
    error: null,
  };
}

export function answerText(response: QueryResponse): string {
  if (response.answer) {
    return response.answer;
  }

  return response.retrieval?.status === "insufficient_context"
    ? "I can't tell what this refers to. Open the session it belongs to, or ask again with the details."
    : "No answer returned.";
}
