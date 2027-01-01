import { ApiError, cancelQuery, loadProgress, runQuery } from "./api";
import { newQueryId, progressText } from "./progress";
import {
  renderError,
  renderLoading,
  renderStopped,
} from "./render-app";
import {
  renderChat,
  type ChatTurn,
} from "./render-chat";
import { renderSearch } from "./render-search";
import { renderDraft } from "./render-utils";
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
  /** False when the server could not be asked to stop. */
  stop(): Promise<boolean>;
}

const DRAFT_PAUSE_MS = 150;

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
  let runningId: string | null = null;

  function showDraft(draft: string): void {
    const element = output.querySelector<HTMLElement>(".draft");
    const scroller = output.parentElement;

    if (!element || !scroller) {
      return;
    }

    // Goes along with the text, unless the person has scrolled up.
    const atEnd =
      scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80;
    element.hidden = !draft;
    element.innerHTML = draft ? renderDraft(draft) : "";

    if (atEnd) {
      scroller.scrollTop = scroller.scrollHeight;
    }
  }

  /** Keeps the stage and the seconds up to date until the answer is there. */
  async function showProgress(queryId: string): Promise<void> {
    const started = Date.now();
    const show = (selector: string, text: string): void => {
      const element = output.querySelector(selector);

      if (element && element.textContent !== text) {
        element.textContent = text;
      }
    };
    const timer = window.setInterval(() => {
      if (runningId !== queryId) {
        window.clearInterval(timer);
        return;
      }

      show(".loading-time", `${Math.round((Date.now() - started) / 1000)} s`);
    }, 1000);

    let stage: string | null = null;
    let draft = "";

    while (runningId === queryId) {
      try {
        const progress = await loadProgress(queryId, stage, draft.length);

        if (runningId !== queryId || progress.stage === "done") {
          return;
        }

        stage = progress.stage;
        show(".loading-stage", progressText(progress));

        if (progress.draft !== draft) {
          draft = progress.draft;
          showDraft(draft);
          // A few times a second is as smooth as it needs to be.
          await new Promise((resolve) => window.setTimeout(resolve, DRAFT_PAUSE_MS));
        }
      } catch {
        // Progress is an extra: the answer comes without it.
        return;
      }
    }
  }

  async function stop(): Promise<boolean> {
    if (!runningId) {
      return false;
    }

    try {
      // The question itself then ends, as stopped or just answered.
      return (await cancelQuery(runningId)).stopping;
    } catch {
      return false;
    }
  }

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
    const queryId = newQueryId();
    runningId = queryId;
    void showProgress(queryId);

    try {
      const response = await runQuery(
        query,
        mode,
        session,
        workspace,
        queryId,
      );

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
        const stopped = error instanceof ApiError && error.type === "cancelled";

        // The conversation and the typed question stay.
        output.innerHTML = `${before}${
          stopped
            ? renderStopped()
            : renderError(error instanceof Error ? error.message : "Unknown error")
        }`;
        output.lastElementChild?.scrollIntoView({ block: "end" });

        if (stopped) {
          queryInput.focus();
        }
      }
    } finally {
      busy = false;
      runningId = null;
      setBusy(false);
    }
  }

  return {
    submit,
    stop,
  };
}
