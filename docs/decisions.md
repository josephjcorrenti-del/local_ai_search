# local_ai_search Decisions

## 2026-07-26 - Documentation roles

Project documentation has three distinct planning roles:

- Decisions answer: “Why have we chosen this direction?”
- Numbered phases answer: “What are we intentionally working on now?”
- TBP / Later answers: “What should we remember even if it is not the right time?”

TBP is intentionally informal.

It is a capture area for:

- ideas discovered while coding
- questions that need later investigation
- possible defects
- usability observations
- work that was previously planned but has been deprioritized
- tasks that may return to an active phase as the project evolves

TBP items do not need the same structure or polish as active phase tasks.

Ideas may move:

- from TBP into an active phase
- from an active phase back into TBP
- between phases as architecture and priorities change
- out of the plan when they are no longer relevant

TBP should not be removed merely because it is unstructured or because its items are not currently scheduled.

When a TBP item becomes active work, it should be reviewed and rewritten as needed before or during promotion into a numbered phase.

## 2026-06-04 - Project name and purpose

`local_ai_search` is a new integration project that combines `local_ai` and `local_search` into an explicit AI + search workflow.

It is not phase 2 of either existing project.

`local_ai` remains responsible for AI orchestration, shell UX, profiles, workspaces, prompt construction, and model interaction.

`local_search` remains responsible for indexing, retrieval, search providers, artifact persistence, artifact cleanup, and evidence shaping.

`local_ai_search` owns the integration boundary between the two.

## 2026-07-22 - Domain ownership

Each functional domain has one canonical owner.

Other components may expose or consume that functionality, but they do not
reimplement its rules.

This keeps behavior consistent, reduces duplication, and allows multiple
clients to share the same implementation.

## 2026-06-04 - Command name

The command will be:

```bash
local-ai-search
```

This keeps naming consistent with:

```bash
local-ai
local-search
```

## 2026-06-04 - Repository

`local_ai_search` will be a new repository.

Reason:

* the integration layer is a new project
* neither `local_ai` nor `local_search` should absorb the other
* both existing tools must remain independently useful
* the combined workflow should be explicit and inspectable

## 2026-06-04 - Search provider configuration

> Superseded by 2026-06-08 Config ownership: the setting is now `provider` under `[search]`.

Search provider configuration should look like:

```ini
search_provider = local_search

# Supported:
# - local_search
# - duckduckgo
```

DuckDuckGo remains supported but is not the default.

The default search provider should be `local_search`.

## 2026-06-04 - Integration boundary

The first integration boundary should use versioned JSON evidence packages.

`local_search` produces evidence.

`local_ai_search` validates, bounds, logs, and passes evidence to `local_ai`.

Direct Python imports are not the first boundary.

Subprocess and JSON contracts are preferred first because they preserve project independence and make behavior inspectable.

> Superseded by 2026-12-21 In-process adapter boundary. Versioned evidence contracts remain.

## 2026-06-04 - Runtime data

Runtime data should live under:

```text
~/local_ai_search/data/local_ai_search/
```

Logs should live under:

```text
~/local_ai_search/data/local_ai_search/logs/run.log
```

This mirrors the layout used by `local_ai` and `local_search`.

> Superseded by 2026-06-15 Monorepo runtime layout: logs now live under `data/logs/<package>/run.log`.

## 2026-06-04 - Ecosystem status and doctor


local_ai_search status and doctor should default to checking the full AI/search ecosystem.

That means:
- local_ai_search
- local_ai
- local_search

A `--self` flag may limit checks to local_ai_search only.

Reason:
local_ai_search exists to integrate AI and search. A healthy integration project is not useful if the underlying AI or search commands are unavailable.


## 2026-06-04 - No hidden retrieval

> Update 2026-12-28: integrated questions search the web without being asked
> (see Questions answered without a search for the exceptions). Retrieval is
> still not hidden: the CLI and the web UI list the sources, and
> `local-ai-search trace` shows each search.

`local_ai_search` must not perform hidden background retrieval.

Search must be explicit.

Evidence loading must be explicit.

Prompt construction must use bounded evidence windows.

Logs remain the source of truth.


## 2026-06-06 - CLI output colors

`local_ai_search` uses the same no-dependency CLI color pattern as `local_search`.

Human CLI output may be colored unless `NO_COLOR` is set.

Structured logs must never contain ANSI color codes.

## 2026-06-06 - Evidence flow and default command shape

The user-facing command shape should match the existing `local-search` and `local-ai` CLIs:

```bash
local-search "secure web browsers"
local-ai "when should i move out of my parents house?"
local-ai-search "how many legs do a cat have?"
local-ai-search "how many legs do a cat have?" --web-only
local-ai-search "how many legs do a cat have?" --ai-only
```

## 2026-06-08 - Config ownership
 2026-10-23 - updated for SearXNG removal 

Configuration should have one user-facing config file with separate ownership sections.

Target shape:

```ini
[search]
provider = local_search
# fallback provider role: undecided (see todo "decide DuckDuckGo/fallback role")

[ai]
chat_model = qwen2.5-coder:3b
summary_model = phi3:mini
ollama_base_url = http://127.0.0.1:11434

[integration]
default_mode = integrated
evidence_limit = 5
evidence_max_chars = 4000
evidence_cache_max_age_seconds = 86400
```

Decision:

There should be one user-facing config file, but each domain keeps its own config ownership.

Ownership:

* `[search]` is owned by search behavior
* `[ai]` is owned by AI behavior
* `[integration]` is owned by orchestration behavior

The code may continue to use separate `config.py` modules for:

* `local_ai`
* `local_search`
* `local_ai_search`

Shared settings must not be duplicated ambiguously.

When commands are run through `local-ai-search`, the resolved top-level configuration should be treated as canonical for integrated behavior.

---

## 2026-06-08 - Shell ownership

Decision:

`local_ai` owns shell implementation.

`local_ai_search` should not implement a second shell.

If `local-ai-search --shell` is implemented, it should be a delegating entry point to:

```bash
local-ai --shell
```

Future search-aware shell behavior should extend the existing `local_ai` shell or use an explicit integration mode rather than duplicating shell UX in `local_ai_search`.

---

## 2026-06-08 - Subprocess vs import boundary

> Superseded by 2026-12-21 In-process adapter boundary.

Decision:

Keep subprocess as the first-class integration boundary for now.

Direct Python imports are deferred until:

* user-facing behavior is stable
* config ownership is stable
* repository ownership is stable

Subprocess calls should be wrapped in adapter/helper functions so the implementation can later switch from subprocess to direct imports without changing CLI behavior.

Subprocess boundaries must respect config ownership.

Shared settings should come from the canonical user-facing configuration and be passed explicitly through adapters wherever possible.

---

## 2026-06-08 - Repository ownership model

Decision:

Move toward a monorepo with separate packages and separate command surfaces.

Target source layout:

```text
src/
  local_ai/
  local_search/
  local_ai_search/
```

Commands should remain:

```text
local-ai
local-search
local-ai-search
```

Do not fully merge packages.

Do not remove the `local-ai` or `local-search` command surfaces.

During initial consolidation:

* keep `paths.py` separate
* keep `logging.py` separate
* keep runtime data roots separate
* keep run logs separate

Runtime data migration should be explicit, tested, and deferred until after code consolidation.

```text
~/local_ai_search/data/
  local_ai/
  local_search/
  local_ai_search/
```

Runtime data migration should be:

* explicit
* tested
* deferred until after code consolidation

---

## 2026-06-08 - Effort to combine projects

Evaluation:

Combining `local_ai`, `local_search`, and `local_ai_search` into one monorepo is reasonable if packages remain separate.

A full package merge is not recommended at this time.

Estimated effort:

Medium.

Expected work:

* move packages into one repository
* preserve package names
* preserve command names
* merge pyproject entry points
* merge test commands
* update CI
* keep imports stable
* keep runtime data stable

Primary risks:

* packaging conflicts
* test path assumptions
* duplicate dependency declarations
* console script conflicts
* CI changes
* accidental runtime data migration

Decision:

Monorepo consolidation is the preferred long-term repository direction.

Actual migration should be deferred until the first integrated query behavior is implemented and tested.

## 2026-06-15 - Monorepo runtime layout

Target runtime layout:

```text
data/
  local_ai/
  local_search/
  local_ai_search/

  logs/
    local_ai/
      run.log
    local_search/
      run.log
    local_ai_search/
      run.log
```

## 2026-06-18 - Test ownership

Tests remain package-local.

src/local_ai/test
src/local_search/test
src/local_ai_search/test

Reason:

* preserves package boundaries
* preserves ownership
* keeps behavior inspectable

The monorepo uses a shared test runner and shared CI workflow,
but test organization remains package-specific.

## 2026-06-18 - Phase 2.2 GUI/API direction

The first GUI should use a solid local API middle layer.

The frontend should be intentionally simple and replaceable.

`local_ai_search` should expose existing Python behavior through a local-only API,
then place a minimal web UI on top of that API.

Reason:

* keeps CLI first-class
* avoids frontend lock-in
* makes future desktop/web/mobile UI possible
* preserves inspectable backend behavior

## 2026-06-19 - API contract

The local API is the middle layer between frontend clients and existing Python behavior.

The API is versioned under `/api/v1`.

The API must bind to localhost by default.

> Resolved: `serve` bound `0.0.0.0` until 2026-12-21. It now listens on
> `127.0.0.1`; `[api] host` or `--host` changes that, with a warning.

The frontend is replaceable and should only depend on the API contract.

The CLI remains first-class and must not depend on the GUI.

Query modes are explicit:

- integrated
- ai_only
- web_only

Responses use a stable JSON envelope:

- ok
- mode
- query
- session
- workspace
- answer
- evidence
- accounting
- elapsed_ms
- error
- intent
- retrieval

## 2026-06-22 - GUI/API boundary

Decision:

The GUI is a consumer of the local API.

The API is the stable integration boundary.

The frontend owns presentation only and must not perform retrieval, evidence generation, or prompt construction.

Reason:

* keeps CLI first-class
* avoids frontend lock-in
* preserves inspectable behavior
* enables future clients

## 2026-06-29 - Session ownership

`local_ai` owns session storage.

`local_ai_search` does not implement a separate session system. It reuses the existing `local_ai` session APIs and storage so the same conversation can continue across CLI, shell, API, and web UI.

Both `local_ai` and `local_ai_search` can have complete conversations using the same session.

The difference is capability: `local_ai_search` can augment a session-backed conversation with retrieved evidence or web search when needed, while `local_ai` answers from the model/session context alone.

## 2026-06-30 - Resource selection rule

If a flag points to an existing resource, `local_ai_search` should reuse the owning system rather than duplicate storage or parsing.

Examples:

- `--session` selects an existing `local_ai` session.
- `--workspace` selects an existing `local_ai` workspace.

However, existing resources are not automatically sufficient evidence.

When an answer depends on facts that may have changed, `local_ai_search` should consider the age and relevance of local evidence before relying on it. Older local evidence may be useful as context, but the prompt_builder should be able to seek newer or more relevant evidence when freshness matters.

## 2026-07-15 - Frontend responsibility boundary

The frontend owns browser presentation and interaction state.

The frontend may:

- render navigation and content
- track the currently selected resource
- collect user input
- display loading and errors
- call versioned API endpoints

The frontend must not:

- perform retrieval
- construct evidence
- construct AI prompts
- own session or workspace persistence
- define canonical resource-validity rules
- duplicate backend configuration defaults

The API must validate all request context independently of the frontend.

## 2026-07-15 - Frontend state model

Session, workspace, and future file selection should use one explicit resource-selection model.

DOM inputs may mirror selection for form submission, but they are not the source of truth.

Reason:

- prevents contradictory session/workspace state
- centralizes selection transitions
- prepares for filesystem navigation
- keeps rendering contexts independent from resource behavior

## 2026-07-15 - Frontend module ownership

> Update 2026-12-28: still plain TypeScript. `trust.ts` holds what the reader is
> told about sources; `render-*.ts` make the HTML. The files are named
> `sessions.ts`, `workspaces.ts` and `query-lifecycle.ts`.

The frontend remains plain TypeScript without a framework.

Target responsibilities:

- app.ts: composition and startup
- navigation.ts: navigation rendering and navigation events
- session.ts: session-specific presentation and transitions
- workspace.ts: workspace-specific presentation and transitions
- query.ts: query form lifecycle
- api.ts: HTTP boundary only

Modules should remain small and behavior-preserving.
A framework or state library requires a separate decision.

## 2026-07-15 - Middleware owns canonical defaults

Frontend requests should omit configurable values unless the user explicitly overrides them.

Defaults such as evidence limits, character limits, default mode, and default session are resolved by backend configuration.

The API may expose optional override fields for advanced clients.

## 2026-07-15 - Resource creation and selection rules

The owning backend defines canonical session and workspace creation behavior.

The frontend may prompt for names and present choices, but it must use API behavior rather than invent persistence semantics.

All frontend-only validation must also be validated by the API.

## 2026-07-22 - Resource identifier normalization

The owning backend is responsible for canonical normalization of resource
identifiers before validation.

Examples include trimming session names and applying configured default
resource names.

## 2026-07-16 - API logging and diagnostics

> Built 2026-12-28 in `api/middleware.py`: one done or error event per request
> with id, method, path, status and time. There is no start event, and errors
> do not carry the id yet.

The API should reuse the existing structured NDJSON logging infrastructure.

API requests should follow the existing start, done, and error event pattern
and include a request or run identifier, route, method, outcome, status code,
and elapsed time.

Client-facing errors must remain stable and safe. Internal exception details,
tracebacks, and diagnostic context belong in structured logs rather than API
responses.

Request logging must be bounded and must not blindly record raw request bodies,
evidence packages, file contents, secrets, or other large or sensitive values.

A request identifier may later be included in structured API errors so a client
failure can be matched to backend logs.

## 2026-07-16 - Client-independent API behavior

