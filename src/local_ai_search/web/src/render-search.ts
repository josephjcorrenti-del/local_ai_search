import {
  renderDebugResponse,
  renderSources,
  renderTrust,
} from "./render-evidence";
import { escapeHtml } from "./render-utils";
import type { QueryResponse } from "./types";

export function renderSearch(response: QueryResponse): string {
  const results = response.evidence?.results ?? [];

  return `
    <section class="search-results">
      <h2>${escapeHtml(response.query)}</h2>
      ${renderTrust(response)}
      ${renderSources(results)}
      ${renderDebugResponse(response)}
    </section>
  `;
}
