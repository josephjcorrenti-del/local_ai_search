# Sub-question search (design)

Status: built 2026-12-24 behind `[integration] sub_questions = true`
(step 2, results below). Step 3 was measured on the thin questions only
(2026-12-24, splitting on vs off; see the todo list); a full measurement
is still open. Sections 1-6 are the design as approved; "Build" records
what was built.

## Problem

One web search per question works when one page can answer it. Fresh
evaluation (`answers_20261223223135`, facts 83/102) shows the questions
where it cannot:

| Question | Sources | Why one search fails |
|---|---|---|
| is there a playable character in CK3 that may help explain Putin's invasion of Ukraine? | 0 | no page is about CK3 *and* Putin; the answer joins two topics (CK3's Kievan Rus rulers, the history Putin cites) |
| what franchise is concerned about winter coming | 0 | a riddle: the pages say "winter is coming" and "Game of Thrones", never "concerned" |
| are people converting to windows 11 | 1 | pages say "upgrading", "switching", "market share"; the question's words reject them |
| who was the first governor of the mars colony? | 2 | false premise; the useful pages say no Mars colony exists |

Search rules cannot fix these: requiring fewer words brings back as much
junk as good pages (measured in `decisions.md`, "Relevance pass"). What
the questions need is *different searches*, phrased the way pages are
written: "CK3 Kievan Rus characters", "Putin historical claims Ukraine",
"Windows 11 market share 2026". Writing those takes knowledge of the
topic, which the model has and the search code does not.

## Proposal

When the normal search comes back thin, the chat model writes up to three
short searches; each runs through the existing retrieval chain; their
results are merged; the model answers the original question from the
merged sources.

```text
question
  -> normal search (unchanged)
  -> enough sources (3 or more)?  yes -> answer, as today
  -> no: local-ai plan "<question>"      (model proposes searches)
     -> orchestrator checks the plan     (code decides what to trust)
     -> local-search web-search, once per sub-question
     -> merge: dedupe, at most 2 per site, sources labeled by sub-question
     -> answer the original question
```

### 1. When to split

Only after the normal search, and only when it found fewer than
`[integration] sub_question_min_sources` (3) sources. Most questions
(24 of the 27 that search in the evaluation) get 3 or more and pay
nothing extra.

Not split: routes that do not search (`model_only`, `model_knowledge`),
and time-critical questions (price, weather, "today"), where one more
search for the same thing is the better retry.

### 2. Planning: the model proposes

A new `local-ai plan QUESTION` command (in `local_ai`, like `local-ai
spell`) returns JSON: `{"searches": ["...", "..."]}`. Same chat model
(qwen2.5:3b), temperature 0, a JSON schema, and a few worked examples:

```text
is there a playable character in CK3 that may help explain Putin's invasion of Ukraine?
  -> ["CK3 Kievan Rus playable characters", "history Putin cites for invading Ukraine"]
are people converting to windows 11
  -> ["Windows 11 market share 2026", "Windows 10 users upgrading to Windows 11"]
```

One model only. A second model (phi3:mini was suggested) does not fit in
4 GB of VRAM with qwen2.5:3b, so each switch reloads a model, and
phi3:mini was the weakest model tested (`decisions.md`, "Chat model").

### 3. Checking: the code decides

As with spelling, the model only proposes. The orchestrator keeps a
search only when it:

- has 2 to 10 words, and is not the original question again
- shares a topic word or name with the question (no drifting to another
  subject); new words are allowed, since that is the point
- is not a duplicate of another kept search

At most 3 are kept, and every name in the question (CK3, Putin, Ukraine)
must appear in at least one kept search, or the plan is dropped and the
answer uses the thin evidence it has, as today.

### 4. Searching

Each kept search runs through `local-search web-search` unchanged:
discovery, then Tavily (now discovery, Wikipedia, Tavily, Exa), the
result filter, the outcome cache. Searches
run one after another (the dev box has one GPU and one network link;
parallel runs gain little and complicate logs).