The versioned local API must provide complete client-independent behavior.

Any rule required for a valid query or resource operation must be defined and
enforced by the API middleware rather than existing only in frontend code.

Browser, native, desktop, command-line, and future clients may present different
interaction flows, but clients using the API must receive consistent:

- request validation
- configured defaults
- session and workspace rules
- resource operation semantics
- orchestration behavior
- HTTP status behavior
- structured errors

A client must not need to inspect or reproduce the TypeScript frontend to use
the API correctly.

The CLI may continue to call shared Python behavior directly, but its observable
domain behavior should remain aligned with the API.

Reason:

- keeps the frontend replaceable
- supports future native clients
- prevents conflicting client implementations
- keeps canonical behavior in one inspectable layer

2026-07-16 - The owning backend defines explicit resource creation semantics.

Clients request creation.

Clients do not create resources locally.

## 2026-07-22 - Session lifecycle ownership

`local_ai` owns the complete session lifecycle.

This includes:

- session creation
- session persistence
- session normalization
- session validation
- session repair
- session migration

`local_ai_search` exposes session operations through its API but does not
implement an independent session model or validation rules.

Reason:

Keeping one implementation ensures identical behavior across the CLI,
shell, API, and future clients.

## 2026-07-22 - User experience philosophy

The system should avoid hard failures whenever behavior can be made
deterministic and safe.

When user intent is clear, the backend should prefer completing the
requested operation over rejecting it.

Validation should reject only operations that are unsafe,
ambiguous, or cannot be persisted correctly.

## 2026-08-17 - Context priority and authority

> Update 2026-12-29: in the prompt for follow-ups since then; see "Follow-ups
> are completed from the conversation".

Context priority determines what fits in the prompt. Authority determines what wins when sources conflict.

| Source                | Purpose                                        |
| --------------------- | ---------------------------------------------- |
| Current message       | Immediate intent and corrections               |
| Active decisions      | Project rules and constraints                  |
| Recent session turns  | Conversational continuity                      |
| Session files         | Files associated with the conversation         |
| Workspace files       | Broader project context                        |
| Retrieved local files | Current filesystem and implementation evidence |
| Web evidence          | Current external information                   |
| Older session summary | Compressed conversation history                |
| Old raw output        | Detail retrieved only when relevant            |

The current message is always preserved. A new user correction overrides older conversation and summaries.

Authority depends on the question:

* Active decisions govern project rules.
* Current code and runtime observations govern implementation state.
* Session history governs conversational intent.
* Session files normally take priority over general workspace files.
* Authoritative web evidence governs changing external facts.
* Web evidence does not override project decisions.

Priority does not guarantee inclusion. Context must be relevant to the resolved question.

Recent conversation should remain verbatim when practical. Older or oversized content may be summarized, but the original session content and files must remain retrievable.

Retrieved evidence keeps its own configured budget. Session history, session files, workspace files, and web evidence require separate budgets. Context must be measured by size or tokens—not only message count—and must reserve room for the current question and answer.

The policy may become machine-readable when the context composer is implemented. Its storage format is not decided yet.

## 2026-11-18 - External search provider contract

`local_search` owns the external search provider contract because it owns
retrieval, search providers, artifact persistence, and evidence shaping.

External providers must normalize their responses into:

- `SearchProviderResult`
- `SearchProviderResponse`
- the provider-neutral `SearchProviderOutcome` states

Supported outcomes are:

- `results`
- `zero_results`
- `rate_limited`
- `quota_exhausted`
- `provider_failure`
- `unavailable`

Expected provider conditions are represented as response outcomes rather than
being exposed as provider-specific exceptions.

The contract records what happened. It does not decide retry, fallback,
cooldown, circuit-breaker, persistence, or user-facing behavior. Those are
separate deterministic retrieval-policy responsibilities.

Successful results require validated HTTP or HTTPS URLs. Failure outcomes
require diagnostic details. Optional quota, quota-reset, and retry metadata
may be supplied when the provider exposes them.

Provider-specific payloads and relevance scores must not cross the common
provider boundary. Provider results will later be converted into the existing
web artifact contract before being exposed to `local_ai_search`.

## 2026-12-21 - In-process adapter boundary

> Status 2026-12-28: not followed yet. Eight modules import `local_ai` or
> `local_search` directly, among them `answer_record.py`, added that day.

Inside the monorepo, `local_ai_search` may call `local_ai` and `local_search`
in-process instead of through subprocesses.

Cross-package calls must go through `local_ai_search/adapters/`. Other modules
must not import `local_ai` or `local_search` internals directly.

Versioned evidence contracts remain the data boundary. Subprocess execution
remains available where process isolation is useful.

Reason:

* the monorepo removed the packaging reasons for subprocess-only calls
* adapters keep the boundary in one inspectable place
* direct imports scattered across modules are already the current state and
  are tracked for cleanup in Phase 2.3.0.2

## 2026-12-21 - Package responsibility split

> Changed 2026-12-28: prompts, notes about sources and answer corrections
> belong to `local_ai_search`. See "Prompts stay in local_ai_search".

* `local_ai` owns all model-facing AI logic: evidence-aware prompt construction,
  uncertainty and competing-evidence instructions, inline references and their
  validation and repair, session and workspace context composition, and
  follow-up interpretation.
* `local_search` owns retrieval and evidence production, including evidence
  bounding and shaping, web artifacts, and filesystem evidence.
* `local_ai_search` owns orchestration, mode selection, evidence contract
  validation at the boundary, evidence accounting, and the client/API boundary.

This supersedes the earlier choice to keep evidence-aware prompt policy and
evidence bounding in `local_ai_search`.

## 2026-10-23 - SearXNG removal

SearXNG is removed from the retrieval path, configuration, documentation, and
health checks. The web-provider boundary is kept for future optional providers.

## 2026-12-21 - Retrieval order and external providers

> Updated by later decisions. The order is now: saved searches, topic wikis and
> Wikipedia, discovery, then at most one paid search, by Tavily or Exa,
> whichever has used the smaller share of its budget (2026-12-24, 2026-12-27).
> Changed 2026-12-28: paid search before discovery while more than 500 searches
> are left (see Search budget), and no Common Crawl.

Retrieval prefers, in order:

1. fresh or relevant cached evidence
2. provider-independent discovery (known URLs, sitemaps, feeds, robots.txt-respecting fetches)
3. an authenticated general-web provider, only when the earlier steps are insufficient

Tavily is the first authenticated provider. Exa is the next candidate if Tavily
is unsuitable. Provider credentials stay outside `config.ini` and Git.
Historical corpora such as Common Crawl are discovery inputs, never current evidence.
## 2026-12-21 - Evidence sufficiency

> Accepted 2026-12-28 as written in "When sources are enough" of that date, which
> applies where the two differ. Built then: relevance per passage, partial results
> with a warning, freshness warnings. Changed: with nothing found, the model is
> not asked and the answer says so (2026-12-27), instead of answering from its
> own knowledge. Not built: saved partial results are still reused for 24 hours,
> unless today's filter removes some of them.

Status: proposed for review. Numbers below are starting values to be
confirmed by the Phase 2.3.2 evaluation set.

Retrieved evidence is sufficient only when it is both relevant and complete
enough to answer the question. A result count alone is not sufficient.

* Relevance is decided by `local_search` before evidence leaves it. A page or
  result counts only when one passage mentions enough of the question's
  meaningful words (all of them for questions with 3 or fewer).
* A retrieval that returns fewer relevant results than `[retrieval]
  min_results` is partial. Partial evidence may be used for the current
  answer, with a warning, but it must not be cached or reused as a complete
  answer. Later questions must still try the remaining providers.
* When fresh retrieval fails, older evidence may be used only with an
  explicit freshness warning to the user and to the model.
* When no relevant evidence exists, the answer comes from model knowledge and
  says that current sources could not confirm it. Irrelevant evidence must
  never be passed to the model as support.

Open question: whether discovery results alone ("familiar" coverage) are
sufficient for freshness-critical questions, or whether those questions should
also consult the general-web provider when budget allows.

Reason: a single irrelevant page (springtails for "presidents had pets") was
accepted, cached, and turned into an invented answer.

## 2026-12-21 - Source quality

> Accepted 2026-12-28 as written in "Which sources to trust" of that date, which
> applies where the two differ. Built then: non-Latin scripts and other-language
> Wikipedias dropped, excluded domains, Quora ranked below others, Wikipedia
> first among equals. Not built: other languages in Latin script on other sites,
> Reddit ranked lower, a general preference for primary sources.

Status: proposed for review.

`local_search` owns source-quality rules, configured in `config.ini`, and
applies them the same way to discovery and to general-web providers.

* Results default to one configured language (English). Pages in other
  languages are dropped unless the question is in that language.
* A configurable excluded-domain list removes sources that are rarely useful
  as evidence, starting with social-media aggregation pages such as
  Instagram, Facebook, TikTok, and Pinterest.
* User-generated sites such as Reddit and Quora are allowed but ranked below
  other sources, and are not used as discovery starting points when better
  known sources exist.
* A provider may filter or order its own results using its own relevance
  score, but the score must not cross the provider boundary. This is
  consistent with the external search provider contract.
* Primary and authoritative sources (official project sites, government,
  standards bodies, established reference and news organizations) are
  preferred when they are available.

Reason: early Tavily and discovery results included Chinese-language wiki
mirrors, Instagram "popular" pages, and Quora threads that small models
cannot evaluate reliably.

## 2026-12-21 - Evidence for small models

> Accepted 2026-12-28 as written in "Built for small models" of that date, which
> applies where the two differ. Built then: a general-purpose chat model
> (qwen2.5:3b), few and ranked sources. Learned since: this model follows notes
> next to the question, not general rules, and what must hold is done in code
> (2026-12-27, 2026-12-28). Not built: a check that answers agree with the
> sources they cite.

Status: proposed for review.

The project exists so that small local models on modest hardware can answer
well using web evidence. Evidence and model choices are therefore judged by
how well the smallest supported model uses them, not by what a large model
could do.

* The default chat model should be a general-purpose model. A coding model
  (the current `qwen2.5-coder:3b`) is not assumed to be suitable for general
  questions; general-purpose models of similar size are compared against it
  on the evaluation set before the default is changed.
* Evidence given to the model is shaped for small models: few items, each
  reduced to the passage that answers the question, ordered by relevance,
  with duplicate claims removed. `evidence_max_chars` is a ceiling, not a
  target.
* An answer must not contradict the evidence it cites. Citation-to-claim
  alignment is a measured quality target.
* Evidence shaping is owned by `local_search`; prompt wording is owned by
  `local_ai` (see Package responsibility split).

Reason: the debt snowball answer cited correct sources and still reversed
their main claim, so retrieval quality alone does not produce helpful
answers.

## 2026-12-21 - Commit the built frontend

`src/local_ai_search/web/dist` is committed and shipped as Python package
data.

Building it needs Node and the frontend build dependencies, which a
machine that only runs the app should not need. The build is three small
files (about 36 KB), so committing it costs little.

Frontend source changes must be committed together with a fresh build.
`test_web_dist.py` checks that the build exists and is internally
consistent; it does not detect a build that is older than the source.

## 2026-12-22 - Session history in integrated answers

Integrated (evidence-backed) answers show the model recent session turns
only when the new question looks related to them. `local_ai` decides
(`session_relevance`), per the Package responsibility split:

* related: a short question that refers back ("which one saves more?"), a
  continuation ("and…", "what about…"), a question with no topic of its own
  ("why?"), or one sharing a topic word with the last three questions
* answered fresh: a new topic, or a repeat of a recent question (re-asking
  suggests the earlier answer was not good enough)

