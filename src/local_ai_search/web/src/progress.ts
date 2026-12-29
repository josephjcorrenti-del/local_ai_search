import type { QueryProgress } from "./types";

/** What the question is doing, in words. */
export function progressText(progress: QueryProgress | null): string {
  switch (progress?.stage) {
    case "followup":
      return "Reading your question...";
    case "search":
      return "Searching the web...";
    case "answer":
      return progress.sources > 0
        ? `Writing an answer from ${progress.sources} source${progress.sources === 1 ? "" : "s"}...`
        : "Writing an answer...";
    default:
      return "Working...";
  }
}

/** 32 hex digits. Not crypto.randomUUID: it is missing on plain http pages. */
export function newQueryId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}
