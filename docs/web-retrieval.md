# Web Retrieval

Web retrieval gives small local models current facts they do not know.
It is owned by `local_search`. `local_ai_search` calls it as a subprocess
and passes the result to the model as evidence.

See `decisions.md` ("Retrieval order and external providers") for why it
works this way.

## Order

When local search finds nothing, web retrieval runs these providers in
order (with `wiki_first`, Wikipedia and any topic wiki go before
discovery, see Wikis first):

1. **Discovery**: free, no account. It starts from sources already in the
   local index and follows their sitemaps, RSS/Atom feeds, and relevant
   links.
2. **Wikipedia**: free, no account. One request to the Wikipedia search
   API, with the question's topic words ("uss enterprise", not "Tell me
   about the uss enterprise"), returns articles with their plain-text
   introductions, used as snippets. Disambiguation pages are skipped;
   every article still passes the relevance filter. Settings:
   `[wikipedia]` (`enabled`, `language`, `max_results`, `timeout_seconds`,
   `extract_chars`, an optional `contact` that Wikimedia asks API clients
   to put in their User-Agent, and `ask_ambiguous`, see Ambiguous names).
3. **Tavily**: a paid general-web search API.
4. **Exa**: a second paid general-web search API (`[exa]`), priced in
   dollars.
   The key comes from `EXA_API_KEY` or `~/.config/local_ai_search/exa_api_key`
   (chmod 600), never from config.ini. Spending is recorded in microdollars
   under `exa` in `provider_usage.json`, from the cost each response
   reports; `monthly_budget_dollars` (9.50; Exa's free plan resets to $10
   on the 1st) stops it before the free credit runs out. Snippets are
   Exa's highlights: the passages that match the question.

**Fast and saving mode** (`local_search/search_budget.py`). While more than
`[retrieval] paid_search_reserve` (500) paid searches are left this month, the
paid search runs before discovery: about 1 s instead of 13. Discovery then
runs only when a paid search failed or there are fewer than
`enough_after_paid` (3) results. At 500 or fewer, the order above applies.
"Left" counts Tavily and Exa together, to their real limits (`plan_credits`,
`plan_dollars`); a provider that is off, has no key or reported its quota as
spent counts as none. `local-search status` shows the mode and the count, and
`local-ai-search trace` the mode of a past search.

At most one paid search is made per question. With `[retrieval]
balance_paid = true`, it goes to the provider that has used the smaller
share of its monthly budget, so Tavily and Exa run down together; a cached
answer from either is used first. The other one runs only when the first is
skipped (budget spent, no key), fails, or is rate limited. With `false`,
Tavily always goes first. `local-search status` shows this month's use of
both.

A later provider is used only when the earlier ones return fewer than
`[retrieval] min_results` relevant results (default 5, the evidence limit).
Its results are added to the earlier ones: earlier providers first, a page
found twice kept once, at most the requested limit. The combined results
are saved as their own artifact (not indexed again) so the evidence can
load them; the source shows as, for example, `discovery+wikipedia+tavily`.
`local-search web-search --no-paid` makes no new Tavily or Exa searches.

## Wikis first (WIP)

With `[retrieval] wiki_first = true`:

* **Topic wikis** (`[wiki.NAME]` sections; Minecraft Wiki and ArchWiki) and
  Wikipedia are searched before discovery and the paid search. A topic wiki
  is asked only when the question contains one of its `names`.
* **Early stop.** When the question asks for one fact about a wiki page's
  subject ("who wrote Pride and Prejudice", "what is the population of
  Philadelphia"), nothing else is searched and that page is the only
  source. "What is X" and bare names keep searching. Every title word must be in the
  question, and at most one topic word may be missing from the title, if the
  page's text has it. "How" and "why" questions, comparisons, counts and
  measures never stop early (`wikis.WikiRules.answer`). "Who won" needs a
  year and a single fitting page that says who won.
* **Ranking.** Wiki pages about the question's subject go above web pages:
  any page of a topic wiki, or a Wikipedia article whose title is a whole
  topic of the question. Other articles are ranked like web pages.
* Questions about now ("latest", prices, the current year) get neither the
  early stop nor the ranking, since wikis lag behind.

To add a MediaWiki site:

```ini
[wiki.example]
# Shown after each page title
label = Example Wiki
# Words that mean the question is about it
names = example game, examplecraft
page_url = https://wiki.example.org/wiki/
# Only if its robots.txt allows it
api_url = https://wiki.example.org/api.php
```

Pages are found by title from the question's topic words, then through the
search API. robots.txt is followed. minecraft.wiki disallows its API, so only
titles are tried there. Paragraphs, code blocks and the page's info box (the
biomes of oak trees) are read, and table rows with all the question's topic
words when their cells line up with the headers. The Crusader Kings wiki
answers programs with a bot check and cannot be used.

