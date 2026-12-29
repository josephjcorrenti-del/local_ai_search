import {
  renderDebugResponse,
  renderSources,
  renderTrust,
} from "./render-evidence";
import {
  escapeHtml,
  formatText,
  renderPictures,
  formatTextWithEvidenceReferences,
} from "./render-utils";
import { answerText, savedResponse, sourcesByUse } from "./trust";
import type { QueryResponse, SessionHistory } from "./types";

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

function renderMessage(role: "user" | "assistant", body: string): string {
  const mine = role === "user";

  return `
    <article class="message ${mine ? "user-message" : "assistant-message"}">
      <div class="avatar${mine ? "" : " bot"}">${mine ? "●" : "◎"}</div>
      <div class="message-body">
        <div class="message-label${mine ? "" : " assistant-label"}">${mine ? "You" : "Local AI Search"}</div>
        ${body}
      </div>
    </article>
  `;
}

function renderAnswer(response: QueryResponse): string {
  const { cited, uncited } = sourcesByUse(response);

  return `
    <div class="answer">${formatTextWithEvidenceReferences(
      answerText(response),
      response.evidence?.results ?? [],
    )}</div>
    ${renderPictures(response.evidence?.pictures ?? [])}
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
  `;
}

function renderTurn(turn: ChatTurn): string {
  return `
    <section class="chat-turn">
      ${renderMessage("user", `<p>${escapeHtml(turn.query)}</p>`)}
      ${renderMessage(
        "assistant",
        renderAnswer(turn.response) + renderDebugResponse(turn.response),
      )}
    </section>
  `;
}

export function renderSessionHistory(history: SessionHistory): string {
  if (history.messages.length === 0) {
    return `
      <section class="empty-state">
        <h2>Empty session</h2>
        <p>This session does not contain any messages yet.</p>
      </section>
    `;
  }

  return `
    ${
      history.first > 0
        ? `<button type="button" id="earlier-messages" class="earlier-messages">Show earlier messages (${history.first} more)</button>`
        : ""
    }
    <section class="chat">
      ${history.messages
        .map((message) => {
          if (message.role === "user") {
            return renderMessage("user", `<p>${escapeHtml(message.content)}</p>`);
          }

          const saved = savedResponse(message, history.name);
          return renderMessage(
            "assistant",
            saved
              ? renderAnswer(saved)
              : `<div class="answer">${formatText(message.content)}</div>`,
          );
        })
        .join("")}
    </section>
  `;
}