Cost per split question: up to 3 Tavily credits (each search costs one
only if discovery finds fewer than five). The evaluation's credit cap
already counts every paid search (`paid_searches`).

### 5. Merging

In the orchestrator, from the evidence packages:

- take sources round-robin across sub-questions (best of each first),
  dedupe by URL, at most 2 per site, up to 6 sources and the existing
  evidence character limit (`evidence_max_chars`, 4000 then, 8000 now)
- keep the original search's sources first, if it found any
- label each source with the search that found it

### 6. Answering

The prompt gains a short block naming the searches and grouping the
sources under them, and one rule: "Answer the question, not the searches;
join the sources only where they connect." The existing source and
citation rules stay. The CLI prints the searches ("searched for: ...")
and the source list as today. `trace` shows each sub-search.

## Costs

| | Estimate (dev box) |
|---|---|
| planning call | 2-4 s (one short JSON answer) |
| each sub-search | 1-6 s (discovery crawl, Tavily); measured up to 29 s, now capped at 15 s for discovery (`discovery_max_seconds`) |
| split question total | +5 to +20 s |
| credits | up to 3 per split question |

Questions that are not split cost nothing more.

## Risks

- **Bad plans.** A 3B model may write searches that drift or restate the
  question. The checks drop the worst; the experiment below measures the
  rest before anything is built.
- **False premises.** "Governor of the Mars colony" could become "Mars
  colony governor list" and find fiction (the evaluation already found a
  *For All Mankind* wiki page). The answer rules on disagreement and
  "say so when sources don't support it" must hold; the Mars question is
  in the evaluation to catch this.
- **Joining facts that do not connect.** For CK3, the model may claim a
  link no source makes. Labeled sources and the "join only where they
  connect" rule are the guard; the CK3 checks need writing (its answer
  checks are still unconfirmed).

## Plan

1. **Planner experiment, no code in the app.** A scratch script runs the
   planning prompt on the thin questions above plus ~10 others; I check
   each plan by hand (drift, restating, usefulness). Like the spelling
   experiment, this decides whether a 3B model can plan at all, before
   building. No credits.
2. **Build** steps 2-6 behind `[integration] sub_questions = true`, with
   tests, `trace` support and docs.
3. **Measure** with `eval-answers` (credit cap ~25): the thin questions
   must gain sources and facts, and the other 24 must not lose any
   (they are not split, so they should not change).

## Planner experiment (step 1, 2026-12-23)

A scratch script asked qwen2.5:3b for plans on 15 questions (the four
thin ones, the franchise riddle, ten others), with the checks above. No
searches, no credits. Each plan took 2.3-6 s.

The first prompt (rules plus three unrelated examples) restated
questions and missed the riddle ("franchise related to winter coming").
The second prompt added three rules (search each of two joined topics on
its own; search the well-known phrase an unnamed thing describes; copy
names exactly) and two examples for them (Tolkien/WW1/LOTR, the box of
chocolates quote). The test questions are not used as examples.

Results with the second prompt:

| Question | Kept searches | Verdict |
|---|---|---|
| franchise / winter coming | "winter is coming game of thrones" | fixed: names the franchise |
| windows 11 | "percentage of Windows 10 users upgrading to Windows 11", "Windows 11 adoption rate" | good: the words pages use |
| mars colony | "first governor Mars colony", "history of human colonization on Mars" | mixed: the second finds pages that say there is none |
| CK3 / Putin | dropped every run: names Ukraine and CK3 missing ("Crusader Kings 3 Putin role") | not solved: never splits the two topics; dropping is right |
| ten others | close rewordings ("snowflake vs star schema architecture", "chmod 600 permissions") | harmless; not split in practice, they are not thin |

What changes in the design:

