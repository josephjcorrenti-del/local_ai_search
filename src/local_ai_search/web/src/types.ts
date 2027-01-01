export type QueryMode = "integrated" | "ai_only" | "web_only";

export type ResourceSelection = {
  session: string | null;
  workspace: string | null;
};

export type AppState = {
  selection: ResourceSelection;
  mode: QueryMode;
};

export type SessionNode = {
  name: string;
};

export type FileNode = {
  path: string;
};

export type WorkspaceNode = {
  name: string;
  sessions: SessionNode[];
  files: FileNode[];
};

export type NavigationTree = {
  sessions: SessionNode[];
  workspaces: WorkspaceNode[];
};

export type EvidenceResult = {
  rank: number;
  title: string;
  snippet: string;
  url?: string;
  published?: string;
  source_type?: string;
  provider?: string;
  path?: string;
  workspace?: string;
  session?: string;
};

/** A free picture from Wikimedia, with what its license asks to be shown. */
export type Picture = {
  title: string;
  image: string;
  page: string;
  file: string;
  maker?: string;
  license?: string;
  width?: number;
  height?: number;
};

export type Evidence = {
  retrieval_version?: number;
  artifact_type?: string;
  provider?: string;
  query?: string;
  fetched_at?: string;
  session?: string;
  workspace?: string;
  root?: string;
  results?: EvidenceResult[];
  pictures?: Picture[];
};

export type EvidenceAccounting = {
  available_count: number;
  evidence_count: number;
  displayed_count: number;
};

export type IntentInfo = {
  route: string;
  reason: string;
};

export type RetrievalInfo = {
  status: string;
  reason: string | null;
  web_status?: string | null;
  searched_for?: string | null;
  // A follow-up, completed from the conversation.
  understood_as?: string | null;
  source?: string | null;
  provider?: string | null;
  coverage?: string | null;
  fetched_at?: string | null;
  warnings?: string[];
};

export type QueryResponse = {
  ok: boolean;
  mode: QueryMode;
  query: string;
  session: string;
  workspace: string | null;
  answer: string | null;
  evidence: Evidence | null;
  accounting: EvidenceAccounting | null;
  intent: IntentInfo | null;
  retrieval: RetrievalInfo | null;
  elapsed_ms: number;
  error: { type: string; message: string } | null;
};

export type QueryProgress = {
  // followup, search, answer or done; null before the first one.
  stage: string | null;
  sources: number;
  // What the model has written so far, before it is checked.
  draft: string;
};

export type SessionMessage = {
  role: "user" | "assistant" | "system";
  content: string;
  timestamp_utc?: string;
  // Saved since 2026-12-28; older answers have none.
  details?: {
    sources: EvidenceResult[];
    pictures?: Picture[];
    route?: string;
    understood_as?: string;
    web?: {
      status?: string;
      fetched_at?: string;
      searched_for?: string;
      warnings?: string[];
    };
  };
};

export type SessionHistory = {
  name: string;
  messages: SessionMessage[];
  // Index of the first message here, and the number in the whole session.
  first: number;
  total: number;
};