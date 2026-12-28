import { escapeAttr, escapeHtml, webUrl } from "./render-utils";
import { publishedText, trustSummary, trustWarnings } from "./trust";
import type { EvidenceResult, QueryResponse } from "./types";

/** One source: its number, title, site and date, with the excerpt closed. */
export function renderSource(result: EvidenceResult): string {
  const url = webUrl(result.url);
  const title = escapeHtml(result.title || "Untitled");
  const place = url
    ? new URL(url).hostname.replace(/^www\./, "")
    : result.path || result.source_type || "";
  const about = [place, url ? publishedText(result) : ""].filter(Boolean);

  return `
    <li class="source">
      <span class="source-rank">${result.rank}</span>
      <div class="source-body">
        ${
          url
            ? `<a class="result-title" href="${escapeAttr(url)}" target="_blank" rel="noopener noreferrer">${title}</a>`
            : `<strong class="result-title">${title}</strong>`
        }
        <div class="source-about">${escapeHtml(about.join(" · "))}</div>
        ${
          result.snippet
            ? `<details class="excerpt"><summary>Excerpt</summary><p>${escapeHtml(result.snippet)}</p></details>`
            : ""
        }
      </div>
    </li>
  `;
}

export function renderSources(results: EvidenceResult[]): string {
  return `<ul class="source-list">${results.map(renderSource).join("")}</ul>`;
}

export function renderTrust(response: QueryResponse): string {
  const summary = trustSummary(response, new Date());

  return `
    ${summary ? `<p class="trust-summary">${escapeHtml(summary)}</p>` : ""}
    ${trustWarnings(response)
      .map((warning) => `<p class="trust-warning">${escapeHtml(warning)}</p>`)
      .join("")}
  `;
}

export function renderDebugResponse(response: QueryResponse): string {
  return `
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${escapeHtml(JSON.stringify(response, null, 2))}</pre>
    </details>
  `;
}