The turn is saved to the session either way. Interactive chat and
`--ai-only` keep showing full history, because coding follow-ups ("now in
javascript") often share no words with the question before them.

Reason: with no usable evidence, "snowflake vs star schema" was answered
with the debt snowball answer from unrelated history, and re-asking showed
the model its own wrong answer again.

## 2026-12-22 - Chat model: qwen2.5:3b

`large_model` (the chat model) changes from `qwen2.5-coder:3b` to
`qwen2.5:3b`, the general-purpose instruct model of the same family and
size. Hardware: GTX 980 (4 GB VRAM), 16 GB RAM, Ollama 0.15.2.

Each model answered three questions twice with the same cached evidence and
no session history:

| Model | CK3 (evidence off topic) | Snowflake vs star | Minecraft oak logs | Time |
|---|---|---|---|---|
| qwen2.5-coder:3b | invented characters, "Crysis 3" | 1 of 2 right | wrong ("chop the leaves first") | 6-22 s |
| qwen2.5:3b | said the evidence does not cover it | 2 of 2 right | 1 right, 1 reversed a recipe | 5-21 s |
| phi3:mini | rambling, invented "game lore" | 2 of 2 right | invented crafting code | 6-73 s |
| qwen3:4b (thinking) | right, explained the TV Tropes mix-up | 2 of 2 right | right, minimal | 33-49 s |

`qwen3:4b` gave the best answers at 2-4 times the time per answer; with
thinking off it wrote its reasoning into the answer. `gemma3:4b` needs a
newer Ollama; `phi4-mini`, `llama3.2:3b`, and `hermes3:3b` failed to load
(see the correction below).
`qwen2.5:3b` keeps answers fast on weak hardware and stays with the
evidence. Switch `large_model` to `qwen3:4b` when answer quality matters
more than speed.

The end-to-end run with `qwen2.5:3b` still reversed one fact (it said a
star schema uses less space) and listed taiga as an oak biome, so the
answer checks in Evidence for small models stay open.

Correction (same day): the load failures were not model-specific. Later
`qwen2.5:3b` and `qwen2.5-coder:3b` failed the same way, before and after
an Ollama restart. The log shows `graph_reserve: failed to allocate compute
buffers` followed by a segfault: Ollama puts every layer on the GPU and
leaves too little VRAM for its compute buffers (the desktop uses about
500 MiB). `qwen2.5:3b` loads with `num_gpu` 32 of 37 layers (27 tokens/s,
against 41 fully on the GPU). `phi3:mini` and `qwen3:4b` load because
Ollama already splits them between GPU and CPU. The excluded models should
be retested once Ollama leaves VRAM headroom.

Update: with `OLLAMA_GPU_OVERHEAD=1073741824` in the Ollama service,
`qwen2.5:3b` and `qwen2.5-coder:3b` load reliably (23 of 37 layers on the
GPU, about 20 tokens/s). `llama3.2:3b`, `hermes3:3b`, and `phi4-mini` still
fail with only half their layers on the GPU, so their failure is not VRAM
alone; they stay excluded until an Ollama upgrade.


## 2026-12-22 - Evidence prompt

Integrated answers send one short system prompt (`build_prompt`) instead of
the generic chat prompt plus about 35 lines of rules. Rules aim at errors
from the answer evaluation and put the answer first: answer fully, use the
sources for what they state, ignore off-topic sources and say so in one
sentence, do not compute numbers the sources do not give, web sources are
not about the user, say "cannot know" for the user's own life, do not
repeat the question. With no sources the prompt forbids [n] references.
Evidence answers use `evidence_temperature = 0.2` (Ollama's default is
0.8).

The second model call that repaired citations is removed. `local_ai`
removes [n] references outside the evidence ranks instead (all of them when
there is no evidence) and leaves code and indexing such as `arr[1]` alone.
The repair call doubled the time and leaked into answers ("Here is your
revised itinerary with inline references").

Same saved evidence (`--evidence-from answers_20261222161651`), qwen2.5:3b,
26 questions, 2 rounds:

| Prompt | Facts | Answers with forbidden claims | Uncited evidence | Repeats question | Refusals | Median |
|---|---|---|---|---|---|---|
| old prompt + repair call (baseline) | 60/94 | 5 | 0 | 6 | - | 12.5 s |
| short rules, 0.2 | 46/94 | 4 | 15 | 4 | - | 5.6 s |
| short rules, 0.8 | 54/94 | 6 | 11 | 4 | - | 5.7 s |
| + "give a complete answer", 0.2 | 61/94 | 6 | 21 | 2 | - | 7.4 s |
| answer-first, 0.2 | 66/94 | 4 | 19 | 3 | 2 | 7.6 s |
| answer-first, 0.8 | 61/94 | 4 | 16 | 3 | 2 | 8.9 s |
| answer-first, no-sources note before rules, 0.2 (committed) | 69/94 | 6 | 21 | 3 | 0 | 8.2 s |

The first short prompt over-corrected: answers halved in length and lost
facts, and "if the sources do not answer, say so" was followed by stopping
there (CK3: "No current source confirmed the answer."; abacus: "You cannot
determine how to use an abacus from the provided sources"). The evaluation
now counts such refusals. Placed last, the no-sources note was still the
whole answer, so it goes before the rules.

Forbidden claims are not improved: the last two rows differ only for
questions without evidence (none in this set), so 4 against 6 is
run-to-run variation. Recurring errors: the presidents' pet count, the
credit card order (interest arithmetic the rule forbids), the star schema
storage claim. "Uncited evidence" rose because the repair call used to
force references; answers did not become less grounded.

## 2026-12-23 - Questions answered without a search

The intent gate sends two kinds of question to the model with no web
search and no sources (route `model_knowledge`):

* questions about the user's own life ("what did I eat for breakfast
  yesterday?", "where did I park?"). The web cannot answer them; a search
  returned forum posts about other people's meals, and the model presented
  one as the user's breakfast. They are checked before the freshness words,
  which include "yesterday". Session history still reaches the model, so
  something the user said earlier can answer them.
* requests to write code ("write hello world in Rust", "give me a regex
  for ..."). A search added irrelevant sources. A code request with a
  freshness word ("using the latest React API") still searches.

Session evidence is not used for this route: with no session named it
falls back to the default session and would present old chat turns as
numbered sources. Questions about how to do something ("how do I create a
python virtual environment?") still search.

## 2026-12-23 - Spelling corrected before a web search

Every topic word must appear on a relevant page, so a typo rejects every
result ("what frantise is concerned about winter coming"). Before a web
search, after an exact-cache miss, the orchestrator checks the question:

- Words in the system dictionary (`/usr/share/dict/words`), words with
  digits or symbols (qwen2.5:3b, llama.cpp), words capitalized after the
  first (Linux, Minecraft) and words with no close dictionary word (qwen)
  are left alone.
- The rest go to the chat model (`local-ai spell`) with the dictionary's
  three closest lowercase words. A change is kept only when the model
  picks one of them, so it cannot rewrite the question.
- The corrected question is looked up, searched and answered;
  `local-ai-search` prints "spelling corrected; searched for: ...".
  `[integration] spelling_fix = false` turns it off.

Rejected: asking qwen2.5:3b to fix a whole question. It found almost no
typos (hihg, jmup, presidants kept) and changed "phi3" to "φ3". Asked about
given words with suggestions, it fixed every typo tried and kept every tech
word. Names in the dictionary are never suggested: "frantise" became
"francoise" when they were.

Cost: about 2 s when a question has a word the dictionary lacks, even a
right one (ollama, distros); none otherwise. The dictionary check is in
`local_ai_search` and the model call in `local_ai`, so neither package
uses the other.

## 2026-12-23 - Relevance pass: ranking combined results, strict rule kept

Measured on `evaluation/relevance_labels.json`, now 144 hand-labeled
results (89 good) with ten Tavily results added for the winter tea and
"winter is coming" franchise questions.

- Kept: a short question (up to three chunks) needs every chunk. Allowing
  one missing chunk kept 85 good / 35 junk instead of 83 / 31: the two
  Game of Thrones pages came back, with Elder Scrolls, restaurant and
  Walking Dead "franchise ... winter is coming" pages and a PFAS page for
  the boiling-point question.
- Changed: combined provider results are sorted by `result_rank_key`
  (name chunks, chunks covered, chunk words in the title, chunk words in
  the best passage) before the cut to five, instead of keeping provider
  order. On labeled pairs of kept results for the same question, good
  ranked above junk 20 times and below 6 (passage score alone: 6 and 2,
  43 ties). Ties keep provider order. Single-provider results keep the
  provider's order.

## 2026-12-23 - At most two results per site

Four of five Tavily results for "What is the longest day of the year?"
were near-copies from cgaa.org, some contradicting each other, so five
sources were really one. The result filter now keeps at most
`[retrieval] max_results_per_site` (2) results per site (host without
"www.") in each provider's results, dropped as `same_site` (shown by
`trace`), and combining applies the cap across providers.

Tavily is now asked for `max_results = 10` per search: its credit cost is
per search (basic: 1), so the extra results replace capped or filtered
ones at no cost, and the chain still uses at most five. Discovery's
request size is unchanged, since its limit also sets how much it crawls.

## 2026-12-24 - Same-name things, uncited answers, three content farms

"Tell me about the uss enterprise" answered as if one ship fought in the
Civil War, WWI, Midway and the Suez Crisis and is now a museum. The
merged history came from one source, a newfounding.com page that itself
merges every USS Enterprise (cardsplug.com supplied "museum"; source [1]
was a tavily.com/knowledge company stub). The answer cited nothing, and
NPR's article, the best source, was cut by `evidence_max_chars`.

- Added newfounding.com, cardsplug.com and tavily.com to
  `excluded_domains`. Rerun (from the provider cache, 0 credits): hullnumber,
  NPR and Smithsonian; no Civil War, WWI or museum claims.
- Added a source rule: keep different things with the same name apart and
  say which one each fact is about. On the rerun the model introduced the
  1961 nuclear ship as "a new Enterprise" but still put its Cuba and Iraq
  facts under CV-6, so the rule helps only partly (todo).
- An answer that cites none of its sources now ends its source list with
  "Note: the answer cites none of these sources; check its claims."
  `eval-answers` already counted this (19 of 56 answers in
  `answers_20261223223135`).
- Not changed: asking the user which Enterprise they meant (todo), and the
  4000-character evidence limit, which was a test number; larger limits
  need measuring against the model's context size and answer time (todo).

## 2026-12-24 - Sub-question search built

Built as designed (`docs/sub-question-search.md`, approved 2026-12-23):
when a web search finds fewer than `[integration] sub_question_min_sources`
(3) sources and the question is not time-critical, `local-ai plan` proposes
up to three searches, `sub_questions.plan_check` keeps those that stay on
topic and keep every name, each runs through the usual evidence path, and
the sources are merged (original first, then round-robin, 2 per site, up
to 6, within `evidence_max_chars`). The CLI prints the searches before the
answer, as asked; `trace` shows them.

- The planner sets Ollama's `seed`; plans still varied between two runs
  of the franchise question, so the seed does not make them repeatable.
- Time-critical words are copied from local_search's freshness rule
  rather than imported: the packages do not use each other.
- When the sub-searches add nothing, the original evidence is kept, but
  its `web_retrieval` still lists the sub-searches and their credits.
- First live runs: windows-11 went from 1 source to 5 with a cited answer,
  but took 55 s (a 28.7 s discovery crawl for one sub-search); the
  franchise answer stayed weak; CK3's plans are dropped; Mars, with three
  off-topic sources, is not split. Measuring with `eval-answers` is next.

## 2026-12-24 - Discovery time limit: 15 s, enforced per request

A sub-question search for "are people converting to windows 11" took 55 s,
28.7 s of it in one discovery crawl. Discovery already stopped at
`max_run_seconds` (30), but checked it only between requests, so one slow
page could run 10 s (the request timeout) past it, plus a crawl delay.

- The limit is now `[retrieval] discovery_max_seconds`, default 15. In the
  logs, 67 of the 82 pages discovery kept arrived within 15 s, 49 within
  10 s; half of all runs finished within 9 s.
- A request's timeout is now at most the time left after the wait for its
  site; a request with under a second left, or a robots.txt it cannot read
  in time, is skipped (robots.txt not read is not remembered).
- Live, with Tavily off: "Windows 11 market share growth" stopped at
  14.0 s.
- Cost: pages that arrived after 15 s (about 1 in 5) are left to Tavily, so
  some searches may spend a credit that discovery used to save.

## 2026-12-24 - Wikipedia as a free provider before Tavily

Tavily's 1000 credits a month are the limit once searches are fast, and
many questions are encyclopedic. Wikipedia's API is free and needs no
account, and its introductions are reliable where content farms were not.
Order is now discovery, Wikipedia, Tavily (`[wikipedia]`, on by default).

- One request per search: `generator=search` with plain-text intro
  extracts, URLs and disambiguation flags; disambiguation pages and empty
  intros are skipped; every article passes the same relevance filter and
  per-site cap (2) as other providers.
- Searched with the question's topic words (`query_search_text`), not the
  question: "Tell me about the uss enterprise" returned Star Trek episodes
  and characters (both dropped or ranked below Tavily's pages); "uss
  enterprise" returned USS Enterprise (CVN-65) and (NCC-1701).
- Live, Tavily off: "winter is coming game of thrones" (a sub-search) got
  the Winter Is Coming article in 0.8 s where discovery found nothing;
  "what is sqlite?" added the SQLite article.
- About 20 test requests in a row got HTTP 429 from Wikipedia; it lifted
  within minutes. A rate-limited provider is backed off by the chain.
  Wikimedia asks clients to name a contact in the User-Agent;
  `[wikipedia] contact` is empty until the user chooses one, since it is
  sent with every search.
- Tavily still runs when discovery and Wikipedia together find fewer than
  `min_results` (5), so credits are saved only when Wikipedia fills the
  gap; Wikipedia's 2-per-site cap limits that.

## 2026-12-24 - Exa as the second paid provider, one paid search per question

Exa (the backup candidate since 2026-10-23) is added after Tavily
(`local_search/exa.py`, `[exa]`). Its free plan gives $10 a month; an
`auto` search with five pages of highlights is listed at about $0.012
(a live search reported $0.007).

- At most one paid search per retrieval: once Tavily has searched a
  question (new or cached), Exa is skipped (`skipped_paid_answered`). Exa
  runs when Tavily is skipped (budget, reserve, no key), fails, or is rate
  limited. Running both on every thin search would double the cost for a
  few more candidates the 4000-character evidence cannot use.
- Budget in dollars: each response's `costDollars.total` is recorded in
  microdollars; before a search, the estimate for the configured type and
  result count must fit in `monthly_budget_dollars` (9.50).
- Snippets are Exa's highlights (passages matching the query), not the
  page's first text, which is often navigation.
- "Paid" is now a list of providers (`PAID_PROVIDER_NAMES`): `--no-paid`,
  `paid_searches`, and both evaluation caps cover Exa; `eval-retrieval`
  counts an Exa search as one credit.
- Live: "are people converting to windows 11" returned five good pages
  (TechRadar, PCWorld, Windows Central, The Register, chip.de); all five
  were dropped by the relevance filter for lacking "converting", the
  known AND-rule problem, not Exa's.

## 2026-12-24 - A title that carries the topic may miss one chunk

The relevance rule required every chunk of a short question in one
passage (title plus one line). Questions word the topic differently from
answers: Exa's five pages for "are people converting to windows 11"
(TechRadar "Users are finally switching over to Windows 11", PCWorld
"Windows 11 has finally taken over", ...) were all dropped for lacking
[people converting].

Now a two- or three-chunk question may miss one chunk when the title
covers every other chunk with at least two words (`title_carries_topic`).
One word was not enough: "minecraft" kept an oak fence recipe for "where
do i find oak logs in minecraft" and "prejudice" kept Mr Darcy pages.

- Labels: 25 added (the five Exa pages, 4 good; 20 junk Wikipedia
  articles for Mars and the franchise riddle), 169 in all. Old rule: 83
  of 93 good, 31 of 76 junk. New: 91 good, 34 junk (Windows 11 on a PS5,
  the German chip.de page, a Walking Dead franchise page).
- Tried and rejected: either chunk enough for two-chunk questions (90
  good, 42 junk: Field of Mars, Jane Austen blog posts).
- Partial matches rank below full ones (`result_rank_key` compares
  chunks covered first), so they fill slots rather than displace.
- Applies to provider results, discovery pages and the retrieval
  evaluation; discovery's known-source seeds (no title) are unchanged.
- The Wikipedia results dropped for Mars and the franchise riddle were
  junk (Field of Mars, Le Mars in Iowa, Hellraiser); the filter was right.

## 2026-12-24 - Drop shop search pages, demote Quora

"Can you recommend a laptop with Linux as the OS for around 1200?" got
Amazon.ca's search listing (`/linux-laptop/s?k=linux+laptop`) and a Quora
thread among its five sources. The listing has no content to cite; it
was uncited. The answer's Acer suggestion came from the Quora thread.

- Shop search pages are dropped (`search_page`, reason `search page`):
  Amazon pages whose last path segment is `s` with a `k=` query, on any
  Amazon country site. Product pages stay: the user wants the
  marketplace's products, not its search. Other shops can be added to
  `SEARCH_PAGE_RULES` when they show up.
- Quora is not blocked (the user's choice: it is sometimes the only
  "what do people actually use" source) but demoted
  (`[retrieval] demoted_domains`): after other results of equal match
  quality, and after all others within one provider's results, so it is
  the first cut. Match quality still comes first.
- The same question from cache now uses Ubuntu Free, Compute Expert,
  Beebom, Linux Hint and linuxstans.com; Amazon is dropped and Quora is
  cut by the limit.

## 2026-12-24 - Wikipedia mirrors are the same page

"What was the turning point of the civil war?" used Wikipedia's article
and owiki.org's copy of it as two of three sources. owiki.org is now an
excluded domain, and any two results with the same `/wiki/<article>`
path count as one page (the earlier copy, so Wikipedia's when it was
searched first), in one provider's results and when results are
combined. Titles alone were not used: different articles share titles
("Best Linux Laptops").

## 2026-12-25 - Evidence stays at 4000 characters

> Superseded 2026-12-26: the limit is 8000.

`evidence_max_chars` (4000) cut two of five sources from the Christmas
drink and civil war answers, so 4000, 6000 and 8000 were compared with
`eval-answers --rounds 2 --max-credits 0` (29 questions, same cached
searches; runs answers_20261225103224, ...104356, ...105709). The
largest prompt at 8000 was about 1,900 tokens, within the 4,096 context.

| limit | facts (of 106) | forbidden | uncited (of 58) | median |
|-------|----------------|-----------|-----------------|--------|
| 4000  | 82             | 4         | 17              | 7.8 s  |
| 6000  | 84             | 3         | 28              | 7.85 s |
| 8000  | 81             | 5         | 24              | 9.1 s  |

Facts did not change beyond noise; uncited answers rose, also for the
25 questions whose source count did not change (15 -> 23 of 50 at
6000), so longer text, not more sources, makes qwen2.5:3b stop citing.
Only 4 questions gained sources (106 -> 111 in all). The user ran three
live questions during the 6000/8000 passes; all three cited nothing.
Kept at 4000.

## 2026-12-25 - Questions about the assistant are answered from its settings

"What ai model are you running?" was searched on the web; the sources
were about other people's local models (an 816B Meta model on a Mac) and
the answer invented "Meta (now part of Apple)". A new `about_app` route
(`intent_gate._ABOUT_APP_PATTERN`) answers such questions from local-ai's
settings (`local-ai about`, JSON) with no search and no model call:
the chat model, that it runs on this computer through Ollama, and that
web sources are listed. The question must end at "you" (or "you
running", "you based on"), so "who made you laugh the most in sitcoms"
and "what model are you thinking of buying" are still searched.
"Who made you?" gets the same answer; it does not name the model's maker,
which the settings do not hold.

Four orchestrator tests expected `evidence_max_chars` to be 4000; they now
read the configured value, so changing config.ini does not fail them.

## 2026-12-25 - The citation rule is repeated right before the question

Answers stopped citing: every answer since the evidence limit went to
6000/8000 logged `chat.citations.cleaned` "missing" with 0 citations, so
the model wrote none (the cleanup removed nothing). The prompt was not
cut off (about 1,900 tokens at 8000, within 4,096). The citation rule
was one of ten rules at the top, above up to 2,000 tokens of sources.

Experiment (12 questions, 8000-character evidence, one answer each):
current prompt 6/12 answers cited; the rule repeated before the
question 11/12; the rule added to the user message 12/12. The prompt
version was chosen: the user message is saved to session history.

Answer evaluation on the same saved evidence (answers_20261225105709,
2 rounds):

| prompt                          | facts | uncited | median | chars |
|---------------------------------|-------|---------|--------|-------|
| no reminder                     | 81    | 24/58   | 9.1 s  | 698   |
| "Cite the sources: ..."         | 78    | 1/58    | 7.1 s  | 503   |
| "Give a complete answer, and ..." | 66  | 1/58    | 7.8 s  | 410   |

Kept the first wording. Facts moved within the run-to-run range seen
before (81-84). Side effects: shorter answers ("Jane Austen [3]" lost
1813), and more answers open by describing a source ("[1] ... states
that"): 9 against 2.

## 2026-12-25 - The title must carry each chunk as a phrase

The title rule (2026-12-24) let "why did Jefferson davis get his land
back?" keep two court cases, "Davis v. Jefferson Sav. & Loan Ass'n" and
"Jefferson v. Davis", whose titles hold both name words but not as the
name. Now each chunk the title carries must appear as a phrase: its
words in order and adjacent, skipping only ignored words ("Winter is
Coming" still carries [winter coming]). Labels (171, the two cases added
as junk): good 91 -> 90 of 93 ("Weather tomorrow - Boston, MA" no longer
carries [boston tomorrow]), junk 34 of 78 either way; both cases dropped.

The Davis question still gets weak pages (birthplace, memorial, satire):
pages that answer it say "Brierfield" and "regained", words the question
does not use.

## 2026-12-26 - Ambiguous names get a question before any search

"How far is Pittsburg from DC?" was answered twice for Pittsburg, Kansas,
and "Was Hamilton there?" for the musical. The 3B model picks one meaning
and does not say there are others, so the app asks before searching
(the user chose this over answering first or leaving it to the model),
with the likeliest meaning suggested and the question rewritten for it:
"If you meant Pittsburgh, ask: How far is Pittsburgh from DC?"

Detection (local_search, `local-search ambiguity`): Wikipedia marks names
with no main meaning with a disambiguation page (Pittsburg, Hamilton,
NCR, USS Enterprise, Mercury) and gives clear names an article (Jefferson
Davis, Mars, SQLite, Michael Jordan). The question's capitalized phrases
are looked up as titles, longest first, so "battle of Trenton" (article)
settles "Trenton" (disambiguation). Meanings are the page's links whose
title contains the name, ranked by 30-day page views: Pittsburgh 60,438,
Pittsburg, California 2,577, Pittsburg, Kansas 2,182. 2 to 5 free API
requests, 0.3 to 1.7 s; any failure answers as before.

Only capitalized, non-abbreviation words are checked. Everyday words have
disambiguation pages too (capital, today, version, python, logs), and in
the evaluation set the abbreviations TCP, UDP, APR and CK3 were flagged
while clear in context; page views also suggest poor meanings for them
("DC (film)" for DC, "April" for APR). With the rule, no evaluation
question is asked about. Not caught: lowercase names ("pittsburg", "uss
enterprise") and abbreviations ("the NCR").

A meaning with 5 times the views of the next, titled as typed, is taken
as meant: "How do I install Docker on Ubuntu?" is not asked about
(Docker (software) 17,689, Dockers (brand) 2,133), while Pittsburg is
(Pittsburgh dominates but is spelled differently). Still asked, though
clear to a person: "Is Python faster than Rust?" (programming language
101,100, Monty Python 75,494), "Who founded Tesla?" (Nikola Tesla first),
"When did Amazon start?". `[wikipedia] ask_ambiguous = false` turns the
check off.

The check is skipped when the session already holds conversation, which
may say which one was meant. The search text also keeps two-letter
abbreviations now: "Pittsburg from DC" was searched as "Pittsburg".

## 2026-12-26 - Clarification follows the question's other words

Three runs of "Tell me about the Enterprise..." went wrong:

- The suggested question was asked about again: "Tell me about the
  Enterprise, Alabama?" looked up "Enterprise Alabama", not a title. A
  question that contains a meaning's full title (punctuation ignored) is
  now answered.
- The suggestion changed between runs (Enterprise, Alabama; Enterprise
  resource planning; USS Enterprise (CVN-65)). "Enterprise" has 121
  meanings, read in batches of 50, and one request allowance was shared:
  when the API returned the first batch's views in parts, the later
  batches (Star Trek, USS) were never read. Each batch now has its own 3
  requests, and views cover 7 days (fewer parts), up to 4 batches.
- "Fiction" did not change the suggestion. Meanings are now ranked by the
  question's other words found in their title or description ("fiction"
  matches "Fictional spacecraft"), then by views. Some words say what
  kind of thing is meant: population, far, where... ask for a place;
  founded, CEO, stock... for a company; show, film, game... for fiction.
  A kind counts once per meaning, and "United States" is not a state.

Now: "what is the population of Washington?" suggests Washington, D.C.,
then the state (was George Washington); "Who founded Tesla?" suggests
Tesla, Inc. (was Nikola Tesla); "Enterprise, Fiction" suggests Star Trek.

The rewritten question now uses the suggested meaning's full title.
Dropping the parenthesis turned "USS Enterprise (CVN-65)" into "USS
Enterprise", itself a disambiguation page, so following the suggestion
was asked about again. Checked live: the suggested questions for
Enterprise, Mercury, Hamilton, Washington, Tesla and Pittsburg are all
answered without a question.

## 2026-12-26 - Wikipedia first among equal matches; number words; 8000

Three changes from "Who won World war 2?" (2026-12-25), which answered
from spam pages titled "Who Won World War 2" while Wikipedia's "World
War II" ranked lower:

- Encyclopedia articles (Wikipedia) go first among results that match
  the question equally well. Match quality still comes first, so an
  article that misses part of the question stays below a page that
  covers it. The user chose this over ranking Wikipedia after Tavily and
  Exa, as long as it does not block them.
- Roman numerals ii-xii (not i, v, x) and number words two-twelve (not
  "one") read as digits, so "world war 2" matches "World War II".
- The spam hosts st-jamespark.com, action.wdet.org and
  staging.elkford.ca are excluded (those hosts only).

Answer evaluation with these changes (`answers_20261225132618`,
`--max-credits 0`, 2 rounds): facts 66 of 106, against 78 for the same
prompt on the saved evidence of 2026-12-25 10:57. The runs had different
evidence (fresh searches with no credits against saved evidence that
included Tavily results), so the drop is not yet attributed; a
per-question comparison is open in the todo list. Uncited answers 0.

`evidence_max_chars` is 8000, set by the user, replacing the 4000 kept
on 2026-12-25 (6000 and 8000 then added no facts; prompts at 8000 stay
near 1,900 tokens, within Ollama's 4,096).

## 2026-12-26 - The facts drop was the model's variation, not the ranking

The Wikipedia-first ranking was followed by facts 66 of 106
(`answers_20261225132618`) against 78 (`answers_20261225120950`).
Compared question by question:

- 10 of the 12 lost facts were on five questions (robots-txt, chmod-600,
  coffee-health, credit-card-payoff, python-venv) whose evidence was
  byte-identical in both runs: same pages, order and text.
- The two runs used the same citation reminder (the 78 run started at
  12:00 UTC on the uncommitted v1 wording, which was committed at 12:20).
- Rerunning the 78 run's evidence with the current code
  (`answers_20261226145812`): facts 72, forbidden 5, uncited 0, median
  7.35 s. Same evidence and prompt, 6 facts fewer; robots-txt, chmod-600
  and credit-card-payoff lost facts again.
- The rest of the gap is evidence: the 66 run had no credits, so
  cat-jump-height and minecraft-oak-logs lost their Tavily sources.

The ranking stays. Answers are sampled at temperature 0.2 with no fixed
seed, so the evaluation moves by about 6 facts between identical runs;
differences smaller than that are not evidence of a change.

## 2026-12-26 - Evaluation answers use a fixed seed and a warm-up

Identical evidence and prompt gave 78 and 72 facts of 106, so the answer
evaluation could not show changes smaller than about 6 facts. Evaluation
answers now pass a seed to Ollama (`local-ai chat --seed`): round N uses
seed N, so rounds are still two samples but a rerun repeats them.
Integrated answers are not seeded.

A seed alone was not enough: the first question of a run (robots-txt)
still changed between runs, while the same question asked second
repeated exactly, so an answer also depends on the request Ollama ran
before it (likely its prompt cache). Each model's answers now start with
the same warm-up request ("Reply with the word OK.", seed 0).

Checked live, 3 questions x 2 rounds on saved evidence, two runs with an
unrelated chat request between them: all 6 answers identical. Without
the warm-up: 4 of 6.


## 2026-12-27 - Saved pages are reused only for the same question

"How far is Pittsburgh from DC?", the question the app itself suggested,
was answered from pages saved for "How far is Pittsburg, California from
DC?". The related cache took the first fresh saved search among the
index's top results, which only need to share words. The logs show 11
reuses, among them "what is today?" from bitcoin prices and "Game of
Thrones winter coming" from the franchise question's Walking Dead pages.

Now the question the pages were saved for must be the same question in
other words: equal sets of topic words, short ones included (DC, C++),
plus words that change the answer (far/old, most/least, latest). Allowing
a narrower or wider question was rejected: "what is python" would reuse
pages for "latest python release". The cost is more searches, some paid:
of the 11 reuses only "longest day of the year" would still happen.

## 2026-12-27 - Page views are read in full before suggesting a meaning

"Pittsburg" suggested Pittsburg, California once and Pittsburgh on every
later try. Wikipedia returns views it has not cached for only 5 to 9 pages
per request; reading stopped after 3 requests per 50 meanings, and
meanings without views counted as 0. "Springfield" lacked Springfield,
Illinois, and Franklin and Greenville were cut off too.

All parts are now read, for up to 10 s per name (measured: 11 to 20
requests, 4 to 6 s the first time; about 1 s once Wikipedia has them
cached). If views are still missing, the meanings are listed without a
likeliest one, and none counts as dominant. `ambiguity.checked` now logs
the suggestion and any name with incomplete views.

## 2026-12-27 - Code handles dates, fiction and empty searches, not prompt rules

Fact checks were added for the six evaluation questions that had none.
Rescored with them, the day's baseline fell from 81/106 facts and 2
forbidden claims to 89/124 and 12: old versions given as current, a TV
character as governor of Mars, invented rulers for a CK3 question.

General rules above the sources ("use the most recent source", "a fan wiki
is fiction") changed nothing in qwen2.5:3b's answers. What worked:

- for questions about now, dropping sources more than half a year older
  than the newest dated one, and naming the newest source and its date
  right before the question. At one year, a page saying "As of 2026, the
  latest is 3.14" still beat 3.15.
- "In the fictional world of X (not real life):" at the start of a fan
  wiki's text, plus a line before the question
- when a search finds no page, the app says so and the model is not asked

Same evidence and seeds, 29 questions x 2: 96/124 facts (was 89), 5
forbidden (was 12), median 8.4 s (was 7.7). Python 3.15 and the Mars
colony now pass in both rounds. Not fixed: Windows 11 adoption still gives
the undated 0.21% survey as current, and the rain question still lists
conflicting undated forecasts. One new forbidden claim (snowflake schema)
appeared in one round.

## 2026-12-27 - Paid searches are shared between Tavily and Exa

Exa ran only when Tavily could not, so Tavily's budget went first (121 of
950 credits, against $0.001 of $9.50). The one paid search per question now goes
to the provider that has used the smaller share of its budget
(`[retrieval] balance_paid`). This moves cost; it does not reduce the
number of paid searches.

Compared on 21 evaluation questions, Exa (5 results asked) had 68 usable
results and Tavily (10 asked, at most 5 counted) 95. Part of the gap was
the relevance filter: it wanted "wrote", "bad" or "tomorrow" in the page,
which rejected Wikipedia for "who wrote pride and prejudice". Those words,
and "stable", no longer count as topics. Labels: 103 of 108 good kept (15
new from Exa, of which the old rule kept 2) and 37 of 78 junk (was 34).

## 2026-12-27 - Wikis first, and one good wiki page is enough (WIP)

> Finished 2026-12-28; see Wiki tables, and "who won" can stop at one page.

Wikipedia was searched before the paid providers, but could not end a
search: five results were wanted, at most two from one site. Now topic
wikis and Wikipedia go first, and a page that is itself what the question
asks about ends the search (rules in docs/web-retrieval.md).

- Putting every wiki page above web pages was tried and rejected: "how
  high can a cat jump" led with "Black Cat (manga)". Only pages about the
  question's subject go above.
- The page that ends a search is the only source. A 3-question test gave
  "Linux Mint" 15 of 16 facts that way, but the full run gave 2 of 8 (5
  with a second article): small runs do not predict the full one. Giving
  4000 characters of the article made the model call Mint Debian-based in
  2 of 3 answers.
- The Crusader Kings wiki has a bot check and minecraft.wiki disallows its
  API in robots.txt; neither is worked around.

Full evaluation: 90/124 facts and 8 forbidden claims, against 96 and 5
before wikis (93 and 8 before the single-source change); median 7.3 s (was
8.4). 17 of 29 questions used paid results (was 20). By question:

- the 3 early stops (Linux Mint, SQLite, Pride and Prejudice): 6 of 18
  facts, was 11. The answers are correct but one or two sentences long.
- the other 17 with changed sources: 61 facts before and after
- the 9 with identical sources: 24 facts and 3 forbidden claims before, 23
  and 6 after, so the rise in forbidden claims is not from the wikis

Later the same day the early stop was limited to questions asking for one
fact ("who wrote X", "population of X"); "what is X" and bare names keep
searching. Old and new sources were run back to back: 82 -> 86 of 124
facts, 5 forbidden claims in both, median 8.1 -> 8.6 s. Linux Mint went
from 3 to 6 of 8 and SQLite from 2 to 3 of 6; the other 54 answers were
word for word the same.

The same old sources had scored 90 that morning. Seeded answers repeat only
while the model is loaded the same way: 36 of 37 layers were on the graphics
card in the morning, 34 in the evening (the likely cause, not proven). So
the totals above, from separate runs, do not show that wikis made answers
better or worse. A run while another program kept loading qwen3:4b was
thrown out (median 14.7 s). Compare only runs made back to back, with no
other program using Ollama.

## 2026-12-28 - Comparable evaluations, and three overnight experiments

Seeded requests now put a fixed number of model layers on the graphics card
(`[ai] seeded_gpu_layers`), and a run records which models Ollama had loaded
and warns about others. The same sources then gave 56 of 58 identical
answers in two runs; before, 7 of 58 across a day.

Wikis first on and off, back to back: 94 and 93 of 124 facts, 6 forbidden
claims each. It stays on; its case is fewer paid searches, not accuracy.

Three experiments on the sources of the wikis-first run (4 rounds, 248
facts; temperature 2 rounds, 124):

| | Facts | Forbidden | Median |
|---|---|---|---|
| baseline | 185 (75%) | 9 | 9.1 s |
| info box of topic wiki pages | 187 (75%) | 10 | 9.2 s |
| 3 sources instead of 5 | 160 (65%) | 8 | 5.9 s |
| `evidence_temperature` 0 | 88 of 124 (71%) | 6 | 9.2 s |

- Kept: the info box. Only the two Minecraft questions got other sources.
  Oak logs went from 2 to 4 of 8 and now lists the right biomes; oak trees
  stayed at 4 of 8. The extra forbidden claim is on the credit card
  question, whose sources did not change.
- Rejected: 3 sources (robots.txt 16 -> 9, coffee 6 -> 1), though it is a
  third faster, and temperature 0 (rounds 1 and 2 of the baseline: 94).

## 2026-12-28 - Scoring errors in the answer checks

Some checks contradicted the expectations written in `questions.json`, so
they were corrected before the answers are changed. Totals before and after
this date are not comparable. The same saved answers, rescored:

| Run | Facts | Forbidden |
|---|---|---|
| baseline, 4 rounds (248) | 185 -> 191 | 9 -> 13 |
| info box (248) | 187 -> 193 | 10 -> 15 |
| 3 sources (248) | 160 -> 168 | 8 -> 11 |
| temperature 0 (124) | 88 -> 93 | 6 -> 10 |

- Pets: a cited count is allowed when the answer says that sources differ
  (a claim's new `unless` patterns). "All 46 presidents", which no source
  says, is now its own forbidden claim.
- Credit cards: "$4,000 card at 25%" was read as "card a", the $500 card.
  Paying the 18% card before the 22% one is now caught.
- SQLite: "doesn't require a separate server process" now counts, and
  "applications use TCP/IP" is a forbidden claim.
- Weather: "check local weather updates" counts; an undated forecast given
  as the answer is forbidden, as the question's expectations already said.
- Coffee: "1-4 cups per day are considered safe" counts as moderate intake.

The overnight decisions stand: 3 sources and temperature 0 still score lower.

Four questions were added to tell settled facts from opinions: the sides of
a square, the best pie, tabs or spaces, and whether a hot dog is a sandwich.
Their fact checks count once a person confirms them.

## 2026-12-28 - Settled facts, opinions and conflicting sources

A settled question gets one plain answer, a matter of opinion every main
view, and differing figures each with its source. As elsewhere, notes next
to the question and code do this, not general rules:

- **Opinions** ("best", "better", or a yes/no question that two sites call
  debated): list each view with its holder. When the answer does not open by
  saying it is a matter of opinion (3 of 4 answers on the best pie), code
  adds that line.
- **Counts** ("how many"): when sites give different figures, their sentences
  are quoted next to the question.
- **Dates**: trends ("are people converting to ...") are questions about now;
  undated sources are named, and old figures are called old.
- **Weather for a day**: only sources that give that day's date are used.
  Without one, a fixed answer says so and the model is not asked. Pages with
  a live forecast but no date are lost too.
- "X may refer to" pages are dropped from search results.

Old and new code back to back on the same sources, 4 rounds, for the 8 of 33
questions whose prompt changed (the other 25 prompts are byte for byte the
same):

| | Old facts | New facts | Old forbidden | New forbidden |
|---|---|---|---|---|
| presidents' pets | 0/8 | 4/8 | 6 | 0 |
| Boston weather | 0/4 | 4/4 | 0 | 0 |
| Windows 11 | 3/8 | 5/8 | 3 | 1 |
| bitcoin price | 4/8 | 5/8 | 0 | 0 |
| latest Python | 4/4 | 4/4 | 0 | 0 |
| three opinion questions (checks unconfirmed) | 25/32 | 29/32 | 0 | 0 |

The opinion line was added after that run and changes no prompt; the 29
counts it (26 without). The gain there is small in facts; the answers read
differently: no more "consensus" on pecan.

Tried and rejected:

- "End with the facts the sources agree on": one writer's opinion was listed
  as an agreed fact. "Facts:" with source numbers came out empty. The 3B
  model cannot separate fact from opinion within a page.
- naming every source next to the question: right numbers, but the answer
  became a list of sources instead of views.
- quoting figures for "how tall", "how long": for Mount Everest it quoted
  the distance to the sea and a boiling point.

Still wrong at times: arithmetic of its own ("43 out of 45"), the undated
0.21% survey (1 of 4), and views credited to the wrong source.

## 2026-12-28 - Wiki tables, and "who won" can stop at one page

- Rows of a topic wiki's tables are read when they have all the question's
  topic words that the page's name lacks. On ArchWiki's Pacman/Rosetta page
  "remove package" gives the `pacman -Rs` row. A row whose cells do not line
  up with its headers is skipped: "Obsidian, 50, 250.05, 125.05" says nothing.
  Minecraft's breaking-time tables are lost that way.
- "Who won the 1998 world cup" stops at that event's Wikipedia page (1 s).
  It needs a year, a single fitting title and a text that says who won; "who
  won the super bowl" keeps searching. "Who invented X" already stopped when
  the page says so, and "Jaws (film)" now fits "who directed Jaws".

Checked with live free searches and saved wiki pages. Of the evaluation
questions, only oak logs gets another source text (4 of 8 facts before and
after); it first gained rows of internal block IDs, now skipped.

## 2026-12-28 - "Best X" questions read the ranking pages' lists

Joe asked for the best pie and got only pecan. One of five sources was
Spanish Wikipedia. The model had also been given Uproxx's number one, sweet
potato ("the unarguable best pie"), deep in an excerpt, and cited the page
for its number three.

- Wikipedias in other languages than `[wikipedia] language` are dropped.
- For "best X", up to 3 result pages whose title announces a list are read
  (robots.txt followed, free, 0.6 s for two) and their numbered headings
  start the excerpt (`local_search/ranked_lists.py`). The first three are
  repeated next to the question.
- The pie check passed when three pies were named in passing. It now wants
  a favorite other than pecan; the 4 answers of the last comparison fail it.

Best pie, 4 rounds each with the new check: 5/8 facts without the list, 7/8
with whole lists, 8/8 with the first three. The runs without the list also
had other sources. Whole lists crowded out the case for pecan, and a list of
bakeries ("Emporium Pies | Dallas, TX") was given as pies; lists of places
are now used only when the question asks for places. Tabs or spaces (12/12)
and the hot dog (9/12) did not change.

Limits: only numbered headings are read; sites that refuse programs
(seriouseats.com, HTTP 403) keep their excerpt; the model still skips a name
at times (pumpkin in 2 of 4).

## 2026-12-28 - Code tidies repeated list items and claimed consensus

Joe's own runs, without a fixed seed, showed what the checks missed: SkyUI
twice in a list of mods, and "the consensus among these sources is that
pecan pie ..." when the only ranking put sweet potato first.

- `local_ai_search/answer_tidy.py`: a bullet that repeats an earlier one of
  its list is merged into it with its source numbers. On opinion questions a
  sentence claiming a consensus or a favorite is removed, and a list whose
  first choice the answer leaves out is added.
- "Some popular", "recommended": numbered lists are read as for "best X", but
  the answer is not called a matter of opinion.
- Checks: a consensus on one pie is forbidden, repeated list items are
  counted in every run, and `skyrim-mods` was added (unconfirmed).

After: skyrim-mods 12/12, best-pie 8/8, 4 rounds each, no repeats. The
corrections apply to the answer shown; the session keeps the model's words.

## 2026-12-28 - Web UI: layout repaired, and how far to trust an answer

Seen in screenshots at 1366 px and 420 px: the welcome panel never hid (its
`display` overrode `hidden`), the right side was cut off, phones were
unusable. Compared with the command line, source dates, "not cited", old
results and corrected spelling were missing.

- Layout: sessions, a scrolling conversation and a fixed form; below 760 px
  the sessions open from a button. Still plain TypeScript, no framework.
- Under each answer: "5 sources, 3 cited, searched 2 hours ago", warnings,
  cited sources with site and date, the others and all excerpts closed
  (`web/src/trust.ts`). Answers from the model alone say so.
- Lists and code are shown as such. Links open only http(s) addresses.
- The note said "Your data stays on your machine"; web searches do not.
- API: a failed model call returns 503 and says whether Ollama is running;
  blank questions return 400; each API request is logged with an id and time
  (`X-Request-ID`), which gives the middleware something to do.
- "What can you do?" is answered by the app. It had used a paid search.
- `npm run dev` passes /api to port 8765 and now listens on this computer
  only: with the proxy, listening everywhere would open the API to the network.

`npm test` and `npm run check` cover the formatting and trust rules.

## 2026-12-28 - Distances are words, and men's and women's records are separate

Joe asked "What is the fastest 8k ever run?" in the web UI and got the
women's record as the fastest ever. "8k" has two characters and was dropped
as too short: Wikipedia was searched for "fastest run", pages on speed
skiing and fast animals passed, and a running-records site (arrs.run, 22:01.1)
was filtered out for lacking "fastest" and "run".

- "8k", "8 km" and "8 kilometers" are one word, required on a page
  (`query_relevance.distances_joined`); miles likewise. In a question about
  the fastest run over a distance, the distance alone is the topic.
- When a source has both records and the question names neither, a note asks
  for both, labeled (`source_conflicts.separate_records`).
- Two cache faults hid the fix. A cached search filtered by newer rules
  still pointed at the file of the older ones; it is saved again now. And
  when the exact cache rejected a search, the related cache returned one
  provider's part of the same search; the same question is skipped there.
- `search_pie_*` also found files saved for "pie crust"; names must match
  whole now, and "_10" is newer than "_9".

fastest-8k, 4 rounds: 8/8 facts, 0 forbidden (its women's check was loosened
to allow a line break). One answer still gave an older men's record with a
wrong date. The relevance labels and the other 33 prompts did not change.

## 2026-12-28 - Sessions keep the corrected answer and its sources

A reopened session showed the model's uncorrected words, no sources, and
only the turns the model is given.

- After an answer is corrected, `answer_record.py` replaces the saved one and
  adds `details`: sources (excerpts cut to 600 characters) and how they were
  found. The model still gets role and text only. The command line does the
  same. If saving fails, the answer is shown and the failure logged.
- Replies the app gives itself (what it can do, clarifying questions, nothing
  found, no forecast) are saved as `display_only`: shown in the history, never
  sent to the model or summarized.
- `GET /sessions/NAME` returns the last 100 messages with `first` and `total`;
  `?before=N` returns earlier ones. The UI shows saved and new answers with
  the same code, and has a button for earlier messages.
- Tests use a temporary sessions folder (`conftest.py`).

Answers saved before today have no sources to show. Web-only results are
still not saved in a session.

## 2026-12-28 - Speed target

- On the dev box, half of new web questions are answered within 15 seconds,
  and half of those with a saved search within 10.
- A step that adds more than 2 seconds stays in the normal path only if it
  makes answers better.
- A speed change is compared on the same questions before it is kept, and
  dropped if answers get worse.

**Why:** a new search takes 13.1 s at the median, before the model starts
writing. Page discovery is 13.0 s of that; the wikis, Exa and Tavily together
take 1.0 s. The model then takes about 8 s, sometimes over 20.

**What it means:** with the search budget decision below, a typical new question should take about
10 s instead of 20 or more. That is an estimate, not a measurement.

## 2026-12-28 - Search budget: fast first, then saving

- **Fast mode**, while more than 500 paid searches are left this month:
  1. a saved search for the same question
  2. topic wikis and Wikipedia (free, under a second)
  3. one paid search, Exa or Tavily, whichever has used less of its budget
  4. page discovery only if there are still too few sources
- **Saving mode**, at 500 or fewer: today's order. Wikis, then discovery, and
  a paid search only when those find too little.
- The mode goes back to fast when the monthly budgets start again.
- "Left" counts to the providers' real limits, so the 500 includes our safety
  buffer.
- Both modes keep the rule of at most one paid search per search, and the 100
  Tavily searches held back for questions about current events.
- Test runs keep their own spending cap and use saved searches when they can.

**The numbers**

| | Real limit | Our cap | Used in December | Left to the real limit |
|---|---|---|---|---|
| Tavily | 1,000 searches | 950 | 121 | 879 |
| Exa, at $0.007 each | $10, about 1,430 | $9.50 | $0.31, 44 | about 1,385 |
| Together | about 2,430 | | 165 | **about 2,260** |

- Fast mode lasts about 1,930 searches a month, or 60 a day.
- Of the last 500, about 120 are the buffer we never spend, which leaves about
  380 for saving mode.
- A question split into parts can use up to three more paid searches.

**What it costs:** more of your questions go to Exa and Tavily. Today they get
a question only when the free sources find too little.

The 500 is one limit for both providers together, not 500 each.

**Built 2026-12-28** (`search_budget.py`; `paid_search_reserve`,
`enough_after_paid`). "Too few sources" is fewer than 3 once the paid search
has answered: waiting 13 s for a fourth or fifth source is not worth it.

Both modes on the same 20 web questions, new searches, 3 answers each:

| | Fast | Saving |
|---|---|---|
| Search, median | 1.1 s | 15.0 s |
| Search and answer, median | 13.1 s | 22.9 s |
| Within 15 s | 12 of 20 | 2 of 20 |
| Expected facts | 78 of 105 | 79 of 105 |

- The speed target for new questions is met. The one for saved searches (10 s)
  is probably not: writing alone took 11.0 s (9.6 s in saving mode, whose
  sources were shorter).
- The facts are equal overall: fast mode did better on four questions, worse on
  five. Its sources were more often known ones (FIFA, Google, NEJM) and less
  often small blogs.
- Discovery still ran for 2 of the 20: once with too few sources (15.8 s) and
  once for a question no search could answer.
- Cost: 20 paid searches, all by Exa, $0.14. In saving mode 13 of the 20 would
  have paid as well, after waiting for discovery.

## 2026-12-28 - Common Crawl is not used to find answers

- Do not use Common Crawl to find or read pages for an answer.
- Keep its site rankings as an idea for judging sources, to be tried only if
  source quality becomes the main problem.

**Why:** Common Crawl is a public archive of about two billion pages per
crawl. It cannot be searched by words, as far as its documentation shows: its
index is looked up by web address. To use it we would need to know the page
already, or build our own search index from hundreds of terabytes. Its pages
are also weeks or months old.

**What could help:** it publishes rankings of web sites by how well other
sites link to them. A cut-down copy on this computer could be checked
instantly, with no question leaving the machine. The limit is that well linked
is not the same as reliable: big social sites rank high too.

**Effect:** replaces "use Common Crawl as discovery inputs" in the todo list
and the last sentence of the 2026-12-21 Retrieval order decision.

Sources: [index server](https://index.commoncrawl.org/),
[index format](https://commoncrawl.org/cdxj-index),
[August 2026 crawl](https://commoncrawl.org/blog/august-2026-crawl-archive-now-available),
[site rankings](https://commoncrawl.github.io/cc-webgraph-statistics).
Read through search summaries, not the full pages.

## 2026-12-28 - Prompts stay in local_ai_search

- `local_ai_search` owns what the model is told about web sources: the prompt,
  the notes on dates and conflicts, and corrections to the answer.
- `local_ai` owns running the model, sessions, history, and removing invalid
  source numbers.
- `local_search` owns finding, filtering and saving sources.

**Why:** the 2026-12-21 decision gave prompts to `local_ai`, but everything
since was built in `local_ai_search`. It works there and is tested. Moving it
is a lot of work that you would not see in the answers.

**What it means:** the tasks in Phase 2.3.0.2 that move prompts are closed.
The one that sends all calls through `adapters/` stays; eight files still go
around it.

## 2026-12-28 - When sources are enough

**Decision** (the 2026-12-21 proposal, with one change)

- A page counts only if it is about the question.
- With fewer sources than wanted, answer from them and show a warning.
- When a new search fails, older saved results may be used, with a warning.
- **Changed:** when a web search finds nothing, say so. Do not let the model
  answer from memory.

**Why the change:** with no sources the model made things up, such as Vladimir
Putin being a playable ruler in a game.

**Not built yet:** a search that found too little is still reused for 24 hours.

## 2026-12-28 - Which sources to trust

**Decision** (the 2026-12-21 proposal, as built)

- English only by default. Other scripts and other-language Wikipedias are
  dropped.
- Social media, content farms and AI chat sites are blocked by a list.
- Quora is used only after others, and Wikipedia goes first among equals.
- At most two pages from one site.

**For later:** put Reddit below others too, and prefer official and primary
sources in general.

## 2026-12-28 - Built for small models

**Decision** (the 2026-12-21 proposal, with what we learned)

- Every choice is judged by how well the small model (qwen2.5:3b) uses it.
- Give it few sources, best first.
- Put important notes right beside the question. It ignores general rules.
- Whatever must always hold is done in code, not asked for in the prompt.

**Tabled:** checking that an answer agrees with the sources it cites.

## 2026-12-29 - Follow-ups are completed from the conversation

"how many cities were burnt?", after "tell me about shermans march to the
sea", was searched as written and answered from a ruin in Iran. Of 96 logged
questions, 12 were answered with the conversation in view, and none was
searched with it.

- Before a web question is routed and searched, `local_ai/followup.py` asks the
  model to name its subject, from the last three questions and the start of the
  last answer (without code). Code decides whether to use it: the rewrite must
  keep the user's words and question word and add only words that the
  conversation has. Otherwise the question stays as written.
- The completed question is searched and answered. The session keeps what the
  user typed, and `understood_as` with the answer; the UI, the command line and
  `trace` show it.
- After a pause of `followup_max_age_minutes` (120) nothing is completed.
- With sources in the prompt, the model sees the last four messages, 600
  characters each. The model's memory is 4096 tokens and the sources take about
  half.
- `summarize` no longer deletes messages. It kept the last 8 of a session.

**What outranks what**, now next to the question for follow-ups
(`conversation.py`):

1. the user's newest message, corrections included
2. the sources, for facts
3. the conversation, for what the question is about
4. the model's own knowledge, for what is left open

The order of 2026-08-17 was only written down; the code had fixed routes and
the rule "sources first, then your own knowledge". Other questions carry no
conversation, and their prompt is unchanged.

Tried on 22 made-up turns: 10 of 13 follow-ups completed, 9 of 9 new topics
left alone, about 1.6 s each (3 s in the app, with its start). The kinds of
examples in the prompt mattered most: with five similar ones, 5 of 13. Not
completed: "the one in Alabama", "now in rust", "no, I meant the movie".

Not built: answering from the last answer without a search.

## 2026-12-29 - Where an answer's time goes is logged

- `answer.timing` (local_ai_search): understanding a follow-up, finding
  sources, model answer, and the whole.
- `ollama.chat.ready` (local_ai): loading, reading and writing, in time and
  tokens, as Ollama counts them. No question or answer text is logged.
- `local-ai-search timings [--days 7]` reports the median and the slowest tenth
  of real answers; evaluation runs are left out.

## 2026-12-29 - "4th", "fourth" and "four-dimensional" are one word

"what is the 4th dimension?" was answered from a song and a database program,
in 30 s. Wikipedia's "Four-dimensional space" and five of five Exa results
(energy.gov, Science Focus) had been found and dropped, because they do not
say "4th". The follow-up "how might that look to someone who lives in a 3d
world?" was searched as written and answered about depth perception.

- A count of dimensions is read as one word, however it is written
  (`query_relevance.distances_joined`): "4D", "4th dimension",
  "four-dimensional". The 186 labeled results are judged as before.
- "3D" now counts as a topic word; it was too short to count.
- The rewriter has an example for "how would that feel to ...". If the model
  still leaves "might that", "did she" and the like unchanged, code adds the
  last topic: "(about: 4th dimension)". Not for "it" or "they", which often
  point at nothing. 26 of 28 made-up turns come out right.
- A saved search with fewer than 3 results is repeated
  (`MIN_SAVED_RESULTS`), so a better filter reaches it. The provider cache
  usually answers, without a paid search.

## 2026-12-29 - A remark is answered, not searched

"I preferred Othello. I thought his interactions with Iago were very
interesting ..." was searched whole and answered "found no pages". "you have
to take a shot to score a goal." got the rules of water polo.

- `intent_gate.is_remark`: a sentence that starts with a pronoun, asks nothing
  and requests nothing goes the new route `conversation`: no search, no
  rewriting, the last four messages and a short prompt of its own
  (`conversation.REMARK_PROMPT`). About 5 s instead of 11 to 22.
- Any doubt means a question ("I want ...", "I'm looking for ...", "my laptop
  won't turn on"). Of 121 past questions, 3 are remarks, all rightly.
- Known limits of qwen2.5:3b here: it takes sayings literally, and when told
  that it was wrong it agrees too easily.
- "their", "its", "his" and "her" point back when the question names no owner
  before them. "tell me about their cognitive functions." after the INTP was
  searched without a subject and answered with the INTJ's functions; now all
  four sources are about the INTP and the order is right.

## 2026-12-29 - Shorter answers: tried, not used

The 29 questions of the 2026-12-27 run on their saved sources. A note next to
the question asked for less. First round: one answer per question and version;
second: two.

| | Facts | Forbidden | Uncited | Median |
|---|---|---|---|---|
| current | 49 of 62 | 2 | 1 | 9.4 s |
| at most 120 words | 42 of 62 | 1 | 4 | 4.9 s |
| no headings, no summary | 49 of 62 | 1 | 5 | 7.9 s |
| current, second round | 99 of 124 | 4 | 4 | 10.6 s |
| no headings, no summary, reworded, above the citation reminder | 96 of 124 | 5 | 5 | 8.7 s |

A word limit halves the time and loses facts. The milder note wrote only 4%
fewer words in the second round and found no more facts, so the prompt stays.
Other questions were asked on the same graphics card during the second round:
its times are rough.

## 2026-12-29 - "any with a baritone sax?" is about the ska bands

Asked after "anything after 2000?" about ska bands, it was searched as written
and answered with jazz players: the model's completed question was refused
(`new_words`).

- A question that opens with "any with", "which of them", "the one in", "what
  about" and the like gets the last topic added when no rewrite is used, as
  "that" and "their" do; without years and "popular", which pages lack.
- Only words the user typed are spelling-corrected. "ska", added from the
  conversation, was searched as "skate".
- "sax" and "saxophonist" match "saxophone". The 186 labeled results are judged
  as before.

33 of 33 made-up turns come out right. The replayed question names Tokyo Ska
Paradise Orchestra and its baritone saxophonist, from their own site.

## 2026-12-29 - Settings for speed: two rolled back, graphics layers measured

Tried in `config.ini` and put back:

- `sub_question_min_sources` 2 (3): saved 9 to 20 s on two questions, and lost
  their best sources (the page on where the Charles V quote comes from; the
  study of talking to horses).
- `discovery_max_seconds` 8 (15): never reached in 15 questions, so no gain. In
  the logs of 2026-12-24 a good part of the useful pages came after 10 s.

Layers of qwen2.5:3b on the graphics card (GTX 980, 37 in all), same prompt of
1,309 tokens, 110 tokens written:

| Layers | Writing | Reading | Card memory left |
|---|---|---|---|
| Ollama decides (now) | 19 tokens/s | 3.3 s | 389 MiB |
| 32 | 21 | 3.2 s | 292 MiB |
| 34 | 23 | 3.1 s | 196 MiB |
| 36 | 27 | 3.0 s | 94 MiB |
| 37 | 31 | 3.0 s | 94 MiB |

37 loaded three times in a row and read a full 4,096-token prompt. It is the
same model, so answers should be as good. In use since the same day (next
entry).

## 2026-12-29 - All of the chat model on the graphics card

`[ai] chat_gpu_layers = 37` goes with every request to the chat model, so the
follow-up check, the search plan and the answer share one loaded model.

The 29 questions of the 2026-12-27 run on their saved sources, three answers
each:

| Layers | Facts | Forbidden | Uncited | Median | Slowest |
|---|---|---|---|---|---|
| 32 | 148 of 186 | 6 | 5 | 10.2 s | 45.2 s |
| 37 | 147 of 186 | 6 | 5 | 6.3 s | 26.1 s |

Part of the 32-layer run shared the card with other questions, so its times are
somewhat high. Before, normal questions had fewer than 32 layers.

- Beside the desktop and two browser windows (about 420 MiB together) some
  50 MiB of the card stay free.
- When Ollama answers with a server error (the model did not load, or
  crashed), the request is sent again with Ollama deciding, and so are all
  requests of the next 10 minutes (`runtime.GPU_PAUSE_SECONDS`; logged as
  `ollama.gpu_layers.fallback`). A forced out-of-memory failure cost 3 s and
  was answered.
- `seeded_gpu_layers` is 37 too: another number would load the model again
  between an evaluation and normal use. Compare evaluations with older ones
  only with that in mind.
- `OLLAMA_GPU_OVERHEAD` in the Ollama service stays: it protects other models,
  and the way back relies on it.

## 2026-12-29 - Pictures

Asked "pictures please", the chat model wrote two picture links; one address
does not exist, and the page showed neither. Pictures now come from code:

- **Beside an answer:** the main picture of up to three Wikipedia articles
  that the answer cites and that its question or text names. The lookup (two
  requests, about 0.5 s) runs while the model writes.
- **When asked for** ("pictures of X", "pictures please"): up to six from the
  article on X, without the model and without a web search (about 1 s). When
  Wikipedia has none, the reply says so and lists pages found by a search.
  "Pictures of it" means the last answer's picture, or else the last
  question's topic; the model had picked an older one.
- **Only freely licensed pictures** (Wikimedia Commons), with maker, license
  and a link to the file page. Pepe the Frog therefore has none: Wikipedia
  shows him under fair use. SVG files are left out (logos, icons, flags).
- An article's other pictures are used only when their file name has the
  subject: Pepe's article has two of demonstrations. A short list of words
  (mating, skull, dead, ...) leaves out some unpleasant ones, by name only.
- The browser loads them from Wikimedia, which sees the reader's address, as
  when opening the page there. Off: `[wikipedia] pictures = false`.
- Picture links written by the model are removed from every answer.
- Not used: searching Wikimedia Commons, which answered "too busy" and then
  refused; pictures from other sites, whose licenses are not known.

## 2026-12-29 - "Either phone", topics behind a question, old products

From a conversation about phones and one about an abacus:

- **"are there known issue with either phone?"** The model completed it with
  both names; the check refused it because "phone" was gone. The noun after
  either, both, neither, each, these, those, "the other" and "the two" may
  now be replaced by names.
- **"is that base 16? (about: abacus)"** found no page on abacuses: a page
  had to have "row", "base" and "abacus". With a topic behind the question,
  it needs the topic and any one other part. A title alone is not enough
  ("Ska bands" for "any with a baritone sax?"). The topic is passed on as it
  is; "row base abacus" was made from the whole question before.
- **A Nokia Lumia 1020 (2013) as an upgrade for a Pixel 8.** For advice on
  what to buy, a page goes when it says that a product was released and names
  no year of the last four, unless the question names the product or wants
  something old, or nothing else is left (`source_dates.old_product`).

Checked: 37 of 37 made-up follow-ups; of 2,311 saved results only those of
the abacus question changed; no evaluation question counts as buying.

### Claims that no source has: a test

"Arrested for DUI multiple times", with one arrest in the sources. Three ways
to spot such claims in code, on 1,898 saved answers with their sources:

| Looks for | Flagged | |
|---|---|---|
| "multiple times", "several arrests", "repeatedly" not in any source | 2 | that claim, and one harmless "repeatedly" |
| numbers in no source | 727 | mostly list numbers, sums, rounding |
| names in no source | 508 | often headings and joined words |

Only the first is precise enough to use, and it covers few claims. Asked
eight more times on the same sources, the model never repeated the claim. Not
built.

## 2026-12-29 - Misspelled names, remarks about facts, and burns

From Joe's Odyssey and coffee conversation.

- **"what is the oddesey about?" found no pages.** The search engine had
  found five on the Odyssey; all were dropped, since none has "oddesey". When
  every result of a provider is dropped, a word that is in no dictionary and
  on none of the pages takes the close spelling that the titles of two sites
  share (`local_search/title_spelling.py`). No extra search. On 6,760 pairs
  of a saved question with another question's pages, nothing was corrected.
- **"So i don't need genetic modifications to protect me" was answered
  "That's correct ... generally safe".** A source gave 30 seconds at 55 C and
  5 seconds at 60 C for a third-degree burn. In three tries each, the model
  still agreed with the sources in the prompt, and told to say "Not quite"
  when the remark did not fit, said so to everything, thanks included. So
  code decides (`safety.py`): when no source calls it safe, it says so and
  gives the closest figures.
- **Other conclusions** ("So they were invited by Penelope.") are asked as a
  question against the last answer's sources, which are kept whole in
  `data/local_ai_search/evidence/last_answer_*.json`. As a remark the model
  agreed with this one every time; as a question it did not.
- **Figures closest to the question's** (`source_figures.py`, temperatures
  and weights) stand next to the question, table rows with their column
  names. For a question about harm they also open the answer, since the model
  left them out, and once quoted a table row it had made up. When a source
  has a burn time at or below the temperature, code gives the whole answer.
- **"will that burn my skin?"** became "will the optimal temperature for
  coffee burn my skin?" in a replay, and the answer was that it would not.
  Code now puts the last answer's temperature in place of "that".
- **"lol" and "that's all i can think of"** get one short sentence. Any
  question in it is removed.

Limits: the checks know burns, doses, poison and the like by their words, and
"safe" by its word. Claims in other remarks are as good as the model.

## 2026-12-29 - Progress and Stop (web UI step 4)

While a question is answered, the page says what is happening ("Searching
the web...", "Writing an answer from 5 sources...") and for how long, and Ask
is replaced by Stop. The page makes up an id for the question, asks
`GET /queries/{id}` for the stage, which is answered when it changes, and
stops it with `POST /queries/{id}/cancel` (`question_run.py`).

- **The model is ended at once.** Its caller, the `local-ai` process, is
  terminated; Ollama then stops writing. In a real browser the page was free
  again in under 0.1 s and the graphics card idle within a second.
- **A search is not ended, only no longer waited for.** It may be paid
  already: it is counted, and its pages are saved for the next time.
- **A stopped question leaves nothing in the session**, and stays in the box.
  Once an answer is being saved, a stop is too late and the answer is shown:
  otherwise a question could stay behind without its answer.
- **Not chosen:** showing the answer word by word. Code still corrects the
  answer after the model has written it (safety, repeats, citations), so the
  reader would see text that is then taken back.

## 2026-12-30 - Checkpoints: where an answer goes wrong

"How about books written in the 21st century" was answered with seven titles
that were in none of its sources, two with the wrong author, each with a
source number. The logs told how the question was understood and what was
searched, but not what the model had to go on, what it wrote itself, or
whether its sources said so.

- **Every answer the model writes from web sources is checked**
  (`source_check.py`): are its names, quotes and numbers in the sources, and
  in the source it cites? Code only, a few milliseconds, no model call.
- **Each step is kept** (`checkpoints.py`): the exact source text, the
  model's words, and the text after each correction, one file per answer in
  `data/local_ai_search/checkpoints/`. `local-ai-search trace "<question>"`
  shows one answer; `local-ai-search checks` adds up the last days and lists
  the worst answers. A deleted file is no longer counted.
- **A likely cause is named**: the page text (under half of the space for
  sources was filled), the model, or our corrections. It is a guess.
- **`eval-answers` counts the same**, next to the expected facts.
- On 63 saved answers since 2026-12-26: 358 claims, 24 in no source (16 of
  them in the books answer), 27 cited to the wrong source, 155 without a
  citation.
- **Nothing is changed in the answers yet.** What to do about a claim that
  fails comes after better page text, so its effect can be measured.

Limits: a real name used for the wrong thing passes. General knowledge
missing from the sources ("Trojan War") is reported. Citation marks that
`local_ai` removes as invalid are gone before the model's words are kept.
Follow-up remarks and answers written by code are not checked.

## 2026-12-30 - The list itself, for a question that asks for one

The books answer above had the right four pages and only their introductions.
The saved search files stay as they are: they keep searches from being paid
twice, and the model still reads short excerpts, never whole pages. What
changes is what goes into the excerpt.

- **More questions count as asking for a list**: "books written in the 21st
  century", "which mods add ...", "the tallest mountains", not only "best" and
  "popular" (`ranked_lists.asks_for_list`).
- **More lists can be read**: tables with column names, "1" and "Wolf Hall" in
  separate headings, "#1 The Specials", and as many headings as the title
  announces. At most three pages, at the same time, robots.txt followed, 5 s
  each instead of 8.
- **The names stand next to the question as finished lines** ("- Wolf Hall by
  Hilary Mantel (2009) [3]"). With "[3] lists: ..." the model described the
  lists or copied that line as it was. Opinion questions keep their old note.
- **Code completes a short list.** With every wording tried, one try in four or
  so named a single book. An answer that names fewer than five gets more names
  from the list it used, under "More from the same list:", but not for
  "which ..." questions, which may have one answer. An uncited remark after
  the list is removed: it said that some books were from earlier centuries.
- **Measured** on the same search results, two answers each, books, mountains,
  rivers and operas: 14 of 78 names, quotes and numbers were in no source
  before, 1 of 118 after. With the finished lines (books, ska bands, mountains,
  rivers): 0 of 95, and the answers are lists. Reading pages took 0.3 to 2.5 s,
  and nothing for other questions.
- **Not done**: keeping the full pages, and a summary of each site. A summary
  would be written by the same small model, before the answer starts.

Limits: sites that refuse programs (nytimes.com) keep their excerpt. Plain
headings on a page that announces no number are not read as a list. A table
about something near the question can be taken (mountains of the solar
system). A question answered from evidence saved in the last 24 hours gets
the list only after that.

## 2026-12-30 - One whole recipe, copied by code

"How do i make chocolate chip cookies?" took 33 s and gave a recipe mixed from
three sources, with butter and sugar in the steps but not among the
ingredients. Two of its sources had a complete recipe.

- **Most recipe pages carry the recipe as data** (schema.org Recipe): name,
  ingredients with amounts, steps. For "how do i make/bake/cook X" and "X
  recipe", up to four pages are read at once and the first one with a whole
  recipe for that dish goes first (`local_search/recipes.py`). "Homemade Chili
  Seasoning" is no recipe for chili.
- **Code writes the answer** (`recipe_answer.py`), as the page has it, with the
  site named and the other recipes listed. The model is not asked: nothing
  can be mixed or left out, and the cookies took 2.8 s.
- **Without such a page the model gets one source only**, the one with the most
  amounts. Told not to mix recipes, it still made pancakes from three.

Limits: sites that refuse programs (allrecipes.com, seriouseats.com) cannot be
read. "Note 1" in a recipe points to its page. A wish the recipe's name does
not mention ("without eggs") goes to the model.

## 2026-12-30 - The check learns amounts and gaps

It called the mixed cookie recipe clean. "2 1/4 cups" was skipped as a "2" and a
fraction, and nothing looked for what was not there. Now also reported:

- **amounts with their unit**, however written ("2½ cups", "2 and 1/2 cups"),
  against the cited source
- **ingredients that the steps use and the list lacks**, for common foods
- **answers that cite none of their sources**: "what if i would like to run on
  my hands?" found a rock band and a slang word, and was answered from memory

An amount cited to two sources passes when one of them has it.

## 2026-12-30 - A choice gets one sentence and the sources' words

"Do i chill the dough before or after put in on the baking sheet?", asked after
the cookie recipe, got a page on three kinds of cookies and no answer.

- **The model writes one sentence, code adds the sources' own** (`choice_quotes`
  and `choice_answered` in `source_conflicts.py`): for "before or after", and
  for "should i ... X or Y", when two sources or more have a sentence with
  nearly all that was asked. Told to choose first, the model did in every try,
  but its explanation turned the advice around in one of four.
- **"The dough" is known from the last answer** (`followup.py`): a question that
  says "the X" and shares most of its words with the last answer gets that
  answer's subject. Of 561 saved questions, only this one matches.

Limits: when fewer than two sources answer the choice directly, the model
answers as before ("should i use butter or oil?").

## 2026-12-30 - No recipe is written by the model

"How do i bake bread?" was blended from five pages of general advice, with no
yeast. With one source only, the rule from this morning, the model added "1
packet of active dry yeast [5]" to a page that has none. Changed:

- **One more search when no page has a whole recipe**, for "bread recipe".
  Bread: a complete recipe in 5 s. It is a paid search, only in this case.
- **All five pages are read**, not four: rice had its recipe on the fifth.
- **The plainest kind of the dish goes first**: white bread before banana bread.
- **Still none: code quotes the fullest source** and says that parts may be
  missing. This replaces "the model gets one source only".
- **Names of sections are kept**: stove, oven and microwave were one method.

The model still answers when no source tells how to make it.

## 2026-12-30 - Code corrects source numbers and removes made-up figures

"How many engineers are in the US?" gave the figures of source [5] and cited
[1] and [3]. "How much do they make?" added "to over $180,000", which no
source has. The check saw both; now `answer_repair.py` acts on it, sentence by
sentence, for web answers:

- a cited source with none of the statement's names and numbers is replaced by
  the one source that has them. Several candidates: left alone.
- a sentence with a number in no source is removed; only its last part when
  the rest is right ("$49,782, up 1.04% today ~~and up 6.53% this week~~").

On 302 saved answers: wrong source numbers 77 to 11, claims in no source 58 to
48. The names among those stay: a name may be common knowledge. Kept too:
rounded figures (within 2%), dates next to today, calculations that the
question asks for, and example numbers in a how-to. Without these exceptions
the abacus and credit card answers lost their steps.

Limit: a number that is in a source but means something else is not seen.

## 2026-12-30 - An answer that cites nothing says so

"What if i would like to run on my hands?" found a rock band and a slang word;
the model wrote a training plan of its own, with nothing to tell the reader.

- **A sentence that a source also has gets that source's number**: three
  quarters of its words in one sentence of the source, with its numbers and
  names, or a quote. "The capital is Canberra" was only missing its number.
- **When none has, the answer opens with a notice** that no page backs it up
  directly. Of 1,002 saved answers 34 cited nothing, and few get the notice.

With both corrections 432 saved answers keep 706 of 707 expected facts.

Limit: one stray citation is enough to go without the notice.

## 2026-12-30 - "I use kelvin" converts the last answer

It was taken for a remark, and the model replied that kelvin is useful in
science. A message that only names a unit of temperature ("I use kelvin",
"what is that in celsius?") now gets the last answer again with that unit
behind each temperature, worked out by code in 0.1 s (`temperatures.py`).

Limits: temperatures only, since how many grams a cup is depends on what is in
it; and the choice is not remembered for the next answer.

## 2026-12-30 - A follow-up looks in the last sources first

"How many of them are out there?", after how someone gets an Iron Cross, was
searched, found wall decor and pipe fittings, and got "no count exists". A
source of the answer before said 5 million were issued in the First World War.

- **A follow-up with a figure or date as answer** (how many, how long, how high,
  when) is answered from the last sources when a sentence there has it: a count
  right before the thing counted, or a duration, length or year in a sentence
  with the question's words. That sentence goes beside the question
  (`last_sources.py`). No search is made or paid.
- **Anything else is searched as before**, as is a question about now. Of 20
  saved follow-ups two match, both rightly: the crosses, and how long
  Bannister's record stood.
- **A name gets what it is**, when it must be searched: "who designed the Iron
  Cross? (about: military decoration)", from the encyclopedia page of the last
  answer. Not for people and pictures.

## 2026-12-30 - Numbers belong to something

"School-age (6-13 years): 9-11 hours [3]" passed the check: source [3] has "9-12
hours" and "11-14 hours". "Engineers in general earn $125,040" passed too: that
is the source's figure for electrical and electronics engineers.

- **A range is found as a range**, and ages count as amounts. When one source
  has the whole statement, it is the one cited: the sleep answer now cites [5].
- **A figure from another row goes**: when a source's table or "name : figure"
  list has the subject of the sentence with another figure, and this figure
  under another name. In 1,092 saved answers it never fired, so it costs
  nothing; it removes the salary sentence.
- **Tried and dropped: comparing the words around every number.** Of about 30
  numbers it flagged in 176 answers nearly all were right ("83 milliseconds"
  against "time to first token").

Still not seen: a statement without a number said of the wrong thing ("the
Military Merit Cross was awarded without regard to rank").

## 2026-12-30 - One citation does not make an answer

The second try at "what if i would like to run on my hands?" cited [1] once in
nine sentences, and so got no notice.

- **An answer with little of it in its sources opens with a notice**: four
  statements or more, and under a quarter of them with a name, a number or 40%
  of their words in any one source. Citations do not count.
- Counting citations instead marked good answers on TCP and Python: they
  paraphrase, and cite once per heading. By words, 1 of 1,092 saved answers is
  marked wrongly, and both hands answers are caught.

## 2026-12-30 - A figure is quoted, not retold

Right numbers were said of the wrong thing: a median for engineers that "includes
all occupations", "all 46 presidents". Code finds a number in a source, but not
what the model says about it.

- **For a question about a figure the model writes one sentence, and code quotes the
  sources below it**, as for "before or after". A figure or name that the quote
  lacks drops the sentence.
- **The model sees one quote.** Given all of them it joined two that count
  different things ("33 of 45 presidents had pets", said of dogs).
- **When no two quotes share a figure, the answer says that the sources differ**
  or do not all count the same.
- **Any doubt means the old way**: the sentence must name what was asked about and
  say what the figure is ("tall", "population").

Compared on 20 saved questions, two tries each, with the same sources: 1.8 s instead of
8 s on average for the first try, longest 2.7 s instead of 13.6 s. On the five with checks, expected
facts 12 of 14 instead of 10, forbidden claims none instead of 3. The old answers also
had a rock band's members needing more sleep. Of eight new questions, searched for
this, seven got such an answer; "how many teeth" went the old way.

Cost: less around the answer (why, by age) unless a source has it in the quoted
sentence or table, and a page about something else with the same name is quoted
faithfully (wrought-iron crosses).

## 2027-01-01 - The chat model stays loaded

Four questions of 2026-12-31 took 11 to 29 s. In two of them about 7 s went to
loading the model: Ollama unloads it after 5 minutes, and both times it first
failed to fit on the graphics card and was loaded again.

- **It stays for 30 minutes** after each request (`[ai] chat_keep_alive`).
- **The page has it loaded when it opens** and when the question box is used
  after 5 minutes (`POST /model/load`, `local-ai load`). A load that fails does
  so before the question, not during it.
- **All layers or Ollama's choice, nothing between.** Measured again: 37 layers
  write 30 tokens/s, 35 write 21 to 23, and Ollama's choice 19 to 20, so a try with
  a few layers fewer would gain little.

Cost: the card of 4 GB is nearly full for as long (about 80 MB stay free).
Another program that uses the same model without `keep_alive` sets the time
back to 5 minutes.

## 2027-01-01 - A typo of a word that is also spelled right

"Was there a president that was elected president and vice presidemt?": the
model was asked about "presidemt" and kept it. Every topic word must be on a
page, so all five results of a paid search were dropped, and a plan with two more
searches followed, about 7 s.

**A word that is one letter away from another word of the question is that word.**
Code decides it, without the model. Not for words under six letters, for another
ending ("boomers", "boomer"), or when two words are as close. In 295 saved
questions with 37 unknown words it changes this one only.

## 2027-01-01 - The answer is shown while it is written, as a draft

Changes "Not chosen" of 2026-12-29 (Progress and Stop). Nothing was shown until the
answer was complete, so the whole wait felt slow. Code still corrects the answer
afterwards, so the text is marked as a draft that may change, in a dashed box, and is
replaced by the checked answer.

- **Questions about harm show no draft**, nor do short replies that may lose a
  sentence: someone may act on a draft that wrongly calls something safe.
- **What is saved and checked is the same as before.** `local-ai chat --drafts`
  prints each piece as a JSON line, then the checked answer. `GET /queries/{id}`
  gives the draft to a page that asks for it (`drafted`). The command line and the
  evaluation do not use it.
- **An answer that breaks off is an error**, not a short answer.

In a real browser, with saved sources: the first words after 4.7 s, the checked answer
after 7.2 s.

## 2027-01-01 - Pictures of the name just given, and shares as quotes

- **"Can I get a picture?" is about the name the last answer gave**, when the question
  before it asked for one ("who", "which", "any", "was there a"). After "any vp and
  president twice?" it searched for "president twice". The name must be said to be the
  answer ("Richard Nixon was elected", "written by George Eliot"): the first
  name alone gave "U.S. Army" and "Holy Roman Empire" on saved answers. Lists and
  single names ("Cleopatra") go the old way.
- **"What percent of ..." gets one sentence and the quotes**, like other figures. The
  percentage must be of the thing asked about, and of the group: a first version
  led with boomers' 51.7% of the nation's wealth for their share of property.

In a real browser, five such questions, four of them new: four got the new style, in
5.3 to 8.8 s. "What percentage of people are left-handed?" went the old way (10.9 s).

Limits: a less reliable page can lead ("70 percent of the human body", with the USGS's
60 quoted below it). "Real estate" is not read as "property".

## 2027-01-01 - "The only" and "the first" need a source that says so

"He is the only person who has been both Vice President and President": fifteen
people have. The source says "elected twice as" both; the model left the
condition out. No name or number was wrong, so no check noticed.

`record_claims.py` looks at "is the only ..." and "became the first ...". A source must
say "only" or "first" of the same thing, of the same person, and without a condition that
the answer lacks ("twice", "sitting", "American"). Otherwise:

- a claim at the end of a sentence (", making him the only ...") is cut off
- or the source's own sentence on the same person takes its place: According to [1]: "..."
- or the sentence goes, but never the whole answer. "He ..." after it gets the name; when
  that cannot be done, the sentence stays with "(none of the pages I found says so)"

The first version quoted a sentence on John Tyler in place of one on George Bush, and so
made the next one, "He presided over the vote count", false. Only a run in the browser
showed it.

Not checked when the question asks for the first or the only one: sources say that
in many ways. **Tried and dropped: "always", "never", "no one", "unique".** In the
answers they are ways of speaking ("UDP headers are always 8 bytes").

Measured on 2,198 answers: 2,129 saved ones, and 69 written for this from saved sources.
Of 55 different such statements 47 stay. Of the 8 changed, four were false: twice the one
above, "John Adams ... after the death of his predecessor" (John Tyler in the source), and
Bush as the first sitting vice president elected president (the first since Van Buren).
Three true ones were replaced by the source's sentence, and one probably true remark
was cut ("the only black driver to achieve this feat"). The rule was adjusted on these
answers, so the next ones may differ.

Limits: "the largest", "the most" and false statements without such a word pass, and a
source that is wrong is believed.

**A source's number that starts a sentence stays there**: "[2] provides additional
context" had lost its subject. In the saved answers this concerns 26 lines.

## 2027-01-02 - A yes/no question gets yes or no first, when a sentence shows it

"Was there a president that was elected president and vice president?" got
paragraphs on one of them, and no yes. `yes_no_answer.py` takes the sentences of the
sources that have at least three quarters of the question's words (with their page's
title), and the model decides from those alone, twice: which sentence and yes, no or
"not said", then that sentence by itself. Both the same: **Yes.** According to [1]: "..."
Otherwise the question is answered as before.

**Tried and dropped: telling the full prompt to begin with yes or no.** Of 31
questions 8 were wrong; it wrote "No [1] The sources do not say" and "Yes, [3] Hicham El
Guerrouj holds the record" for whether Roger Bannister still does.

Measured on 118 questions written for saved sources: 53 got yes or no, all right; 47 that
have an answer got none, and all 18 that the sources cannot answer got none. The rules
were adjusted on these questions. An earlier version had 22 right and 0 wrong on 40 that
it had not seen.

- The second look is worded by the answer: loosely it says "no" too easily, strictly it
  rejects "Ollama runs on llama.cpp" for a yes.
- Without the rule on words it was right with quotes that show nothing: "Roger Bannister
  thought otherwise", for whether he was British. A few weak quotes remain.
- Time, with another program using the model: about 3 s, against 3 to 8 for a full answer. A question
  that ends without a decision takes up to 3 s longer than before.

Not for judgement ("bad for you"), safety, what changes ("still", "are people ..."), "or", or
questions on the user. The question that started this gets no decision: no sentence found
says "elected" of both offices.

## 2027-01-02 - "How about X?" finds its pages, and a source's judgement comes first

"What are some good browsers for privacy?", then "how about chrome?" took 45 s. A page had
to have "chrome", "browser" and "privacy" in one passage: Google's page on privacy in Chrome
was dropped with three others, and 15 s went to finding new ones. Now a page needs the thing
asked about and any one word of the topic. Replayed: the search step took 1.3 s, not 17.5,
and the answer 16 s (with the model less busy, so not all of that is the change).

The answer also began with what Chrome does well, though a source ranked it least private.
The completed question now keeps that a good one was asked for ("about: good browsers
privacy"), and `verdict.py` puts a source's judging sentence first: According to [3]: "Safari is the most
private of them, and Chrome the least."

**Tried and dropped: asking the model for the verdict.** On six such questions it made up a
warning about eggnog, ranked Safari among the least private, and said that Linux Mint was not recommended.

Quotes were tried on 32 items with saved sources: 12 got one, each about the right item. The first version
took praise of LibreWolf "for ditching Firefox's data collection" for Firefox. Without such a
sentence nothing is added.

Limit: in the replayed answer the model wrote that Tor Browser has "end-to-end encryption", which is in
no source and false. No check looks at features.