- **Checks:** up to 10 words (Windows 10 to 11 needs 9); names compared
  without case or punctuation ("Llama CPP" matches llama.cpp). Names in
  the question: words with digits or dots, or capitals after the first
  word. A search sharing no topic word is dropped ("game of thrones
  season plot"), which costs little: the first search already names it.
- **Repeatable plans:** the same prompt gave different CK3 plans on two
  runs at temperature 0, so the planner also sets Ollama's `seed`.
- **CK3 stays tabled:** a 3B model expands CK3 to "Crusader Kings 3" but
  does not separate the history Putin cites. The name check drops those
  plans, so the answer is no worse than today.

Expected gain: franchise and windows-11 should gain sources; mars may;
CK3 will not. Step 3 measures this.

## Build (step 2, 2026-12-24)

- `local-ai plan QUESTION` prints the proposed searches as a JSON list
  (`local_ai.chat.search_plan`: the experiment's second prompt,
  temperature 0, seed 42).
- `local_ai_search/sub_questions.py`: the checks (`plan_check`), merging
  (`evidence_merge`) and the split (`sub_question_evidence`), called from
  `resolve_evidence` after the normal search. Each sub-search goes through
  the exact cache, then the related cache or a web search, like any
  question. Merged sources keep the search that found them; snippets get
  an even share of `evidence_max_chars`.
- Settings: `[integration] sub_questions`, `sub_question_min_sources` (3),
  `sub_question_max_sources` (6).
- Not split: 3 or more sources, time-critical questions (the same words
  local_search uses to spend its freshness reserve), routes without a web
  search, a failed web search ("unavailable"), a planner error, a plan
  the checks drop.
- Shown: the CLI prints "too few sources; also searched for:" with each
  search and its source count before the answer; `trace` lists the
  sub-searches and, under each source, the search that found it. The
  prompt names the searches, labels each source "Found by", and adds
  "Answer the question, not the searches."
- Credits are summed into `paid_searches`, so the evaluation's cap counts
  them; a split question can pass the cap by up to 3.

First live runs (4 thin questions, 5 credits in all, 59 -> 64):

| Question | Before | After | Time |
|---|---|---|---|
| are people converting to windows 11 | 1 source | 5, answer cites 3 (73.81% of Windows PCs in Nov 2026) | 55 s |
| what franchise is concerned about winter coming | 0 | 3 winteriscoming.net/IMDb pages; answer weak (names Star Trek) | 18.5 s |
| who was the first governor of the mars colony? | 3 | not split (3 sources): answered from the For All Mankind wiki | 14 s |
| CK3 / Putin | 0 | plan dropped (misses CK3, Ukraine), as in the experiment | 10 s |

Found by the live runs (todo):

- **Time.** A sub-search runs discovery's crawl like any search: "Windows
  11 adoption rate" took 28.7 s (one page over 1 MB failed). The estimate
  of 1-6 s per search was low; the Windows answer took 55 s.
- **Plans still vary.** With the seed set, the franchise question was
  planned as "Game of Thrones winter coming" by `local-ai plan` and as
  "franchise associated with winter" seconds later in the answer run.
- **Three sources of fiction is not thin.** The Mars question had three
  sources, all about Mars governors in fiction or ancient Rome, so it was
  not split.

## Decisions (2026-12-23)

1. **Trigger:** split only when the search is thin. Comparisons are not
   split on their own.
2. **Credits:** up to 3 per split question is acceptable.
3. **Time:** +5 to +20 s on split questions is acceptable.
4. **Showing it:** print the sub-searches before the answer.

## Related, not in this design

- **Dates for time-critical questions.** "What is the weather in
  Philadelphia today?" got five weather pages, but from different days
  (an averages page, a forecast from Dec 20, one in Spanish). The model
  needs today's date (the evidence prompt does not give it) and the page
  dates to pick the right numbers; a separate small change to the prompt.
- Same page on two country domains (weatherandradar.in and .co.uk) passes
  the per-site cap; the same title on different hosts could count as one
  site.
