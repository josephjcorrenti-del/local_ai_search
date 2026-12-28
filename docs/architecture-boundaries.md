# GUI / API Boundary

## Purpose

The GUI is a consumer of the local API.

The API is the stable integration boundary between frontend clients and existing Python behavior.

## User-facing routes

```text
/search    the browser GUI (static files from web/dist)
/          redirects to /search/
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
GET  /api/v1/sessions/{session_name}   (last 100 messages; ?before=N for earlier)
POST /api/v1/query
```

`GET /api/v1/` also returns an older minimal HTML query page.

## Middleware responsibilities

"Middleware" here means the backend behind the API (`local_ai_search.api`
and the packages it calls), not only the HTTP middleware hook in
`api/middleware.py`, which logs each request with an id and its time.

The middleware owns:

* canonical defaults: an omitted `mode` is `integrated`, an omitted
  `session` is `local_ai`'s default session, and omitted `limit` and
  `max_chars` use the configured evidence limits
* validation: request schemas validate every request, whatever the
  frontend has already checked
* resource rules: `local_ai` creates workspaces and validates workspace
  and session names (no path separators, `..`, leading `.`, or control
  characters; spaces are allowed). The API returns its errors as HTTP 400
  (`invalid_workspace`, `invalid_session`) or 409 (`workspace_conflict`)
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

Prompt construction is assigned to `local_ai` (2026-12-21 Package
responsibility split), but the code lives in `local_ai_search`
(`prompt_builder.py`, `source_conflicts.py`, `source_dates.py`,
`answer_tidy.py`). Whether to move it is an open question in that decision.

The frontend owns presentation only.

The frontend must not perform retrieval, construct prompts, or bypass API contracts.

## Frontend

Current frontend, in `src/local_ai_search/web`:

```text
TypeScript
Vite
Static assets
```

Built assets (`web/dist`) are committed and included in the Python
package, so `local-ai-search serve` works on a machine without Node.

After changing the frontend, rebuild and commit `web/dist` with the
source change:

```bash
cd src/local_ai_search/web
npm install      # first time only
npm run check
npm test
npm run build
git add -A dist
```

`test_web_dist.py` fails if `web/dist` is missing or `index.html` points to
assets that do not exist.

## Network access

`local-ai-search serve` listens on `127.0.0.1:8765` by default, so only
this machine can use it. The API has no login.

To reach it from another machine on a trusted network:

```bash
local-ai-search serve --host 0.0.0.0 --port 8765
```

or set `[api] host` and `port` in `config.ini`. `serve` prints a warning
whenever the host is not a loopback address.

## Principles

* CLI remains first-class
* API before GUI
* frontend is replaceable
* logs are the source of truth
* no hidden retrieval
* no hidden prompt injection
