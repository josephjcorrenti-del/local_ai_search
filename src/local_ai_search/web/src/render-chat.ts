import {
  renderDebugResponse,
  renderSources,
  renderTrust,
} from "./render-evidence";
import {
  escapeHtml,
  formatTextWithEvidenceReferences,
} from "./render-utils";
import { answerText, sourcesByUse } from "./trust";
import type { QueryResponse } from "./types";

export type ChatTurn = {
  query: string;
  response: QueryResponse;
};

export function renderChat(turns: ChatTurn[]): string {
  if (turns.length === 0) {
    return "";
  }

  return `
    <section class="chat">
      ${turns.map((turn) => renderTurn(turn)).join("")}
    </section>
  `;
}

function renderTurn(turn: ChatTurn): string {
  const { response } = turn;
  const { cited, uncited } = sourcesByUse(response);

  return `
    <section class="chat-turn">
      <article class="message user-message">
        <div class="avatar">●</div>
        <div class="message-body">
          <div class="message-label">You</div>
          <p>${escapeHtml(turn.query)}</p>
        </div>
      </article>

      <article class="message assistant-message">
        <div class="avatar bot">◎</div>
        <div class="message-body">
          <div class="message-label assistant-label">Local AI Search</div>
          <div class="answer">${formatTextWithEvidenceReferences(
            answerText(response),
            response.evidence?.results ?? [],
          )}</div>
          ${renderTrust(response)}
          ${
            cited.length > 0
              ? `<section class="sources"><h3>Sources cited</h3>${renderSources(cited)}</section>`
              : ""
          }
          ${
            uncited.length > 0
              ? `<details class="sources"><summary>Found but not cited (${uncited.length})</summary>${renderSources(uncited)}</details>`
              : ""
          }
          ${renderDebugResponse(response)}
        </div>
      </article>
    </section>
  `;
}
