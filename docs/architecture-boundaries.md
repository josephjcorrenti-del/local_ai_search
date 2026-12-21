# GUI / API Boundary

## Purpose

The GUI is a consumer of the local API.

The API is the stable integration boundary between frontend clients and existing Python behavior.

## User-facing routes

```text
/search
```

Future:

```text
/settings
/status
/artifacts
/logs
```

## API routes

```text
GET  /api/v1/status
GET  /api/v1/config
GET  /api/v1/navigation
POST /api/v1/workspaces
GET  /api/v1/sessions/{session_name}
POST /api/v1/query
```

## Middleware responsibilities

The API middleware owns:

* canonical defaults (evidence limits, character limits, default mode, default session)
* validation, including any validation the frontend also performs
* resource rules (session and workspace creation, selection, and name normalization)
* stable API contracts

See the 2026-07-15 and 2026-07-22 entries in `decisions.md`.

The middleware must provide identical behavior for:

* CLI
* browser frontend
* future desktop clients
* future native clients

No client should need to reproduce undocumented middleware behavior.

## Ownership

`local_ai` owns:

* model interaction
* prompt construction
* shell UX
* sessions
* workspaces

`local_search` owns:

* retrieval
* indexing
* search providers
* evidence generation

`local_ai_search` owns:

* orchestration
* API
* frontend hosting
* integration contracts

The frontend owns presentation only.

The frontend must not perform retrieval, construct prompts, or bypass API contracts.

## Frontend

Current frontend:

```text
TypeScript
Vite
Static assets
```

Built assets are committed so:

```bash
local-ai-search serve
```

works without requiring a frontend build step.

## Principles

* CLI remains first-class
* API before GUI
* frontend is replaceable
* logs are the source of truth
* no hidden retrieval
* no hidden prompt injection
