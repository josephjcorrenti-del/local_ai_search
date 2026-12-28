import { runQuery } from "./api";
import {
  renderError,
  renderLoading,
} from "./render-app";
import {
  renderChat,
  type ChatTurn,
} from "./render-chat";
import { renderSearch } from "./render-search";
import type {
  AppState,
  ResourceSelection,
} from "./types";

export interface QueryControllerOptions {
  output: HTMLElement;
  emptyState: HTMLElement;
  queryInput: HTMLInputElement;
  chatTurns: ChatTurn[];
  state: AppState;
  setBusy: (busy: boolean) => void;
  setResourceSelection: (selection: ResourceSelection) => void;
  getLoadedSessionHtml: () => string;
  refreshNavigation: () => Promise<void>;
}

export interface QueryController {
  submit(event: SubmitEvent): Promise<void>;
}

export function createQueryController(
  options: QueryControllerOptions,
): QueryController {
  const {
    output,
    emptyState,
    queryInput,
    chatTurns,
    state,
    setBusy,
    setResourceSelection,
    getLoadedSessionHtml,
    refreshNavigation,
  } = options;
  let busy = false;

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();

    const session = state.selection.session;
    const workspace = state.selection.workspace;
    const query = queryInput.value.trim();
    const mode = state.mode;

    if (!query || busy) {
      return;
    }

    const conversation = (): string =>
      `${getLoadedSessionHtml()}${renderChat(chatTurns)}`;
    const before = mode === "web_only" ? "" : conversation();

    busy = true;
    setBusy(true);
    emptyState.hidden = true;
    output.innerHTML = `${before}${renderLoading(query)}`;
    output.lastElementChild?.scrollIntoView({ block: "end" });

    // The person may open another session while this one is answered.
    const pending = output.lastElementChild;

    try {
      const response = await runQuery(query, mode, session, workspace);

      if (!pending?.isConnected) {
        await refreshNavigation();
        return;
      }

      setResourceSelection({
        session: response.session,
        workspace: response.workspace,
      });
      queryInput.value = "";

      if (response.mode === "web_only") {
        output.innerHTML = renderSearch(response);
        return;
      }

      chatTurns.push({ query, response });
      output.innerHTML = conversation();

      // The start of the new answer, not the end of its sources.
      const turns = output.querySelectorAll(".chat-turn");
      turns[turns.length - 1]?.scrollIntoView({ block: "start" });

      await refreshNavigation();
    } catch (error) {
      if (pending?.isConnected) {
        // The conversation and the typed question stay.
        output.innerHTML = `${before}${renderError(
          error instanceof Error ? error.message : "Unknown error",
        )}`;
        output.lastElementChild?.scrollIntoView({ block: "end" });
      }
    } finally {
      busy = false;
      setBusy(false);
    }
  }

  return {
    submit,
  };
}
