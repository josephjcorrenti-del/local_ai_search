import "./styles.css";

import { loadModel } from "./api";
import { createNavigationController } from "./navigation";
import { createQueryController } from "./query-lifecycle";
import type { ChatTurn } from "./render-chat";
import { createSessionController } from "./sessions";
import { createWorkspaceController } from "./workspaces";
import type {
  AppState,
  QueryMode,
  ResourceSelection,
} from "./types";

const app = document.querySelector<HTMLDivElement>("#app");

if (!app) {
  throw new Error("missing #app");
}

app.innerHTML = `
  <section class="app-shell">
    <header class="top-bar">
      <button id="toggle-navigation" type="button" class="toggle-navigation" aria-expanded="false" aria-controls="navigation">☰ Sessions</button>
      <span class="brand">Local AI Search</span>
    </header>

    <aside id="navigation" class="navigation-panel">
      <p class="brand">Local AI Search</p>
      <section class="navigation-heading">
        <h2>Sessions</h2>
        <button id="new-session" type="button" class="new-session-button" aria-label="New session">+</button>
      </section>
      <p id="selected-session" class="selected-session">No session selected</p>
      <p id="selected-workspace" class="selected-workspace">No workspace selected</p>
      <div id="session-list" class="session-list"></div>
    </aside>

    <main id="conversation" class="conversation">
      <section id="empty-state" class="empty-state">
        <h1>Local AI Search</h1>
        <p>Ask a question. Facts are looked up on the web, and the pages used are listed so you can check them.</p>
      </section>

      <section id="output" class="output" aria-live="polite"></section>
    </main>

    <footer class="composer-shell">
      <form id="query-form" class="query-form">
        <input id="query" class="query-input" name="query" placeholder="Ask a question..." aria-label="Question" autocomplete="off" required />
        <select id="mode" name="mode" aria-label="How to answer">
          <option value="integrated">Web + AI</option>
          <option value="ai_only">AI only</option>
          <option value="web_only">Web results only</option>
        </select>
        <button id="ask" type="submit">Ask</button>
        <button id="stop" type="button" class="stop-button" hidden>Stop</button>
      </form>

      <p class="privacy-note">Answers are written on this computer. Web searches are sent to search services.</p>
    </footer>
  </section>
`;

const form = document.querySelector<HTMLFormElement>("#query-form");
const sessionList = document.querySelector<HTMLElement>("#session-list");
const selectedSession =
  document.querySelector<HTMLElement>("#selected-session");
const selectedWorkspace =
  document.querySelector<HTMLElement>("#selected-workspace");
const newSessionButton =
  document.querySelector<HTMLButtonElement>("#new-session");
const queryInput = document.querySelector<HTMLInputElement>("#query");
const modeSelect = document.querySelector<HTMLSelectElement>("#mode");
const output = document.querySelector<HTMLElement>("#output");
const emptyState = document.querySelector<HTMLElement>("#empty-state");

if (
  !form ||
  !sessionList ||
  !selectedSession ||
  !selectedWorkspace ||
  !newSessionButton ||
  !queryInput ||
  !modeSelect ||
  !output ||
  !emptyState
) {
  throw new Error("missing UI elements");
}

const state: AppState = {
  selection: {
    session: null,
    workspace: null,
  },
  mode: "integrated",
};

const chatTurns: ChatTurn[] = [];
let loadedSessionHtml = "";

const initialParams = new URLSearchParams(window.location.search);
const initialQuery = initialParams.get("query");
const initialMode = initialParams.get("mode");

function setResourceSelection(selection: ResourceSelection): void {
  state.selection = {
    session: selection.session,
    workspace: selection.workspace,
  };

  navigationController.renderSelection(state.selection);
}

const sessionController = createSessionController({
  output,
  emptyState,
  queryInput,
  chatTurns,
  setResourceSelection,
  setLoadedSessionHtml: (html) => {
    loadedSessionHtml = html;
  },
});

const navigationController = createNavigationController({
  sessionList,
  selectedSession,
  selectedWorkspace,
  getResourceSelection: () => state.selection,
  createWorkspace: () => workspaceController.create(),
  openSession: (sessionName, workspaceName) =>
    sessionController.open(sessionName, workspaceName),
  openWorkspace: (workspace) => {
    workspaceController.open(workspace);
  },
});

const workspaceController = createWorkspaceController({
  output,
  emptyState,
  chatTurns,
  setResourceSelection,
  setLoadedSessionHtml: (html) => {
    loadedSessionHtml = html;
  },
  refreshNavigation: navigationController.refresh,
});

const askButton = form.querySelector<HTMLButtonElement>("#ask");
const stopButton = form.querySelector<HTMLButtonElement>("#stop");

const queryController = createQueryController({
  setBusy: (busy) => {
    // In one place, so that Stop is there whatever session is open.
    if (askButton && stopButton) {
      askButton.hidden = busy;
      askButton.disabled = busy;
      stopButton.hidden = !busy;
      stopButton.disabled = false;
    }
  },
  output,
  emptyState,
  queryInput,
  chatTurns,
  state,
  setResourceSelection,
  getLoadedSessionHtml: () => loadedSessionHtml,
  refreshNavigation: navigationController.refresh,
});

const shell = app.querySelector<HTMLElement>(".app-shell");
const navigationToggle =
  app.querySelector<HTMLButtonElement>("#toggle-navigation");

// Only narrow screens show the button; wide ones always show the panel.
function setNavigationOpen(open: boolean): void {
  shell?.classList.toggle("navigation-open", open);
  navigationToggle?.setAttribute("aria-expanded", String(open));
}

navigationToggle?.addEventListener("click", () => {
  setNavigationOpen(!shell?.classList.contains("navigation-open"));
});

sessionList.addEventListener("click", (event) => {
  if (event.target instanceof Element && event.target.closest("button")) {
    setNavigationOpen(false);
  }
});

newSessionButton.addEventListener("click", () => {
  setNavigationOpen(false);
  sessionController.startNew();
});

modeSelect.addEventListener("change", () => {
  state.mode = modeSelect.value as QueryMode;
});

stopButton?.addEventListener("click", async () => {
  stopButton.disabled = true;

  if (!(await queryController.stop())) {
    stopButton.disabled = false;
  }
});

form.addEventListener("submit", async (event) => {
  await queryController.submit(event);
});

if (initialQuery) {
  queryInput.value = initialQuery;
}

if (
  initialMode === "integrated" ||
  initialMode === "ai_only" ||
  initialMode === "web_only"
) {
  state.mode = initialMode;
  modeSelect.value = initialMode;
}

navigationController.renderSelection(state.selection);
void navigationController.refresh();

// The model is loaded before the question is typed. It stays for 30 minutes
// after a request, so a page left open asks again when it is used.
const MODEL_LOAD_AGAIN_MS = 5 * 60 * 1000;
let modelLoadedAt = -Infinity;

function prepareModel(): void {
  if (performance.now() - modelLoadedAt > MODEL_LOAD_AGAIN_MS) {
    modelLoadedAt = performance.now();
    // An extra: a question loads the model itself.
    loadModel().catch(() => undefined);
  }
}

prepareModel();
queryInput.addEventListener("focus", prepareModel);
queryInput.addEventListener("input", prepareModel);