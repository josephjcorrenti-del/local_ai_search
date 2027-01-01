import type {
  NavigationTree,
  QueryMode,
  QueryProgress,
  QueryResponse,
  SessionHistory,
  WorkspaceNode,
} from "./types";

type ApiErrorBody = {
  ok: false;
  error: {
    type: string;
    message: string;
  };
};

type WorkspaceCreateResponse = {
  ok: true;
  workspace: WorkspaceNode;
};

function isApiErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const candidate = value as {
    ok?: unknown;
    error?: {
      type?: unknown;
      message?: unknown;
    };
  };

  return (
    candidate.ok === false &&
    typeof candidate.error === "object" &&
    candidate.error !== null &&
    typeof candidate.error.type === "string" &&
    typeof candidate.error.message === "string"
  );
}

/** An error the server explained; ``type`` is for code, the message for people. */
export class ApiError extends Error {
  readonly type: string;

  constructor(type: string, message: string) {
    super(message);
    this.type = type;
  }
}

async function requestJson<T>(
  url: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(url, options);

  let data: unknown;

  try {
    data = await response.json();
  } catch {
    throw new Error(
      response.ok
        ? "The server returned an invalid response."
        : `Request failed with status ${response.status}.`,
    );
  }

  if (!response.ok) {
    if (isApiErrorBody(data)) {
      throw new ApiError(data.error.type, data.error.message);
    }

    throw new Error(`Request failed with status ${response.status}.`);
  }

  return data as T;
}

export function loadNavigation(): Promise<NavigationTree> {
  return requestJson<NavigationTree>("/api/v1/navigation");
}

/** Has the server load the chat model; it answers before that is done. */
export function loadModel(): Promise<unknown> {
  return requestJson("/api/v1/model/load", { method: "POST" });
}

export function runQuery(
  query: string,
  mode: QueryMode,
  session: string | null,
  workspace: string | null,
  queryId: string,
): Promise<QueryResponse> {
  return requestJson<QueryResponse>("/api/v1/query", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      query,
      mode,
      session: session || null,
      workspace: workspace || null,
      query_id: queryId,
    }),
  });
}

/**
 * Answered as soon as the question is no longer at the stage ``after``, or has
 * more than ``drafted`` characters of its answer.
 */
export function loadProgress(
  queryId: string,
  after: string | null,
  drafted: number,
): Promise<QueryProgress> {
  return requestJson<QueryProgress>(
    `/api/v1/queries/${queryId}?drafted=${drafted}${after ? `&after=${after}` : ""}`,
  );
}

export function cancelQuery(queryId: string): Promise<{ stopping: boolean }> {
  return requestJson(`/api/v1/queries/${queryId}/cancel`, { method: "POST" });
}

export function loadSession(
  name: string,
  before?: number,
): Promise<SessionHistory> {
  const page = before === undefined ? "" : `?before=${before}`;

  return requestJson<SessionHistory>(
    `/api/v1/sessions/${encodeURIComponent(name)}${page}`,
  );
}

export async function createWorkspace(
  name: string,
): Promise<WorkspaceNode> {
  const response = await requestJson<WorkspaceCreateResponse>(
    "/api/v1/workspaces",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ name }),
    },
  );

  return response.workspace;
}