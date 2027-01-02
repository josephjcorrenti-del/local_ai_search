# local_ai_search TODO

## Now

The short list, reviewed 2026-12-28. Details are in the sections below.

1. Conversations (follow-ups are completed since 2026-12-29). Next: answer from
   the last answer without a search ("which need to be compiled?"); short
   turns still missed ("the one in Alabama", "what about other presidents?").
   "who invented the telescope?" stops at one Wikipedia page, whose opening
   names no inventor (2026-12-29).
   After "found no pages", a nudge ("just guess") should get the model's own
   answer to the question before it.
2. Web UI step 5: sessions and workspaces (step 4, progress and cancel, done 2026-12-29).
3. Before opening the API to the network: decide on authentication.
4. About 2026-12-30: review the paid search rate, Exa and Tavily together (fast mode
   pays for nearly every new question).

Accuracy, started 2026-12-30: checkpoints for every answer, the lists on pages
for questions that ask for one, whole recipes, amounts in the check, and direct
answers to a choice, corrected source numbers, made-up figures removed, and a
notice on answers that cite nothing, and one sentence with quotes for a question
about a figure (all done). Next: such quotes for records and dates ("the fastest 8k");
"Engineers : $108,620" in a run of names and figures is not read as a table; a list written inside a
page's text (seven running shoes, one named); names in lists that no source has;
a statement without a number said of the wrong thing ("the Military Merit Cross
was awarded without regard to rank", said of the Iron Cross).

Tabled 2026-12-28: validation. That is confirming the six new evaluation
questions, and checking answers against the sources they cite. Example to
start from: "who was kit Carson?" said he resigned in 1864 over the Long
Walk with Carleton; source [3] says his resignation in 1863 was refused.

## Performance

Measured from the logs of 2026-12-27 and 28, on the dev box (GTX 980 4 GB,
qwen2.5:3b):

| Part | Median | Slowest tenth |
|------|--------|---------------|
| new web search, whole (60 searches) | 13.1 s | over 16 s |
| - of which page discovery | 13.0 s | 15 s, its limit |
| - of which wikis, Exa and Tavily together | 1.0 s | over 1.7 s |
| model call (1,191, mostly evaluation runs) | 7.7 s | over 21 s |

Three web UI questions took 11.5 s (saved search), 22.9 s and 35.6 s.
Discovery added results to 47 of the 60 searches. Whether those results made
answers better has not been measured.

- [x] count the paid searches left this month, Exa and Tavily together, to their real limits (done: 2026-12-28)
- [x] above 500: wikis, one paid search, then discovery only if sources are still too few; at 500 or fewer: today's order (done: 2026-12-28)
- [x] make the 500 a setting, and show the mode in `local-ai-search trace` (done: 2026-12-28)
- [x] compare both modes on the same questions: time, facts, and paid searches used (done: 2026-12-28)
- [x] the chat model does not fit on the graphics card: Ollama reports 2.1 of 2.6 GB there, the rest runs on the processor (2026-12-29); try a smaller context, or fewer programs using the card (done: 2026-12-29, `chat_gpu_layers = 37`; it does fit, Ollama kept 1 GB free)
- [ ] find why some answers take 18 s and others 5 s to write: length of the sources, length of the answer, or loading the model
- [x] log the time of each part per question (search, model load, reading, writing), so this table can be repeated (done: 2026-12-29, `local-ai-search timings`)

- [x] keep the chat model loaded between questions, and load it when the page opens (done: 2027-01-01, `chat_keep_alive = 30m`; it cost about 7 s on a first question)
- [x] correct a typo without the model when the question has the word spelled right (done: 2027-01-01)
- [x] show the answer while it is written, marked as a draft (done: 2027-01-01)
- [x] a sentence that starts with a source's number loses its subject when the number is taken out: "provides additional context about the presidency" (seen and done: 2027-01-01)
- [x] "the only" and "the first" that no source says like that (done: 2027-01-01, `record_claims.py`)
- [ ] other statements without a number can still be false: "the largest", "the most", or something said of the wrong person
- [x] yes or no first, with the sentence that shows it (done: 2027-01-02, `yes_no_answer.py`)
- [ ] yes/no: half of those with an answer in the sources still get the long answer
- [x] "how about X?" dropped good pages; a source's judgement first (done: 2027-01-02, `verdict.py`)
- [ ] a feature that no source mentions: Tor Browser "provides end-to-end encryption" (seen 2027-01-02)

The table is from before fast mode. With it, a new search takes 1.1 s at the
median, and writing the answer (about 11 s) is now the slow part.

Related items elsewhere in this list: sub-searches in parallel and their
speed, spelling (2 s), the subprocess call to `local-ai`, longer answers,
and Runtime performance and troubleshooting.

## Bootstrap

- [x] create `~/local_ai_search` repo
- [x] add `pyproject.toml`
- [x] add package directory `src/local_ai_search`
- [x] add command entry point `local-ai-search`
- [x] add `.gitignore`
- [x] add `README.md`
- [x] add `docs/decisions.md`
- [x] add `docs/todo-list.md`

## Paths and runtime layout

- [x] add `paths.py`
- [x] define app data root
- [x] define logs directory
- [x] define run log path
- [x] define evidence directory
- [x] define exports directory
- [x] ensure directories are created safely
- [x] add path tests

## Logging

- [x] add structured NDJSON logging
- [x] write logs to `run.log`
- [x] support verbose stdout logging
- [x] include event names, timestamps, command, outcome, elapsed_ms, and errors
- [x] preserve ELK-friendly event shape
- [x] verify `local-ai-search` logs appear in ELK

## CLI foundation

- [x] add `status` command
- [x] add `doctor` command
- [x] add `config-show` command
- [x] add basic CLI tests
- [x] add shell-safe human-readable output
- [x] add no-dependency CLI color helpers
- [x] color success markers
- [x] color failure markers
- [x] keep logs uncolored

## Configuration

- [x] add config model
- [x] default `search_provider = local_search`
- [x] document supported providers
- [x] keep DuckDuckGo supported but non-default
- [x] reject unsupported providers
- [x] add config tests

## Evidence contract

- [x] add sample local_search evidence fixture
- [x] add evidence loader
- [x] validate `retrieval_version`
- [x] validate required fields
- [x] enforce bounded evidence chars
- [x] add evidence formatter
- [x] add malformed evidence tests
- [x] add unsupported version test

## First integration

- [x] add `inspect-evidence PATH`
- [x] add explicit evidence consumption logging
- [x] decide first AI handoff command
- [x] avoid hidden retrieval
- [x] avoid hidden prompt injection
- [x] document evidence flow

## Startup and availability

- [x] verify `local-ai-search` works from any directory
- [x] document post-reboot startup steps
- [x] document dependency expectations for `local-ai`
- [x] document dependency expectations for `local-search`
- [x] document status checks for all three tools
- [x] make `status` check full ecosystem by default
- [x] make `doctor` check full ecosystem by default
- [x] add `--self` flag to `status`
- [x] add `--self` flag to `doctor`
- [x] check `local-ai status`
- [x] check `local-search status`
- [x] check `local-ai-search status --self`
- [x] check `local-ai-search doctor --self`
- [x] document that full ecosystem checks are the default
- [x] add tests for `--self`
- [x] add tests for ecosystem status/doctor behavior
- [x] add `--help` coverage later

## Tests and CI

- [x] add pytest tests
- [x] add `scripts/tests/run_all.sh`
- [x] add GitHub Actions workflow
- [x] verify tests pass locally
- [x] verify GitHub Actions pass

## Git

- [x] initialize git repo
- [x] make first commit
- [x] create GitHub repo
- [x] push main branch
- [x] verify clean `git status`

## Phase 2 – Integration Strategy

- [x] define first integrated query path
- [x] define config ownership
- [x] define shell ownership
- [x] evaluate effort to combine `local_ai`, `local_search`, and `local_ai_search`
- [x] decide subprocess vs import boundary
- [x] decide repository ownership model

## Phase 2 – Implementation Candidates

- [x] add subprocess adapter module for local-search
- [x] add subprocess adapter module for local-ai
- [x] implement pipeline.py query pipeline
- [x] implement local-ai-search "QUERY"
- [x] implement local-ai-search "QUERY" --ai-only
- [x] implement local-ai-search "QUERY" --web-only
- [x] defer runtime data migration plan

### Phase 2.1 – Monorepo

- [x] draft monorepo migration plan
- [x] design one user-facing monorepo config file
- [x] combine repos into one monorepo
- [x] combine config in monorepo
- [x] move logs to centralized `data/logs/<package>/run.log`
- [x] inventory package metadata and entry points
- [x] draft combined pyproject.toml
- [x] preserve package names
- [x] preserve commands
- [x] preserve runtime data
- [x] consolidate test execution
- [x] consolidate CI workflow
- [x] remove duplicated test helpers
- [x] document package test ownership

### Phase 2.2 – GUI / Local API

- [x] decide local API stack
- [x] define API contract before frontend
- [x] expose status endpoint (currently hardcoded; see Cleanup) (merged into: Cleanup)
- [x] expose config endpoint (currently returns {}; see Cleanup) (merged into: Cleanup)
- [x] expose query endpoint
- [x] expose ai-only mode
- [x] expose web-only mode
- [x] open from browser
- [x] ai_only works
- [x] web_only works
- [x] access FE on local network (deviates from localhost decision; see Must fix)
- [x] integrated works
- [x] test CLI usability
- [x] create minimal TypeScript frontend
- [x] render web_only as search
- [x] render ai_only/integrated as conversation
- [x] make raw response optional
- [x] remove old inline HTML (still served at /api/v1/; see Cleanup) (merged into: Cleanup)
- [x] remove results
- [x] add minimal styling
- [x] document GUI/API boundary

### Phase 2.3 – Results quality

- [x] add answer quality rubric
- [x] improve evidence prompt
- [x] unify CLI and API integrated pipeline
- [x] define evidence source types
- [x] expose retrieved/used/displayed counts (API always returns accounting = None) (merged into: Must fix, accounting)
- [x] inspect local_ai workspace contract

#### Session and intent foundation

- [x] support local_ai sessions in integrated queries
- [x] add deterministic intent gate before retrieval
- [x] support session evidence source
- [x] classify insufficient conversational context

#### Workspace and filesystem evidence

- [x] support workspace evidence source
- [x] support explicit filesystem evidence roots
- [x] support automatic filesystem traversal for approved project roots
- [x] use r/o filesystem for evidence

#### Update Front end to use new evidence source types

- [x] add session to FE
- [x] order sessions by last message date
- [x] add workspace to FE
- [ ] add filesystem to FE
- [ ] verify the all results quality results are available in FE
- [ ] workspace first screen needs to be able to access files and sessions

#### Search independence

- [x] guarantee deterministic pytest does not call live web providers
- [x] search fresh cached evidence before external retrieval
- [x] reuse relevant cached evidence across differently worded queries

##### Provider-independent discovery

- [x] refresh relevant known source URLs before general web search
- [x] discover sitemaps and feeds through known pages and robots.txt
- [x] respect robots.txt, crawl delays, request rates, and bounded fetch limits
- [x] use sitemaps and feeds to expand independently discovered sources
- [x] follow relevant links with bounded same-site and cross-site expansion
- [x] fetch current live pages from discovered URLs before using them as evidence
- [x] use Common Crawl and other open corpora as discovery inputs (closed: decided against, 2026-12-28)
- [x] avoid treating Common Crawl or other historical corpora as current evidence (closed: decided against, 2026-12-28)
- [x] preserve discovery provenance for every fetched and indexed source
- [x] expose when coverage comes only from cached, familiar, or historical sources

##### Optional authenticated discovery

- [x] define the external provider result/error contract
- [x] call a general-web provider only when local and provider-independent discovery are insufficient
- [x] add Tavily as the first authenticated general-web search provider
- [x] track provider usage and enforce configurable request budgets
- [x] preserve configurable quota reserves for freshness-critical queries
- [x] keep API credentials outside config.ini and Git
- [ ] verify Tavily query-retention controls and enable zero-data retention when available (the search API docs do not document a retention setting; check the Tavily account dashboard or ask support)
- [x] convert successful provider results into existing web artifacts
- [x] index and cache successful provider results
- [ ] evaluate Tavily result quality, privacy, quota use, and reliability
- [x] retain Exa as the next provider candidate if Tavily is unsuitable (done: Exa runs beside Tavily since 2026-12-24)

##### Retrieval resilience

- [x] distinguish results, genuine zero results, rate limiting, quota exhaustion, provider failure, and unavailable provider
- [x] cache successful results and temporarily cache zero-result and failure outcomes
- [x] add provider cooldown, retry backoff, and circuit-breaker behavior
- [x] automatically fall back from retrieval failures without interactive user intervention
- [x] stop contacting quota-exhausted providers until their reset or cooldown expires
- [x] automatically retry suspended providers after their reset or cooldown expires
- [x] retain successfully fetched artifacts when later indexing fails
- [x] use suitable older cached evidence with explicit freshness warnings when fresh retrieval fails
- [x] fail safely when every discovery source is unavailable
- [x] connect the retrieval chain to `local-search search`, `local-search web-search`, and integrated CLI/API queries, and report its status and freshness warnings in the CLI, API, and answer prompt

##### Structured current information

- [ ] identify current-data queries that are better served by direct authoritative sources
- [ ] prefer specialized sources for structured data such as weather before consuming general-search quota

##### Removed provider

- [x] remove SearXNG from the application retrieval path
- [x] remove SearXNG configuration, documentation, and health assumptions
- [x] preserve the web-provider boundary for optional future providers

#### Answer quality behavior

- [x] make default query mode evidence-aware
- [x] support uncertainty/competing-evidence language
- [x] verify local_ai uses the current monorepo runtime data directory
- [x] render evidence references as clickable source links
- [x] render deterministic evidence summary after answer (done: CLI source list; web UI summary line, 2026-12-28)

#### Inline evidence references

- [x] update the evidence prompt to require exact references such as `[1]` and `[1][3]`
- [x] fixed bug where bold was not displaying correctly
- [x] add a concise citation example to the prompt
- [x] validate citations against the supplied evidence ranks
- [x] detect evidence-backed answers with missing or invalid citations
- [x] make one bounded citation-repair attempt when validation fails
- [x] add tests for single, multiple, missing, malformed, and nonexistent references

#### Quality validation

- [x] add deterministic integrated prompt_builder quality tests
- [x] prevent duplicate query submission (done: 2026-12-28, the Ask button is off while a question runs)
- [x] detect standalone topic changes and exclude unrelated session context (integrated answers; `local_ai.session_relevance`, `--history auto`)
- [ ] decide whether `--ai-only` (CLI and GUI) should also use `--history auto`; integrated GUI questions already do (interactive coding follow-ups such as "now in javascript" share no words with the previous question)
- [ ] add an integrated regression test proving Python/Go context does not contaminate a new art question
- [x] separate session persistence from session-context inclusion
- [x] add regression coverage proving excluded session context does not prevent the current turn from being persisted
- [ ] define precedence between selected workspace/filesystem context and automatic retrieval
- [x] score discovery relevance per passage and require every meaningful query word when a question has 3 or fewer (regression: "how many presidents had pets?" accepted a springtails page that only mentions pets)

#### Conversational context and retrieval

Per Phase 2.3.0.2, this behavior will be implemented in `local_ai`.

- [x] load the selected session's recent history before interpreting each query (done: 2026-12-29)
- [x] use session history to resolve corrections, refinements, and referential follow-ups (done: 2026-12-29)
- [x] build a temporary context-resolved retrieval query when a follow-up needs search (done: 2026-12-29)
- [ ] decide whether retrieval is needed after resolving the follow-up's meaning
- [x] give the answer model both session context and any retrieved evidence (done: 2026-12-29)
- [ ] persist only the original user message and final answer in session history (since 2026-12-28 the corrected answer is saved; a question with corrected spelling is still saved in its corrected form)
- [ ] avoid attaching short follow-ups to stale or unrelated session context
(multi-turn regression tests tracked in Phase 2.3.0.2 – Validate the boundary)

### Phase 2.3.0.1 – Frontend and Client Boundary Refactor

#### Documentation

- [x] document frontend, middleware, and backend ownership
- [x] document API consistency philosophy
- [x] document frontend interaction-state ownership
- [x] document backend ownership of defaults and validation
- [x] document client-independent behavior
- [x] document planning roles (Decisions / Phases / TBP)

#### API consistency

- [x] inventory all /api/v1 endpoint contracts
- [x] normalize HTTP status behavior
- [x] define one structured API error contract
- [x] make frontend API request handling consistent
- [x] prepare API routes for shared request logging
- [x] define bounded API request logging (done: 2026-12-28, path, status and time only)
- [x] reuse structured backend logging for API requests (done: 2026-12-28)
- [x] add API consistency contract tests

#### Backend / middleware ownership

- [x] remove duplicated backend defaults from frontend requests
- [x] define canonical session/workspace query behavior
- [x] define canonical default-session behavior
- [x] verify browser behavior is client-independent
- [x] move session creation policy into the backend

#### Frontend state

- [x] introduce explicit resource-selection model
- [x] stop using hidden DOM inputs as application state
- [x] define application state ownership
- [x] prepare state model for future filesystem integration

#### Duplication review

- [x] inventory duplicated frontend behavior
- [x] consolidate shared rendering primitives
- [x] consolidate evidence rendering
- [x] consolidate HTML escaping
- [x] consolidate debug/status rendering

#### Responsibility extraction

- [x] extract rendering ownership from app.ts
- [x] extract navigation ownership from app.ts
- [x] extract session ownership from app.ts
- [x] extract workspace ownership from app.ts
- [x] extract query lifecycle from app.ts
- [x] reduce app.ts to application composition

#### local_ai_search should not be doing local_ai's job

- [x] review local_ai_search session, workspace, prompt, CLI, and API ownership
- [x] verify local_ai owns canonical session and workspace persistence
- [x] verify local_ai owns session normalization, timestamps, bounded history, and summarization policy
- [x] verify local_ai_search does not read or write session/workspace files directly
- [x] keep retrieval, intent routing, evidence shaping, and evidence-aware prompt policy in local_ai_search
- [x] keep navigation ordering and API response shaping in local_ai_search
- [x] define one reusable local_ai chat operation that returns an answer without printing
- [x] allow the local_ai chat operation to accept orchestrator-supplied instructions or evidence context
- [x] keep session-history loading inside the canonical local_ai chat operation
- [x] keep user and assistant message persistence inside the canonical local_ai operation
- [x] expose usable session context through local_ai without requiring local_ai_search to interpret stored summary shape
- [x] bug: session_summarize() returns before saving its generated summary, making the persistence block unreachable
- [x] route integrated CLI and API queries through the canonical local_ai chat operation
- [x] route ai_only CLI and API queries through the same canonical local_ai chat operation
- [x] remove direct session_append ownership from local_ai_search
- [x] remove direct session_turns_get use from local_ai_search prompt execution
- [x] treat current local_ai_search query behavior as authoritative when package behavior conflicts
- [x] preserve current integrated, ai_only, web_only, and insufficient-context behavior during ownership changes
- [x] preserve current workspace/session association behavior during ownership changes
- [x] verify default and named sessions behave identically through CLI and API
- [x] add boundary tests proving local_ai_search delegates session lifecycle to local_ai
- [x] audit local_ai_search AI model configuration for duplicated or unused local_ai runtime settings
- [x] verify local_ai is the canonical owner of session lifecycle

#### Validation

- [ ] verify CLI behavior remains unchanged
- [ ] verify API contracts remain stable
- [ ] verify frontend behavior is unchanged
- [ ] verify future clients can rely solely on the API

### Phase 2.3.0.2 – Backend Package Ownership Refactor

#### Confirm ownership

- [x] update decisions to state that `local_ai` owns all model-facing AI logic
- [x] update decisions to state that `local_search` owns retrieval and evidence production
- [x] update decisions to limit `local_ai_search` to orchestration and the client/API boundary


#### Move AI responsibilities to local_ai

- [ ] define a structured evidence input accepted by the canonical `local_ai` chat operation
- [x] move evidence-aware prompt construction from `local_ai_search` to `local_ai` (closed: stays in `local_ai_search`, decided 2026-12-28)
- [x] move uncertainty and competing-evidence instructions to `local_ai` (closed: stays in `local_ai_search`, decided 2026-12-28)
- [ ] move inline-reference generation, validation, and bounded repair to `local_ai`
- [ ] move session-context and workspace-context composition to `local_ai`
- [ ] move conversational follow-up interpretation and temporary query resolution to `local_ai`
- [ ] ensure `local_ai` persists only the original user message and final answer
- [ ] remove obsolete session and workspace builders from `local_ai_search`

#### Move retrieval responsibilities to local_search

- [ ] make `local_search` return evidence without `local_ai_search` inspecting artifact directories
- [ ] move web-artifact discovery and query-slug handling to `local_search`
- [ ] move filesystem traversal, inclusion policy, and filesystem evidence construction to `local_search`
- [ ] move filesystem retrieval configuration to the search-owned config section
- [ ] keep evidence bounding and shaping owned by `local_search`

#### Reduce local_ai_search to orchestration

- [ ] keep mode selection and package-call sequencing in `local_ai_search`
- [ ] keep evidence contract validation at the integration boundary
- [ ] keep evidence accounting and API response shaping in `local_ai_search`
- [ ] replace direct `local_ai` and `local_search` internal imports with adapter operations (2026-12-28: 8 modules, among them the new `answer_record.py`)
- [ ] remove duplicate or obsolete intent and evidence paths
- [ ] ensure selected session, workspace, filesystem, and web inputs reach the correct owner
- [ ] preserve the existing public CLI, API, and frontend contracts

#### Validate the boundary

- [ ] add tests proving `local_ai_search` delegates AI behavior to `local_ai`
- [ ] add tests proving `local_ai_search` delegates retrieval behavior to `local_search`
- [ ] add tests proving `local_ai_search` does not read package-owned runtime storage directly
- [ ] add multi-turn regression tests for corrections and referential follow-ups
- [ ] add integrated tests for evidence, uncertainty, and inline references
- [ ] verify integrated, `ai_only`, and `web_only` behavior through CLI and API
- [ ] verify session, workspace, filesystem, and frontend behavior remain stable
- [ ] run all Python tests and the frontend production build

### Phase 2.3.1 – Results quality in GUI

- [x] expose session selection/input in GUI
- [x] apply intent gate behavior to GUI queries (done: checked 2026-12-28)
- [x] display when retrieval was skipped (done: 2026-12-28, "From the model's own knowledge")
- [x] show web retrieval status, coverage, and freshness warnings from the API `retrieval` field in the GUI (coverage through its warnings; 2026-12-28)
- [x] display insufficient conversational context clearly (done: 2026-12-28)
- [x] expose workspace selection/input in GUI
- [ ] display workspace/session evidence in evidence summary
- [ ] display more search results
- [x] keep full search/debug evidence available behind verbose/raw/details

### Phase 2.3.2 – Result helpfulness

Goal: search works; make its results helpful. Measure first, then change
retrieval, sources, and evidence using the numbers. Proposed decisions:
Evidence sufficiency, Source quality, Evidence for small models
(2026-12-21).

#### Evaluation set (do first)

- [x] write about 20 fixed evaluation questions in a versioned file: stable facts, freshness-sensitive, short (3 or fewer meaningful words), long, comparisons, and questions with no good answer
- [x] include today's regressions: "how many presidents had pets?", "who won the 2026 fifa world cup final", "how does the debt snowball method compare to the avalanche method", "Linux Mint"
- [x] record for each question the facts a helpful answer must contain and examples of acceptable and unacceptable sources
- [x] confirm the 2026 World Cup final result from an authoritative source and add it to `evaluation/questions.json` (done 2026-12-27: Spain 1-0 Argentina after extra time, Torres 106', espn.com)
- [x] add a retrieval-only evaluation command that records provider, status, coverage, warnings, relevant-result count, and Tavily credits used per question
- [x] reuse cached results by default and cap Tavily credits per evaluation run
- [ ] define the rubric's "evidence relevance" field on the same 0/1/2 scale as the other categories
- [ ] add an answer evaluation run that scores answers with the answer quality rubric and stores each run in the comparison record
- [x] record a baseline before changing retrieval, sources, evidence shaping, or the model (done: several; see the records below)
- [ ] compare local/search/AI output quality using the evaluation set (moved from Quality validation)

#### Evidence sufficiency

- [ ] confirm or revise the proposed Evidence sufficiency decision using the baseline
- [ ] mark retrievals below `min_results` as partial and do not cache partial results as complete answers
- [ ] stop a below-minimum discovery result from satisfying the integrated cache lookup, so Tavily is still tried for that question (moved from Quality validation)
- [ ] decide whether freshness-critical questions consult Tavily even when discovery finds enough results
- [x] never pass web evidence that failed the relevance check to the model (chunk rule applied to every provider's results, fresh or cached)
- [ ] apply the same relevance check to local-index evidence before it reaches the model

#### Source quality

- [ ] confirm or revise the proposed Source quality decision using the baseline
- [x] add a configurable result language and drop pages in other languages (Tavily `language`; `latin_script_only` for all providers; Latin-script languages other than English are not detected for discovery)
- [x] add a configurable excluded-domain list applied to discovery and Tavily
- [ ] rank user-generated sites below other sources and avoid them as discovery starting points
- [ ] filter Tavily results below a configurable relevance score inside the provider
- [ ] grow the asking-word list and add synonyms only when the evaluation set shows misses; consider keeping capitalized or quoted words ("Find My iPhone") as topic words
- [ ] prefer primary and authoritative sources when they are available

#### Evidence for small models

- [ ] confirm or revise the proposed Evidence for small models decision using the baseline
- [x] compare `qwen2.5-coder:3b` with general-purpose models of similar size before changing `chat_model` (3 questions × 2 rounds, same evidence; `qwen2.5:3b` chosen, see decision 2026-12-22 Chat model)
- [x] repeat the model comparison on the full evaluation set, with expected facts per question, as an `eval-answers` command (`local-ai-search eval-answers`; checks in `evaluation/answer_checks.json`)
- [ ] confirm `ck3-putin-character` (start dates, playable Rus' rulers) on the CK3 wiki, then add its fact checks
- record: baseline `answers_20261222161651` (qwen2.5:3b, 26 questions, 2 rounds, after the empty-evidence fix and the added checks): facts 60/94 (64%), 5 forbidden claims (presidents count x2, chmod 600 shown as `drwxr-x---`, a guessed breakfast, star schema said to use less storage), 1 answer with invalid citations, 6 opening by repeating the question, 10 questions inconsistent between rounds, median 12.5 s. Compare later changes with `--evidence-from` this run
- record: baseline with fresh searches after combining, ranking, the site cap, the cgaa.org block, spelling and refiltering (`answers_20261223223135`, 28 questions, 15 Tavily credits): facts 83/102 (81%, was 74), 4 forbidden claims (presidents exact count x2, star schema storage x2; the credit card order is gone), 5 questions inconsistent, median 9.8 s. Gains: debt snowball, sqlite, pride and prejudice, ollama vs llama.cpp, coffee. Thin evidence left: ck3 (0, every word required), windows-11 (1, Tavily's results all filtered), false-premise-mars (2)
- [x] eval credit count: it reported 1 credit for a run that spent 15 ("discovery+tavily" and all-filtered searches were not counted); local_search now reports `paid_searches` from its provider attempts
- record: baseline after the relevance fix and intent gate (`answers_20261223125143`, 28 questions, fresh evidence from cache, 0 credits): facts 74/102 (73%), 5 forbidden claims (presidents count, credit card order x2, star schema storage x2), 2 questions inconsistent, median 8.4 s. Same checks on the run before the intent gate (`answers_20261223123755`): facts 75/102, 8 forbidden (including a breakfast taken from a recipe page), 7 inconsistent, median 10.6 s. Evidence was reused from the 24-hour cache, so combining providers (min_results 5) is not measured yet
- record: new baseline after the evidence prompt (`answers_20261222171641`): facts 69/94 (73%), 6 answers with forbidden claims, 0 invalid citations, 21 uncited evidence, 3 repeating the question, 0 refusals, 7 inconsistent, median 8.2 s. Forbidden claims vary by about 2 answers between identical runs; use `--rounds 3` or more before reading a change in them
- [ ] the credit card answer does interest arithmetic despite the rule against it, and orders the $500 card first
- [x] answers cite [1] when there is no evidence (CK3, 2026-12-22): the no-sources prompt forbids [n], and `local_ai` removes any [n] outside the evidence ranks
- [ ] off-topic evidence passes relevance on a shared name: "How do you use an abacus?" kept pages about an IT company named Abacus, and the answer cited one for an abacus step
- [x] relevance requires every word of short topic groups and ignores measure words (high, far, long); seeds pass the evidence rule; links need the topic words. Hand-labeled results (`evaluation/relevance_labels.json`): junk kept 48 -> 31 of 52, good kept 80 -> 78 of 82. Live (`retrieval_20261223113907`, 7 credits): cat-jump now answers from five cat-jumping pages
- [x] one page read error suspends discovery for every following question (fixed: a connection cut mid-page is now a page fetch error): an `IncompleteRead` on a weather page marked discovery as a provider failure, and the next six evaluation questions skipped it. A single page failure should not count as a provider outage
- [x] the AND rule costs synonyms: "are people converting to windows 11" now keeps 1 result (pages say "adopting" or "moving") (done: title rule of 2026-12-24 keeps 7 of 7 good labeled Windows 11 pages)
- [ ] words cannot separate a name collision: with good abacus pages now indexed, discovery returns two abacus guides and one goabacus.com IT page. Candidates: a small-model relevance check, or down-ranking sites whose other pages are off topic
- [x] combine providers' results up to 5 (`min_results = 5`): "What are popular linux distros for gaming?" stopped at two discovery results (a market-share page and a mobile-distro release note) and never asked Tavily
- [x] correct misspelled words before a web search (`local_ai_search/spelling.py`, `local-ai spell`): "how hihg can a cat jmup?" is searched as "how high can a cat jump?"
- [ ] spelling costs about 2 s for any question with a word missing from the dictionary, even when it is right (ollama, distros, venv); remember words the model kept so they are not asked again
- [ ] (measured, kept strict) a describing word the pages don't use rejects every result: "what franchise is concerned about winter coming" (spelling now fixed) requires "concerned", and winteriscoming.net/hbo says "winter is coming" but not "concerned". Letting three-chunk questions miss one chunk kept 2 more good and 4 more junk results of 144 labeled (Walking Dead and restaurant "franchise" pages look the same as Game of Thrones ones by words); needs a different signal, e.g. the sub-question design
- [ ] spelling needs a system word list (/usr/share/dict/words); with none (Windows, minimal Linux) questions are searched as typed
- [x] at most 2 results per site (`[retrieval] max_results_per_site`), and Tavily asked for 10 results per search at the same credit cost: "What is the longest day of the year?" had 4 of 5 results from cgaa.org, now 2 plus time.now, ownyourweather.com and miniwebtool
- [x] saved evidence passes the current filter again (`local-search evidence`), and saved evidence the filter thinned below five counts as a cache miss: "When is the longest day of the year?" was answered from one source left of an old cgaa.org-heavy search
- [ ] on-topic but low-quality pages (cgaa.org "[Comprehensive Answer]" pages contradict themselves) pass every word rule; options: a configured list of content-farm sites like `excluded_domains`, or preferring sources that agree; cgaa.org added to `excluded_domains` 2026-12-23; newfounding.com, cardsplug.com (both merged every USS Enterprise into one ship) and tavily.com (generated company stubs) added 2026-12-24. One site at a time does not scale
- [x] combined results are ordered by match (chunks covered, then topic words in the title): the Nura mobile-distro note no longer makes the gaming question's top five
- [ ] with `min_results = 5`, Tavily runs whenever discovery finds fewer than five; watch the monthly credits (36 of 950 on 2026-12-23)
- [x] list the sources under each `local-ai-search` answer: number, title, and link, with uncited sources marked "(not cited)"
- [x] warn under the source list when an answer cites none of its sources
- [x] `inspect-evidence` given a question instead of an artifact path crashed with a traceback in `local-search`; both CLIs now say it needs a file and point to `trace`
- [ ] final cleanup: `local-search` result output shows internal fields (score, source, document_id, source_id, raw_ref, chunk_id, chunk_index); show only number, title, URL, and snippet by default, and the rest behind a flag
- [ ] `local-search "<question>"` (index search) lists every indexed page that matches the words, including junk saved before the relevance fix (the cat stock photos, ranks 6-9 on 2026-12-23); it does not apply the relevance rule. Decide whether it should, or whether old junk should be purged from the index
- [ ] Latin-script pages in another language pass the script check (a Polish robots.txt guide); consider a language check on snippets
- [x] with no evidence the model invents game facts (CK3: "Vladimir Putin is a playable ruler in EU4"); the sub-question search design should find real sources for it (done: 2026-12-27, with nothing found the model is not asked)
- [ ] the model adds wrong details to correct evidence: Demon Slayer "tasty" (Umai!) is Kyojuro Rengoku, answered as "Rengoku Kageyama, also known as Master Kage"; Rust hello world said to compile a single file with `cargo run` (that needs a Cargo project; `rustc hello.rs` compiles one file)
- [x] code requests ("Can you write hello world in rust?") go to web search and the answer opens by describing an irrelevant source; decide whether the intent gate should answer code requests from the model (route `model_knowledge`: no search, no sources)
- [x] personal questions ("what did I eat for breakfast yesterday?") went to web search because "yesterday" counted as a freshness word; they now take the `model_knowledge` route, checked before freshness words
- [x] add a Tavily credit cap to `eval-answers` like `eval-retrieval --max-credits` (`--max-credits N`; after N new Tavily searches, later questions run with `local-search web-search --no-paid`)
- [ ] retry `phi4-mini`, `llama3.2:3b`, and `hermes3:3b` after an Ollama upgrade: with `OLLAMA_GPU_OVERHEAD` = 1 GiB the qwen models load, but these still fail to allocate compute buffers with only half their layers on the GPU, so it is not VRAM alone; retry `gemma3:4b` too (0.15.2 cannot pull it)
- [ ] reduce each evidence item to the passage that answers the question
- [ ] compare 3 and 5 evidence items and shorter snippets on the evaluation set
- [ ] evaluate citation-to-claim alignment and uncited evidence-backed claims (example: the debt snowball answer cited Fidelity but reversed which method saves more interest) (moved from Quality validation)
- [ ] detect answers that contradict their cited evidence
- [ ] add an integrated regression test proving Qwen produces valid inline references (moved from Inline evidence references)
- [x] measure citation-repair frequency and added latency (moved from Inline evidence references): replaced by deterministic cleanup, logged as `chat.citations.cleaned`
- [x] ask a clarifying question when a name is ambiguous ("Tell me about the uss enterprise": which USS Enterprise? CV-6, CVN-65, the Civil War sloop...); the model could answer briefly for the best-known one and ask which was meant, or the intent gate could ask before searching. Decide how it is detected (sources describing different things with one name?) and how the CLI and API return a question instead of an answer
  - done 2026-12-26 for capitalized names (decisions: Wikipedia disambiguation pages, asked before searching)
- [ ] ambiguous names the check misses: lowercase names ("tell me about the uss enterprise", "pittsburg") and abbreviations ("why are the NCR so incompetent?" mixed NCR the company with the Fallout faction); page views suggest poor meanings for abbreviations
- [ ] ambiguous names asked about although the question settles them: "Is Python faster than Rust?", "When did Amazon start?"; the question's other words now rank the meanings (Tesla, Inc. for "Who founded Tesla?"), but still ask. Consider answering without asking when one meaning clearly matches
- [ ] "Tell me about the enterprise?" (lowercase) is not checked and merged Enterprise Rent-A-Car with "Enterprise search"; checking every lowercase word would ask about everyday words (capital, today, version)
- [ ] same-name things are merged into one: "Tell me about the uss enterprise" put CVN-65 facts (Cuban missile crisis, Iraq War, 50 years at sea) under CV-6. The prompt rule "keep them apart" (2026-12-24) did not fully fix it; measure with an evaluation question
- [ ] answers given evidence often cite none of it: 19 of 56 answers in `answers_20261223223135`, and "Tell me about the uss enterprise" twice. The CLI now prints a warning under the source list; find why the model drops citations (long answers? "tell me about" questions?)
- [x] `evidence_max_chars = 4000` was a test number: it cut NPR's "Farewell, USS Enterprise" (5th, the best source) while kept pages were junk. Measure larger limits (6000, 8000, none) on the Mint box: Ollama's context size (`num_ctx`, not set, so Ollama's default) must hold the prompt, the sources and the answer, and answer time grows with prompt length
  - measured 2026-12-25 (decisions): 6000/8000 add no facts and more uncited answers; kept at 4000
  - set to 8000 by the user on 2026-12-26
- [x] answers stopped citing: the citation rule is now repeated right before the question (uncited 24 -> 1 of 58)
- [ ] since the citation reminder, more answers open by describing a source ("[1] ... states that", 9 against 2 of 58) and answers are shorter (median 503 against 698 chars); find a wording that keeps citations without either
- [ ] "why did Jefferson davis get his land back?" found no page about Brierfield (answers say "Brierfield", "regained"); sub-questions run only under 3 sources, so five weak sources are never split: consider splitting when the sources cover the question weakly
- [x] answer date questions ("what is today?") from the clock like `about_app`; the search reused a cached Bitcoin-price result for "today" (related-cache match on a time word), and the right date came from a source by luck (done 2026-12-27: `about_app` route)
  - 2026-12-27: no longer reuses the Bitcoin pages; now answers with definitions of the word "today"
- [ ] fit more sources in the evidence limit (now 8000 characters): shorter cut per source, or keep each source's passages that match the question rather than its first text
- [ ] put relative dates ("yesterday", "today", "last night") into the search as real dates, tell the model today's date, and use Tavily's news topic with a time range for time-critical questions: "Did the Eagles win yesterday?" got October's Cowboys 38-21 Eagles and the model said the Eagles won (partly done 2026-12-27: the model is told the dates; the search still uses the words)
  - 2026-12-27: the prompt now gives the real date; the search words and the news time range are still open
- [x] answer questions about the assistant ("What ai model are you running?") from its settings, without a search (`about_app` route)
- [x] when a place name is ambiguous, prefer or ask about the likelier place: "How far is Pittsburg from DC?" answered for Pittsburg, Kansas (1,038 miles, cited to a page without the distance) where Pittsburgh, PA was meant
  - now asks, suggesting Pittsburgh (60,438 views against Pittsburg, Kansas 2,182)
- [ ] ask a clarifying question when a question refers to something unnamed and there is no session ("Was Hamilton there?" was answered about the musical); check whether `--session` puts the earlier question into the follow-up's search
  - "Was Hamilton there?" now asks which Hamilton (Lewis, Alexander, the musical...); still open: references with no name ("Was he there?") and the `--session` search
- [x] "Who won World war 2?" answered from spam titled "Who Won World War 2" ranked above Wikipedia's "World War II": Wikipedia first among equal matches, Roman numerals and number words read as digits, the three spam hosts excluded (2026-12-26)
- [x] facts fell to 66 of 106 (`answers_20261225132618`) from 78 (`answers_20261225120950`) after the Wikipedia-first ranking: not the ranking (2026-12-26, decisions). 10 of the 12 facts were lost on questions with byte-identical evidence, and rerunning the 78 run's evidence with the same prompt gave 72 (`answers_20261226145812`)
- [x] answer evaluation varies by about 6 facts of 106 between runs with identical evidence and prompt (78, 72), larger than most changes it is used to judge: evaluation answers now use a fixed seed per round and a warm-up request (2026-12-26); reruns repeat every answer
- [ ] earlier comparisons (evidence limit 4000/6000/8000, citation wordings) differed by less than the old run-to-run variation; rerun them with seeds if the choice matters
- [x] fiction stated as fact: "what is the capital of mars?" named "Olympus City" from novels and fan wikis as if real; mark fiction and fan-wiki sources (fandom.com) in the prompt, or say when the sources describe fiction (done 2026-12-27: fan wikis are marked as fiction in the prompt, unless the question names the work; novels on other sites are not detected)
- [ ] the "what is the capital of mars?" answer ended with a stray "[4] [5]" line: drop citation-only lines in the citation cleanup
- [x] "How far is Pittsburgh from DC?" was answered from saved Pittsburg, California pages: saved pages are reused only for the same question in other words (2026-12-27)
- [x] "Pittsburg" sometimes suggested California: Wikipedia page views were read only in part (2026-12-27)
- record: baseline `answers_20261227132323` (29 questions, first full seeded run, 20 Tavily credits): facts 81/106 (76%), 2 forbidden, 0 invalid citations, 1 uncited, median 7.65 s. Reuse it with `--evidence-from`
- [x] old evidence stated as current: "latest stable python release" answered 3.13.5 from a July 2025 page while source 1 said 3.15; Windows 11 adoption given as 0.21% from an undated old survey. Give the model today's date and source dates (done 2026-12-27: `source_dates.py` drops outdated sources for questions about now)
- [x] add fact checks for the 6 evaluation questions without any (world-cup-2026-final, latest-python-release, windows-11-adoption, bitcoin-price, local-weather, ck3-putin-character): wrong answers there do not lower the score (done 2026-12-27: plus a forbidden claim for the Mars governor)
- [x] same name across fiction and reality: "why are the NCR so incompetent?" mixed NCR the company with the Fallout faction; the ambiguity check skips abbreviations (merged into: ambiguous names the check misses)

### Phase 2.4 – Geek tabs
- [ ] adjustable config
- [ ] logs
- [ ] status
- [ ] doctor
- [ ] evidence/artifacts
- [ ] ollama serve output
- [ ] web gui serve output
- [ ] toggle on and off in settings

### Phase 2.5 Easy start update
- [ ] start tools
- [ ] upgrade tools
- [ ] see status of tools

### Other enhancements
- [ ] make code copyable
- [x] add a viewable history (done: 2026-12-28, reopened sessions show everything)
- [x] delete history (merged into: web UI step 5)
- [ ] decide DuckDuckGo/fallback role
- [ ] change http://192.168.1.60:8765/search/ to something that can be remembered

## TBP / Later

- [ ] decide --shell delegation
- [x] clean up tests
- [ ] decide whether search should match on artifact file paths: web search artifacts named `search_<query>_…` make every result in them match that query's words
- [ ] logs timestamp a day ahead?
- [ ] decide whether local_ai, local_search, and local_ai_search should expose package APIs for GUI/API use
- [ ] create docker container
- [ ] make sure ELK still works correctly.
- [ ] create/use chat summary for performance
- [ ] verify local ai search uses default session
- [ ] verify local ai acts like local ai search 
- [x] improve frontend navigation editing and resource organization (merged into: web UI step 5)
- [x] support assigning or moving sessions into workspaces through an intuitive UI (merged into: web UI step 5)
- [ ] define initial chat behavior when the app opens without a selected session
- [ ] decide whether the first message uses the default session, creates a new session, or prompts for a session
- [x] improve session and workspace creation UX (merged into: web UI step 5)
- [ ] make it clear where a newly created session or workspace appears
- [x] replace bulky prompt-based creation flows with an integrated frontend interaction (merged into: web UI step 5)
- [x] need to be able to stop an ai search  (merged into: web UI step 4)
- [ ] add easy startup and installation for Ollama, and the web server
- [ ] get Hermes working with config-backed partial GPU offload

### Session lifecycle and explicit creation

- [ ] add a first-class `session_create()` operation to `local_ai`
- [x] keep session-name normalization and storage validation owned by `local_ai` (done: checked 2026-12-28)
- [ ] inspect supported filesystem constraints before defining invalid characters
- [x] trim session names before validation and duplicate checks (done: checked 2026-12-28)
- [ ] preserve case-sensitive, globally unique session names
- [ ] reserve only the exact configured default-session name
- [ ] persist explicitly created empty sessions with existing session metadata
- [ ] add `POST /api/v1/sessions` to expose explicit empty-session creation
- [ ] return `201` with the canonical trimmed session name
- [ ] make query-created sessions use the same lifecycle rules
- [ ] return consistent structured errors for invalid or duplicate session names
- [ ] keep workspace references separate from session ownership
- [ ] define recoverable behavior when session creation succeeds but workspace association fails
- [ ] add lifecycle tests in `local_ai` and API contract tests in `local_ai_search`

### Runtime performance and troubleshooting

- [ ] define a system-agnostic runtime diagnostics contract
- [ ] report the effective AI-runtime configuration using supported platform mechanisms
- [ ] detect settings that disable or restrict available hardware acceleration
- [ ] detect whether the configured acceleration backend is available and healthy
- [ ] report model placement, context size, loaded-model count, memory use, and accelerator utilization when available
- [ ] report CPU and system-memory utilization when accelerator metrics are unavailable
- [ ] warn when model loading, concurrency, context, or batch settings exceed detected system capacity
- [ ] diagnose model-runner failures and identify the relevant application, runtime, or service logs
- [ ] distinguish retrieval, model load, prompt evaluation, and response generation time
- [ ] add a repeatable representative model benchmark that records accuracy, citation behavior, and timing (reuse the Phase 2.3.2 evaluation set)
- [ ] verify configured models can start using their effective placement, context, batch, and parallelism settings
- [ ] make unsupported diagnostic capabilities explicit rather than treating them as failures
- [ ] isolate platform-specific inspection behind replaceable diagnostic adapters
- [ ] expose diagnostics through CLI first and make the results available to future status and doctor interfaces
- [ ] add deterministic tests using platform-independent fixtures and mocked diagnostic adapters

### Deterministic context composition

- [ ] implement the context-source priority and conflict-resolution decision
- [ ] include active project decisions as relevant model context
- [ ] include session-associated files separately from session message history
- [ ] consider selected workspace files and linked sessions when composing context
- [ ] select relevant local/filesystem and web evidence according to the resolved question
- [ ] preserve the current message and recent ordinary turns verbatim
- [ ] summarize oversized or older terminal output and conversation history
- [ ] retain original session messages and files so omitted details remain retrievable
- [ ] allocate context by measured size or tokens instead of message count alone
- [ ] keep the configured 8,000-character retrieved-evidence budget separate from conversation-history limits
- [ ] reserve context capacity for the current question and generated answer
- [ ] report which sources were included verbatim, summarized, retrieved, or omitted
- [ ] add deterministic tests for priority, budgeting, conflict resolution, and oversized session content

### Must fix
- [x] decide whether web/dist is committed or built: committed, and included in the Python package, so a fresh clone serves without Node (see decision 2026-12-21 Commit the built frontend)
- [x] if not committed: serve the frontend only when web/dist exists and print a build hint otherwise (not needed: web/dist is committed; test_web_dist.py fails if it is missing)
- [x] validate session names in local_ai (per Session lifecycle ownership) so /api/v1/sessions/{session_name} and session file paths cannot traverse outside the sessions directory
- [ ] fill in or remove `accounting` in API query responses: always None, and the frontend no longer uses it
- [x] bind `local-ai-search serve` to 127.0.0.1 by default and make host configurable (`[api] host`/`port`, `serve --host/--port`; warns when not loopback)
- [ ] decide whether the local API needs authentication when bound beyond localhost

### Search cleanup (found in the 2026-12-22 model comparison)
- [x] discovery snippets: keep a passage (several lines, up to the evidence budget), not one line of at most 400 characters, and score lines without the title. Scored with the title, every line ties when the title matches the question, so the first line wins: the Minecraft evidence was "Dig Minecraft" and "Skip to main content" (409 characters from five pages of about 9,000)
- [x] skip navigation and boilerplate lines when choosing a snippet ("Skip to main content", site names): lines under six words lose to sentences; table rows of six or more words can still follow the best line
- [x] relevance: with more than three chunks, half of the chunks can pass without the question's subject. The CK3 question kept four Ukraine articles that never mention CK3. Require the distinctive chunk (acronym, proper noun, rare word): names (letters with digits, capitals, or capitalized after the first word) are now required. No synonyms: a page that says "Crusader Kings III" but never "CK3" fails
- [ ] after the name check, the CK3 question gets no evidence at all: discovery finds nothing and Tavily's five results for the full question are all off subject. Sub-question search ("What is CK3?", "CK3 Kievan Rus characters") is the next fix
- [x] off-subject discovery results count toward `min_results`, so Tavily is never tried: after the cache was cleared, the CK3 question got four Ukraine pages from discovery and no Tavily call. The subject check above fixes both
- [x] discovery followed a "share to ChatGPT" link from a united24media.com page and returned `chatgpt.com/?q=…` (a Spanish prompt) as evidence; drop links to AI assistants and share endpoints (chatgpt.com, claude.ai, perplexity.ai, `*/share`, `*/intent`, `sharer`) when following links
- [ ] latency: integrated answers took 36-59 s on the dev box (discovery runs up to `max_run_seconds` = 30 s, then about 20 tokens/s with 23 of 37 layers on the GPU); measure where the time goes before tuning
- [ ] content farms still pass: housingbasics.com claimed the Pale Garden is underground (Y -64 to -16); it is a surface biome. Feeds the source-preference work
- [ ] Tavily returned a mirror host (awsfw1-us.corp.databricks.com) for a databricks.com page; prefer the canonical domain or drop internal-looking hosts
- [ ] the `*_VERBOSE=1` switches print NDJSON to stdout, which the adapters parse: with them on, local-ai-search reported "invalid web-search JSON" and printed log lines around the answer. Send verbose events to stderr

### Local AI simplification (later)
Notes from the model comparison; small models follow short, single prompts best.
- [x] one system message: `chat.py` sends a generic "concise local assistant … coding, debugging" prompt and `build_prompt` adds a second ("You are a helpful AI assistant") with about 35 lines of rules, including code rules on every web question
- [x] shorter evidence rules: answer from the evidence, say plainly when it does not cover the question, cite [n] only for claims a source contains, do not restate the question (`qwen2.5:3b` often opens by repeating it)
- [x] replace the citation-repair second call with a deterministic cleanup: it doubles latency, and `phi3:mini` leaked it into the answer ("I understand your request for more precise citations…")
- [ ] model roles: `small_model`, `lightweight_model`, `large_model` plus `chat_model`/`summary_model` aliases; `_model_role_resolve` is defined twice in `local_ai/config.py`; default model names are repeated in `local_ai/config.py` (three times) and the `local_ai_search` config template. Keep `chat_model` and `summary_model` only
- [ ] use one model for chat and summaries: two models do not fit in 4 GB of VRAM together, so each switch reloads, and `phi3:mini` was the slowest and least accurate model tested
- [ ] set generation options explicitly: a low temperature for evidence answers (done: `evidence_temperature = 0.2`) and `num_ctx` sized to the GPU (`phi3:mini` spilled KV cache to the CPU at Ollama's default)
- [ ] thinking models: `qwen3:4b` gave the best answers but took 33-49 s, and with `think: false` it wrote its reasoning into the answer on Ollama 0.15.2. Stay with non-thinking models, or strip reasoning, until Ollama handles it
- [ ] `local-ai doctor` checks that the chat model is listed, not that it loads: run a one-token generation. On a 4 GB GPU, Ollama 0.15.2 can put every layer on the GPU, fail to allocate compute buffers, and segfault ("llama runner process has terminated: exit status 2"); doctor should say so and suggest `OLLAMA_GPU_OVERHEAD` or fewer GPU layers
- [ ] map Ollama's "llama runner process has terminated" error to a readable message instead of a traceback from local-ai-search (the API does this since 2026-12-28; the CLI does not)
- [ ] local-ai-search calls `local-ai` as a subprocess and parses its stdout; calling `chat_answer_get` in-process would remove the stdout contract and the subprocess cost

### Cleanup
- [x] local_search tests write events to the real `data/local_search/logs/run.log` (about 5,700 test lines so far, including a key-file permission warning from a test key); point logging at a temporary directory in tests (all three packages, including `local-ai` subprocesses; `trace` reads these logs)
- [x] `trace` command: where an answer's evidence came from, seed sites, page verdicts, filter drops, provider attempts (`local-ai-search trace`, `local-search trace`)
- [ ] `local-ai` CLI subprocess tests still read the real `data/local_ai` sessions and profile (only their logs are redirected)
- [ ] `local-search` treats an unknown first word as a search: `local-search trace …` before the command existed searched the web and spent a Tavily credit. Consider requiring `search` for searches, or confirming before a paid provider runs from the CLI
- [ ] detect a committed web/dist that is older than the frontend source (for example, a test or pre-commit check that rebuilds and compares)
- [x] update README for the monorepo layout and current install steps
- [ ] remove or verify the unused httpx2 dependency in pyproject.toml
- [ ] add a dev/test optional dependency group (pytest, httpx for FastAPI TestClient)
- [ ] remove or implement empty local_search stubs: documents.py, query.py, ranking.py
- [ ] implement real /api/v1/status checks instead of hardcoded values
- [ ] implement /api/v1/config or remove it
- [x] remove the no-op API middleware or give it a purpose (done: 2026-12-28, it logs requests)
- [ ] remove the legacy inline HTML page at /api/v1/
- [x] count title and URL against the evidence budget in artifact_evidence_get so evidence_max_chars is a hard cap
- [x] block localhost and private-network addresses in web_page_fetch before exposing URL fetching through the API
- [ ] add .idea/ to .gitignore and remove it from the repo
- [x] test_api.py has duplicate test_api_query_contract names (done: checked 2026-12-28)
- [x] test_prompt_builder.py appears to have nested tests under test_run_query_uses_build_prompt (done: checked 2026-12-28)
- [x] sub-question search built behind `[integration] sub_questions` (`docs/sub-question-search.md`; `local-ai plan`, `sub_questions.py`): windows-11 went from 1 source to 5
- [ ] measure sub-question search with `eval-answers` (step 3; credit cap about 25): thin questions should gain sources and facts, the others should not change
- record: eval `answers_20261224131332` (after sub-questions, the discovery limit, the same-name rule; 4 credits, cap 25): facts 80/102 (was 83), 4 forbidden, 26 uncited (was 19), median 13.2 s (was 9.8). It measured little: 24 of 28 questions reused yesterday's cached evidence, and only windows-11 was split (1 -> 5 sources; it has no fact checks). The fact changes are on identical evidence (debt -1, tcp -2, robots -2, credit card -1; sqlite, ollama, oak logs +1), so they are answer variation or the prompt change, not search. To measure splitting: add thin questions with fact checks (the franchise riddle; windows-11 checks) and rerun them with `--id`, fresh
- record: thin questions, splitting on vs off (3 rounds each, cached evidence, 0 credits; `answers_20261224132327` on, `answers_20261224132434` off): franchise-winter-coming 3/6 facts on (Game of Thrones named every round, but Star Trek too, from winteriscoming.net news pages) vs 0/6 off (the model invented the Dallas Mavericks); windows-11 on gives the market-share rise from five sources, off says people don't want Windows 11 from one Dell article (not scored: the question is unconfirmed, so its fact checks do not run); false-premise-mars not split (3 sources) and answers "Paul Bremer" from the For All Mankind wiki both ways; ck3 plan dropped both ways
- [ ] answers grew longer and slower on the same evidence: median 716 chars (was 544) at 56 chars/s (was 70). Ollama holds 1.8 of qwen2.5:3b's 2.6 GB on the GPU (context 4096); the rest runs on the CPU. Check whether the same-name rule lengthens answers, and whether the GPU overhead setting can shrink so the whole model fits
- [ ] sub-searches are slow: each runs discovery's crawl ("Windows 11 adoption rate" 28.7 s; the answer took 55 s against the agreed +5-20 s). Discovery now stops at `discovery_max_seconds` (15, was 30 and could overrun by a request timeout); three sub-searches can still add 45 s. Measure in step 3; other options: skip discovery for sub-searches (more credits), or crawl once for all of them
- [ ] watch Tavily credits after the shorter discovery limit: pages discovery would have found in 15-30 s (15 of 82 kept pages in the logs) are now left to Tavily
- [ ] watch the Tavily rate for about a week from 2026-12-23 (high while developing) before spending more per question: 68 credits in 2026-12 as of 12-24 (logs show 31 on 12-23, 10 on 12-24; 27 earlier, before attempts were logged)
- [ ] count Tavily credits per day: the ledger keeps only monthly totals; per-day counts now come from `retrieval.done` attempts in the log. Add daily totals to `provider_usage.json` and show today's and this month's use in `local-search status`
- [ ] run a question's sub-searches in parallel: search is the slow part (last eval: median 16.1 s per search, 9.8 s per answer), and mostly waiting. One `local-search web-search` call with several queries on threads in one process, sharing the per-site throttle, with a lock around the Tavily ledger, the outcome cache and provider state (all read-modify-write files today). Three sub-searches: about 15 s instead of 45 s
- [ ] spend credits only where discovery fails: run sub-searches on discovery first (free), then Tavily only for those still thin; often 0-1 credits instead of up to 3
- [ ] consider Tavily `max_results = 20` (same 1 credit for basic search) so more results survive the filter
- [x] Wikipedia as a free provider between discovery and Tavily (`local_search/wikipedia.py`, `[wikipedia]`), searched with the question's topic words
- [x] choose a `[wikipedia] contact` (URL or email) for the User-Agent, as Wikimedia asks; about 20 requests in a row without one got HTTP 429
- [ ] Wikipedia articles count against the 2-per-site cap like any site, so at most two reach the model and Tavily still runs for the rest; measure whether Wikipedia should get a higher cap. Wikipedia articles now go first among equal matches (2026-12-26)
- [x] Exa as a second paid provider after Tavily, at most one paid search per question (`local_search/exa.py`, `[exa]`, budget $9.50 a month)
- [x] decide whether Exa should take some searches while Tavily still has budget (sub-searches, or alternating), once the credit watch shows the daily rate (done 2026-12-27: `[retrieval] balance_paid`, the smaller budget share goes first)
- [x] `local-search status` should show Exa's spending (dollars this month) next to Tavily's credits (done 2026-12-27: month totals of both)
- [x] loosen the relevance rule: a title carrying the rest of the topic may miss one chunk (labels: good 83 -> 91 of 93, junk 31 -> 34 of 76)
- [ ] rank Reddit below other sites, and prefer official and primary sources (for later, decision of 2026-12-28)
- [ ] partial matches still count toward `min_results`, so they can stop Tavily from running; measure whether they should count less
- [ ] search plans vary even with a fixed seed (franchise: "Game of Thrones winter coming" in one run, "franchise associated with winter" in the next); the weaker plan found winteriscoming.net news pages and the answer named Star Trek
- [ ] the sub-question trigger counts sources, not relevant ones: "who was the first governor of the mars colony?" had 3 sources (For All Mankind wiki, ancient Rome, a blog) and was not split
- [x] give the model today's date for time-critical questions: "What is the weather in Philadelphia today?" got pages from different days and the prompt has no date (done 2026-12-27: dates for yesterday/today/tomorrow, and today's date with the newest source)
- [ ] the same page on two country domains (weatherandradar.in, .co.uk) passes the per-site cap
- [x] WIP: wikis first (`[retrieval] wiki_first`, `local_search/wikis.py`): early stop at a wiki page that answers the question, topic wikis (Minecraft, Arch), wiki pages about the subject above web pages (done: 2026-12-28)
- [x] topic wikis: read the info box (Minecraft lists an item's biomes there; done 2026-12-28)
- [x] answer checks that contradicted the written expectations (pets, weather, credit cards, SQLite, coffee; done 2026-12-28)
- [ ] Joe: confirm the expected facts of `square-sides`, `best-pie`, `tabs-or-spaces`, `hot-dog-sandwich`, `skyrim-mods`, `fastest-8k` (`evaluation/questions.json`); for `fastest-8k`, the current men's record
- [x] conflicting and undated sources: opinions, differing counts, trends, weather for a day (done 2026-12-28)
- [x] "best X": read numbered lists, drop other-language Wikipedias (done 2026-12-28)
- [x] (done 2026-12-28) web UI step 3: save the corrected answer with its sources in the session, show the full history (only recent turns are returned)
- [x] web UI step 4: show progress (searching, writing) and let a question be cancelled (done 2026-12-29); a question whose page was closed is still finished
- [x] (done 2026-12-29) pictures beside answers and on request, from Wikipedia
- [x] "are there known issues with either phone?", after Pixel 8 and Pixel 10, was searched as written and answered about iPhones: "either", "both" and "the other one" point back too (2026-12-29) (done 2026-12-29)
- [x] "thoughts on upgrades?" for a Pixel 8 suggested a Nokia Lumia 1020 of 2013, whose Wikipedia page the search had returned: keep old products out of buying advice (2026-12-29) (done 2026-12-29)
- [ ] answers add to claims about real people: "arrested for DUI multiple times", where every source has one arrest (2026-12-29); tested: only a check for "multiple times" and the like is precise enough (decisions.md)
- [x] a follow-up that carries its topic behind it ("... is that base 16? (about: row base abacus)") found pages on number bases, none on the abacus (2026-12-29) (done 2026-12-29)
- [x] a misspelled name ("oddesey") rejected every page: take the spelling from the pages' titles (done 2026-12-29)
- [x] a wrong conclusion about safety was agreed with ("so I don't need protection" at 136 F): answer from the sources' figures (done 2026-12-29)
- [x] goodbyes and "lol" were answered with another question (done 2026-12-29)
- [ ] "what is the optimal temperature for coffee?" gives drinking temperatures only; say that brewing is another (2026-12-29)
- [ ] the Odyssey answer adds wrong details ("only six surviving crew members", Poseidon blinded) that differ each time (2026-12-29)
- [ ] web UI step 5: no pop-up prompts, name sessions from the first question, rename, delete, move to a workspace
- [ ] opinion answers still leave out a source's view at times (pie: only Uproxx's list, not Grub Street's case for pecan, 2026-12-28)
- [ ] save "Web results only" searches in the session
- [x] (done 2026-12-28) a session's history shows the model's words, not the corrected answer (`answer_tidy.py`): the web UI reloads them from the session
- [x] (done 2026-12-28) when the filter rejects a saved combined search, the related cache can return one provider's saved results instead of searching again (seen with "what is the best pie?", 2026-12-28)
- [ ] opinion answers: separate facts from opinions (qwen2.5:3b cannot; perhaps with a larger model)
- [ ] weather questions: a live forecast from the free weather.gov API
- [x] topic wikis: read other tables (done 2026-12-28; rows with merged cells are skipped)
- [ ] evaluation questions for wiki tables and "who won" early stops
- [x] (done 2026-12-28) early stop for "who won X", "who invented X", "who directed X": the article's introduction may not say, or Wikipedia's search returns other pages first
- [x] early-stop answers are correct but too short: stop early only for one-fact questions ("who wrote X"), and let "what is X" and bare names keep web sources (done 2026-12-27: 82 -> 86 of 124 facts, back to back)
- [x] (done 2026-12-27: `seeded_gpu_layers`, `ModelWatch`; a rerun then repeated 56 of 58 answers) evaluation: the same sources scored 90 and 82 on one day; load the model the same way every run (fixed number of GPU layers), record it in the run file, and warn when another model was loaded during the run
- [x] (done 2026-12-27: 94 and 93 of 124, no difference) compare wikis first on and off back to back; the earlier totals came from separate runs and do not settle it
