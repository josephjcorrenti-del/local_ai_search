import { loadSession } from "./api";
import { renderError } from "./render-app";
import {
  renderChat,
  renderSessionHistory,
  type ChatTurn,
} from "./render-chat";
import type { ResourceSelection, SessionHistory } from "./types";

export interface SessionControllerOptions {
  output: HTMLElement;
  emptyState: HTMLElement;
  queryInput: HTMLInputElement;
  chatTurns: ChatTurn[];
  setResourceSelection: (selection: ResourceSelection) => void;
  setLoadedSessionHtml: (html: string) => void;
}

export interface SessionController {
  startNew(): void;
  open(
    sessionName: string,
    workspaceName: string | null,
  ): Promise<void>;
}

export function createSessionController(
  options: SessionControllerOptions,
): SessionController {
  const {
    output,
    emptyState,
    queryInput,
    chatTurns,
    setResourceSelection,
    setLoadedSessionHtml,
  } = options;

  function startNew(): void {
    const name = window.prompt("New session name:");
    const sessionName = name?.trim();

    if (!sessionName) {
      return;
    }

    opened += 1;
    setResourceSelection({
      session: sessionName,
      workspace: null,
    });

    chatTurns.length = 0;
    setLoadedSessionHtml("");
    output.innerHTML = "";
    emptyState.hidden = false;
    queryInput.value = "";
    queryInput.focus();
  }

  // Another session may be opened while one is still loading.
  let opened = 0;

  async function open(
    sessionName: string,
    workspaceName: string | null,
  ): Promise<void> {
    const request = ++opened;

    setResourceSelection({
      session: sessionName,
      workspace: workspaceName,
    });

    chatTurns.length = 0;
    setLoadedSessionHtml("");
    output.innerHTML = "";
    emptyState.hidden = true;
    queryInput.value = "";

    try {
      const history = await loadSession(sessionName);

      if (request !== opened) {
        return;
      }

      show(history, request);
      output.lastElementChild?.scrollIntoView({ block: "end" });
    } catch (error) {
      if (request === opened) {
        output.innerHTML = renderError(
          error instanceof Error ? error.message : "Unable to load session",
        );
      }
    }
  }

  function show(history: SessionHistory, request: number): void {
    const html = renderSessionHistory(history);

    // Questions asked since the session was opened stay below the history.
    setLoadedSessionHtml(html);
    output.innerHTML = `${html}${renderChat(chatTurns)}`;
    earlierPage = { history, request };
  }

  let earlierPage: { history: SessionHistory; request: number } | null = null;

  // On the output, since each new answer draws the button again.
  output.addEventListener("click", async (event) => {
    const button =
      event.target instanceof Element
        ? event.target.closest<HTMLButtonElement>("#earlier-messages")
        : null;

    if (!button || !earlierPage) {
      return;
    }

    const { history, request } = earlierPage;
    button.disabled = true;

    try {
      const earlier = await loadSession(history.name, history.first);

      // Drawing now would remove the question being answered.
      if (request !== opened || !button.isConnected || output.querySelector(".loading")) {
        button.disabled = false;
        return;
      }

      const scroller = output.closest<HTMLElement>(".conversation");
      const fromEnd = scroller ? scroller.scrollHeight - scroller.scrollTop : 0;

      show(
        {
          ...history,
          first: earlier.first,
          messages: [...earlier.messages, ...history.messages],
        },
        request,
      );

      if (scroller) {
        scroller.scrollTop = scroller.scrollHeight - fromEnd;
      }
    } catch {
      button.disabled = false;
      button.textContent = "Could not load earlier messages. Try again";
    }
  });

  return {
    startNew,
    open,
  };
}