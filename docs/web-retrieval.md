# Web Retrieval

Web retrieval gives small local models current facts they do not know.
It is owned by `local_search`. `local_ai_search` calls it as a subprocess
and passes the result to the model as evidence.

See `decisions.md` ("Retrieval order and external providers") for why it
works this way.

## Order

When local search finds nothing, web retrieval runs these providers in
order:

1. **Discovery**: free, no account. It starts from sources already in the
   local index and follows their sitemaps, RSS/Atom feeds, and relevant
   links.
2. **Tavily**: a paid general-web search API, used once at the end.

A later provider is used only when the earlier ones return fewer than
`[retrieval] min_results` relevant results.

## Commands

```bash
# Local search; falls back to web retrieval when nothing local matches
local-search search "QUERY"

# Web retrieval only
local-search web-search "QUERY"
local-search web-search "QUERY" --limit 5 --json

# Treat the query as time-sensitive (may use the Tavily freshness reserve)
local-search web-search "QUERY" --fresh

# Integrated answer: local evidence, then web evidence, then the model
local-ai-search "QUERY"
```

The CLI prints retrieval status and freshness warnings to stderr. The API
returns them in `retrieval` (`web_status`, `source`, `provider`,
`coverage`, `fetched_at`, `warnings`). The model receives an
"Evidence freshness:" section when evidence is cached or stale.

## Tavily setup

The API key is never stored in `config.ini`, logs, or artifacts. Use one of
these:

```bash
# Option 1: environment variable
export TAVILY_API_KEY=...

# Option 2: key file outside the repository (the default key_file)
mkdir -p ~/.config/local_ai_search
# paste the key as the file's only line
${EDITOR:-nano} ~/.config/local_ai_search/tavily_api_key
chmod 600 ~/.config/local_ai_search/tavily_api_key
```

The key file lives outside the repository, so it does not need a
`.gitignore` entry.

To turn Tavily off, set `[tavily] enabled = false`. Discovery still runs.

## Configuration

`config.ini`:

```ini
[retrieval]
min_results = 2          # fewer relevant results than this tries the next provider
discovery_enabled = true

[tavily]
enabled = true
search_depth = basic     # basic = 1 credit, advanced = 2
max_results = 5
timeout_seconds = 20
monthly_credit_budget = 1000
freshness_reserve = 100
key_file = ~/.config/local_ai_search/tavily_api_key
```

## Tavily credit budget

The Tavily account allows 1000 credits a month. A local ledger counts every
credit spent, per calendar month (UTC):

* the first `monthly_credit_budget - freshness_reserve` credits are
  available to any query
* the last `freshness_reserve` credits are kept for time-sensitive queries
  (words such as "latest", "today", "price", "score", or the current year,
  or `--fresh`)
* once the budget is spent, Tavily is skipped until the next month
* if Tavily reports its quota is exhausted (HTTP 432/433), it is suspended
  until the 1st of next month (UTC)

Cached answers cost nothing, so repeating a question does not spend
credits.

## Caching and failures

Each provider's outcome is cached per query:

| Outcome      | Cached for |
|--------------|------------|
| results      | 24 hours   |
| zero results | 1 hour     |
| failure      | 5 minutes  |

A provider that keeps failing backs off and, after repeated failures, is
paused by a circuit breaker. When every provider fails, an older cached
result is used with a freshness warning. When there is none, the answer
comes from model knowledge and says so.

## Discovery limits

Discovery is bounded so it stays polite and fast:

* follows `robots.txt` (RFC 9309), including crawl delay; hosts asking for
  more than 10 seconds between requests are skipped
* at most 12 pages per run, 5 per host, 4 on other sites, link depth 2
* at most 30 seconds per run, and at least 1 second between requests to the
  same host
* only public addresses: private, loopback, and link-local addresses are
  refused, including after redirects

A page counts as relevant only when one passage (the title or one line)
contains enough of the question's meaningful words: all of them for
questions with 3 or fewer, otherwise at least half. Pages with identical
content are counted once.

## Files

Under `data/local_search/` (`[runtime] data_root`):

| Path                               | Contents                               |
|------------------------------------|----------------------------------------|
| `artifacts/web/search_*.json`      | saved web search results (indexed)     |
| `artifacts/web/pages/`             | pages fetched by discovery, with source |
| `retrieval/outcome_cache.json`     | per-provider cached outcomes           |
| `retrieval/provider_state.json`    | backoff, circuit breaker, suspension   |
| `retrieval/provider_usage.json`    | Tavily credits spent per month         |

To forget a bad result, purge its artifact (path relative to the artifacts
folder) and remove its entry from `outcome_cache.json`:

```bash
local-search purge-artifact web/search_<slug>_<timestamp>.json
```

## Evaluation

`evaluation/questions.json` holds the fixed Phase 2.3.2 questions. Run them
through web retrieval only (no model):

```bash
local-search eval-retrieval                      # all questions
local-search eval-retrieval --only linux-mint    # one question; repeat --only for more
local-search eval-retrieval --max-credits 5      # Tavily credit cap for this run (default 25)
local-search eval-retrieval --no-cache           # ignore cached outcomes (spends credits)
local-search eval-retrieval --json               # print the full run record
```

For each question it prints the status, the provider, relevant results out of
all results, Tavily credits spent, and time. Flags mark web questions with
nothing relevant, results from a question's bad example sources, and
questions that did not need the web but got results anyway.

* Relevance uses the discovery passage check on each result's title and
  snippet, for every provider.
* Cached outcomes are reused by default, so repeat runs are free. Once the
  cap is reached, Tavily declines new searches but its cached results are
  still used.
* Each run is saved to `data/local_search/evaluation/retrieval_<time>.json`
  for comparison with later runs.

## Tests

Tests never use the network. `LOCAL_SEARCH_DISABLE_NETWORK=1` makes network
providers skip, and the test fixtures replace DNS and HTTP.