## Dates, conflicts, fiction, and finding nothing

Small models follow general rules poorly, so code decides and the prompt
says it next to the question:

* **Opinions and differing figures** (`local_ai_search/source_conflicts.py`):
  "what is the best pie" gets every main view and opens by saying it is a
  matter of opinion. For a question that asks for a list ("best X", "books
  written in the 21st century"), the lists on up to three pages whose title
  announces one are read (`local_search/ranked_lists.py`: numbered headings,
  tables) and put first in the excerpt. Their first names are repeated next to
  the question, as finished lines with source numbers. `answer_tidy.py` then merges repeated list items and
  removes claims of a consensus. For "how many" questions whose sites give different
  figures, each source's sentence is quoted next to the question.
* **Recipes** (`local_search/recipes.py`, `local_ai_search/recipe_answer.py`):
  "how do i make X" is answered by code with one page's whole recipe, from the
  data most recipe pages carry. When none has one, "X recipe" is searched too
  (paid); then the fullest source is quoted. The model writes no recipe.
* **"Before or after", "should i ... X or Y"**: one sentence by the model, then
  the sentences of up to three sources that answer it, quoted by code.
* **Follow-ups** (`local_ai_search/last_sources.py`): the last answer's sources
  come first when a sentence there gives the figure or date asked for.
* **Yes or no** (`local_ai_search/yes_no_answer.py`, `local_ai/yes_no.py`): "did ...", "is ...";
  decided twice from the closest sentences, answered as yes or no with the sentence. Undecided:
  the usual answer.
* **"How about X?"** after a question for good ones (`local_ai_search/verdict.py`): the
  sentence of a source that judges X comes first, when there is one.
* **A figure** (`local_ai_search/figure_answer.py`): "how many", "how much sleep",
  "how tall", pay, prices, populations. Code picks each source's most direct
  sentence with such a figure, or its table. The model gets the first one only and
  writes one sentence, dropped when it has a figure or name that the quote lacks;
  the quotes follow. Without a fitting sentence the question is answered as others are.
* **Weather for one day**: only sources giving that day's date are used;
  without one, the app says so and points to a weather service.
* **Questions about now** ("latest", "current", "price", "today"): sources
  more than half a year older than the newest dated one are dropped, and
  the prompt gives today's date and names the newest source
  (`local_ai_search/source_dates.py`). Sources without a date are named as
  such. A source's date is what its text says
  ("As of July 2025"), else its published date, else the latest month it
  mentions. Undated sources stay. The dropped addresses are in the
  `answer.evidence` log event (`outdated`).
* **"yesterday", "today", "tomorrow"** are given to the model as dates,
  with the instruction to say so when no source is from that day.
* **Fan wikis** (fandom.com, wikia) are marked as fiction, unless the
  question names the work ("oak trees in Minecraft").
* **Nothing found**: when a search ran and found no usable page, the app
  says so itself and the model is not asked. When the web could not be
  reached, the model still answers and says it could not check.
* **"What is today?"** is answered from the clock.

## Ambiguous names

Before a web question is searched, `local_ai_search` runs
`local-search ambiguity "QUESTION"` (JSON). It looks up the question's
capitalized phrases as Wikipedia titles, longest first; a name whose page
is a disambiguation page ("Pittsburg", "Hamilton", "Mercury") is
ambiguous, unless a longer phrase around it is an article ("battle of
Trenton"). Abbreviations (TCP, DC) and lowercase words are not checked.

The meanings are the disambiguation page's links whose titles contain the
name. They are ranked by the question's other words found in their title
or description (words such as "population" or "founded" ask for a place
or a company), then by Wikipedia page views over 7 days. The question is
answered without asking when it already contains one meaning's full title
("Enterprise, Alabama"), or when the top meaning, titled as typed, has
five times the views of the next ("Docker (software)").

Otherwise the CLI prints a question instead of an answer (the API returns
it as `answer`, with `retrieval.status` `needs_clarification`), suggesting
the top meaning and the question rewritten with its title. It is skipped
when the session already holds conversation, and any failure answers the
question as written. The requests are free. The first time a name with
many meanings is asked about, Wikipedia returns the views a few pages at
a time (4-6 s); later checks take about a second. If some views are still
missing after 10 s, the meanings are listed with none suggested.
`[wikipedia] ask_ambiguous = false` turns it off.

## Pictures

`local-search pictures TITLE ...` prints the free main picture of Wikipedia
articles as JSON, `--subject X` several of one subject. Answers show those of
the articles they cite. Switch: `[wikipedia] pictures`.

## Commands

```bash
# Local search; falls back to web retrieval when nothing local matches
local-search search "QUERY"

# Names in a question that mean several things (JSON; free Wikipedia lookup)
local-search ambiguity "QUERY"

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

To turn Tavily off, set `[tavily] enabled = false`. Discovery and Wikipedia
still run. To turn Wikipedia off, set `[wikipedia] enabled = false`.

## Configuration

`config.ini`:

```ini
[retrieval]
min_results = 5          # fewer relevant results than this tries the next provider; results are combined
discovery_enabled = true
discovery_max_seconds = 15
excluded_domains = facebook.com, instagram.com, ...   # see Result filtering
latin_script_only = true
max_results_per_site = 2  # one site cannot fill the evidence
demoted_domains = quora.com
balance_paid = true      # share paid searches between Tavily and Exa
paid_search_reserve = 500 # above this many left, search paid before discovery
enough_after_paid = 3    # then skip discovery with this many results

[tavily]
enabled = true
search_depth = basic     # basic = 1 credit, advanced = 2
max_results = 10         # per search, same cost; the chain uses at most 5
timeout_seconds = 20
monthly_credit_budget = 950
plan_credits = 1000      # Tavily's own limit, to count the searches left
freshness_reserve = 100
key_file = ~/.config/local_ai_search/tavily_api_key
language = en            # Tavily returns only results in this language

[wikipedia]
enabled = true
language = en
max_results = 10
timeout_seconds = 10
extract_chars = 1200     # characters of each introduction kept as its snippet
contact = https://github.com/josephjcorrenti-del/local_ai_search
ask_ambiguous = true     # ask which meaning of an ambiguous name (see Ambiguous names)

[exa]
enabled = true
search_type = auto       # auto ($0.007) or lite ($0.004), plus $0.001 per result
max_results = 5
highlight_chars = 1200
timeout_seconds = 20
monthly_budget_dollars = 9.50
plan_dollars = 10        # Exa's own limit, to count the searches left
key_file = ~/.config/local_ai_search/exa_api_key
```

## Tavily credit budget

The Tavily account allows 1000 credits a month. The app's budget is 950, so a
difference between Tavily's reset date and the calendar month, or use the
ledger did not see, cannot exhaust the plan. A local ledger counts every
credit spent, per calendar month (UTC), and starts again at 0 each month:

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

Saved results also answer the same question in other words ("When is" and
"What is the longest day of the year?"): the words that carry meaning must
all match (`query_relevance.same_question`). Any other question is
searched, even when it shares most of its words. A saved search with fewer than 3
results is repeated; the outcome cache above usually answers it.

A provider that keeps failing backs off and, after repeated failures, is
paused by a circuit breaker. When every provider fails, an older cached
result is used with a freshness warning. When there is none, the answer
comes from model knowledge and says so.

## Discovery limits

Discovery is bounded so it stays polite and fast:

* follows `robots.txt` (RFC 9309), including crawl delay; hosts asking for
  more than 10 seconds between requests are skipped
* at most 12 pages per run, 5 per host, 4 on other sites, link depth 2
* at most `[retrieval] discovery_max_seconds` (15) per run, including the
  wait for the last page: a request may use only the time left, and none
  starts with less than a second left; at least 1 second between requests
  to the same host
* only public addresses: private, loopback, and link-local addresses are
  refused, including after redirects

Discovery never fetches excluded domains (see below), and it keeps a page
only when it passes the relevance rule. Pages with identical content are
counted once.

## Result filtering

Every provider's results, fresh or cached, pass the same filter before
they count toward `min_results` or reach the model. A provider whose
results are all removed counts as finding nothing, so the next provider
is tried.

**Relevance.** The question is split into topic chunks at words that carry
no topic (articles, prepositions, pronouns, question words, asking words
such as find, create, difference, between, compare, and measures such as
high, far, long, old). What remains is
almost always a noun phrase, so adjectives stay with their noun:

| Question | Chunks |
|---|---|
| where do i find oak trees in Minecraft? | `oak tree`, `minecraft` |
| what is the difference between TCP and UDP | `tcp`, `udp` |
| how do I create a python virtual environment? | `python virtual environment` |
| how high can a cat jump? | `cat jump` |

A result is relevant when its title plus one line of its snippet covers
every chunk. A lone chunk needs about two thirds of its words (both words
of "linux mint", so "mint tea" fails). With two or three chunks, a chunk
of one or two words needs all of them ("cat jump" needs both), and a
longer chunk all but one, so one misspelled word does not drop every
page. Questions that split into more than three chunks (long, detailed
questions) need about half of their chunks and half of each chunk. Plurals are reduced
("trees" matches "tree"), and Roman numerals ii-xii and number words
two-twelve read as digits ("world war 2" matches "World War II").
Prepositions are ignored, but the words after them are not: "in
Minecraft" makes Minecraft required.

A question of two or three chunks may miss one when the title carries
the rest, each carried chunk as a phrase (its words in order and
adjacent): "are people converting to windows 11" keeps "Users are finally
switching over to Windows 11", while "Jefferson v. Davis" does not carry
[jefferson davis].

The rule is measured against hand-labeled results in
`evaluation/relevance_labels.json` (`test_relevance_labels.py`): it keeps 90
of 93 good results and 34 of 78 junk ones (171 labels, 2026-12-25; before
2026-12-23, on the first 134 labels: 80 of 82 and 48 of 52).
Most remaining junk cannot be told apart by words: a company that shares
the topic's name (Abacus), pages in another language, other people's
posts for a personal question.

Discovery uses the same rule for its starting points: a site already in
the index becomes a seed only when its own title, URL, and snippet pass
it. A link is followed only when its URL and text contain the question's
topic words (both of two, at least half of more).

Limits: no synonyms ("venv" does not match "virtual environment", and
"moving to Windows 11" does not match "converting to Windows 11"); a topic
word on the asking list ("Find My iPhone") is ignored; questions written in
a non-Latin script cannot be split, so their results are not judged for
relevance.

**Excluded domains.** `[retrieval] excluded_domains` lists sites that are
never used as evidence (social media, homework-answer farms). They are also
sent to Tavily as `exclude_domains`, so they do not take result slots, and
discovery never fetches them. An empty value excludes nothing; leaving the
option out uses the built-in list.

**Shop search pages.** A shop's own search-result listing, such as
Amazon's `/s?k=linux+laptop`, is dropped (`search page`): it lists product
names and prices for another query. Amazon product pages are kept. Rules
are in `result_filter.SEARCH_PAGE_RULES`.

**Demoted sites.** `[retrieval] demoted_domains` (quora.com) lists sites
that are used but go after other results that match the question as well,
so they are the first cut by the five-result limit and the evidence
length. A demoted page that covers the question still ranks above one
that misses part of it.

**Wikipedia mirrors.** A page whose path is `/wiki/<article>` on another
site (owiki.org and other copies) counts as the same page as the
Wikipedia article: only the first one found is kept, usually the
article, since Wikipedia is searched before Tavily and Exa.

**One site.** `[retrieval] max_results_per_site` (2) keeps at most that
many results from one site (host without "www."), in each provider's
results and again when providers' results are combined. Four of five
results for "What is the longest day of the year?" were near-copies from
cgaa.org, some contradicting the others. Tavily is asked for
`max_results` (10) per search, at the same credit cost, so capped or
filtered results leave others to use; the chain uses at most five.

**Language.** `[tavily] language = en` asks Tavily to return only English
results. `[retrieval] latin_script_only` drops results from any provider
written mostly in a non-Latin script (Chinese, Japanese, Cyrillic, ...),
unless the question is; it cannot tell English from Spanish or German.

The search cache keeps each provider's unfiltered response, so changing
these settings also applies to cached results. Saved search artifacts hold
only the results that passed.

## Files

Under `data/local_search/` (`[runtime] data_root`):

| Path                               | Contents                               |
|------------------------------------|----------------------------------------|
| `artifacts/web/search_*.json`      | saved web search results (indexed)     |
| `artifacts/web/pages/`             | pages fetched by discovery, with source |
| `retrieval/outcome_cache.json`     | per-provider cached outcomes           |
| `retrieval/provider_state.json`    | backoff, circuit breaker, suspension   |
| `retrieval/provider_usage.json`    | Tavily credits and Exa microdollars spent per month |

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
local-search eval-retrieval --max-credits 5      # paid search cap for this run (default 25; an Exa search counts 1)
local-search eval-retrieval --no-cache           # ignore cached outcomes (spends credits)
local-search eval-retrieval --json               # print the full run record
```

The run uses the same result filter as real searches, so the results it
records are the ones a model would get; the run record counts what the
filter removed for each question, by reason. For each question it prints
the status, the provider, relevant results out of all results, Tavily
credits spent, and time. Flags mark web questions with
nothing relevant, results from a question's bad example sources, and
questions that did not need the web but got results anyway.

* Relevance uses the chunk rule above on each result's title and snippet.
* Cached outcomes are reused by default, so repeat runs are free. Once the
  cap is reached, Tavily declines new searches but its cached results are
  still used.
* Each run is saved to `data/local_search/evaluation/retrieval_<time>.json`
  for comparison with later runs.

### Answer evaluation

`local-ai-search eval-answers` asks the same questions through the full
integrated path (intent gate, evidence, prompt, `local_ai`) and checks the
answers:

```bash
local-ai-search eval-answers                                  # all questions, chat model, 2 rounds
local-ai-search eval-answers --id ck3-putin-character         # one question; repeat --id for more
local-ai-search eval-answers --model qwen2.5:3b --model qwen3:4b   # compare models
local-ai-search eval-answers --rounds 3                       # ask each question 3 times
local-ai-search eval-answers --evidence-from data/local_ai_search/evaluation/answers_<time>.json
```

* Evidence is gathered once per question and shared by every model and
  round. `--evidence-from` reuses the evidence stored in an earlier run:
  no search, no Tavily credits, and identical evidence, so only the model
  or prompt changes between runs. A fresh run searches like a normal
  question (cached results first; at most one Tavily search per question,
  within the monthly budget).
* `evaluation/answer_checks.json` holds patterns per question: facts that
  must appear and claims that must not (a claim's `unless` patterns excuse
  an answer that qualifies it). Unconfirmed questions get no fact
  checks. Each answer is also checked for citations that name no evidence
  item, evidence that was not cited, opening by repeating the question,
  and refusing (a short answer that only says the sources did not answer).
* `--max-credits N` caps new paid searches (Tavily, Exa) in a fresh run;
  after N, later questions use discovery, Wikipedia and cached results only (`local-search web-search
  --no-paid`). The summary reports the credits used.
* The prompt gives the day the evidence was gathered as today's date
  (`settings.today`), so a rerun on old evidence is not asked about a
  later day.
* Each question is asked `--rounds` times; questions whose fact count
  changes between rounds are listed as inconsistent.
* Answers are repeatable: round N is sampled with seed N (`local-ai chat
  --seed`), and each model starts with the same warm-up request, so a
  rerun on the same evidence and prompt gives the same answers, and a
  difference between runs comes from the change being measured. The
  seeds are recorded in the run's `settings`.
* Answers use the `eval-answers` session with history excluded, cleared
  before and after the run.
* Each run writes `data/local_ai_search/evaluation/answers_<time>.json`
  (the record, with the evidence) and `answers_<time>.md`, a review file
  that lists every answer with the question's must_contain and
  must_not_contain items for a person to judge what patterns cannot.

## Trace

`trace` explains where an answer's evidence came from. It only reads the
logs: no search, no Tavily credits.

```bash
local-ai-search trace "How high can a cat jump?"
local-search trace "How high can a cat jump?"
```

`local-ai-search trace` shows the last answer to the question: how the
intent gate routed it, whether the evidence came from saved evidence for
the same question, a related earlier search, or a new web search, and the
numbered sources the model was given. It then shows `local-search trace`
for the search that saved that evidence, which can be an earlier search
for a different question.

It also shows the answer's checkpoints: how much text each source gave the
model, which corrections changed its words, and the names, quotes and numbers
that are in no source or are cited to the wrong one. `local-ai-search checks
--days 7` adds these up over all answers and lists the worst.

`local-search trace` shows the last web search for a question:

* the words looked up in the local index and the question's topic groups
* each candidate seed site, whether discovery started from it, and how many
  topic groups it covers
* every page fetched: failed, kept, rejected, or a duplicate, with the
  question words it contains and lacks
* results the result filter removed, with the reason
* each provider tried or skipped, in order, and whether the search stopped
  because a provider returned enough results
* the results saved

The events behind it are `answer.evidence` (local_ai_search),
`discovery.seeds`, `discovery.page`, `retrieval.filter`, and the
`details` of `retrieval.done` (local_search). Searches logged before these
events show only what was logged then.

Questions are matched without regard to case or spacing. `trace` is a
command name, so a question that starts with the word "trace" must be
asked with a different first word.

Tests write their logs to a temporary folder (`conftest.py`, and
`LOCAL_AI_LOG_DIR` for `local-ai` subprocesses), so the real logs only
hold real runs.

## Tests

Tests never use the network. `LOCAL_SEARCH_DISABLE_NETWORK=1` makes network
providers skip, and the test fixtures replace DNS and HTTP.
