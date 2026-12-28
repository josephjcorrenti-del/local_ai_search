    # Decisions for review

Written 2026-12-28. Nothing here is in force yet. For each one, write
**yes**, **no**, or a change on the "Joe:" line. Accepted ones move to
`decisions.md`, and this file is deleted when it is empty.

| # | Decision | In one line |
|---|----------|-------------|
| 1 | Speed target | 15 s for a new web question, 10 s for a saved one |
| 2 | Search budget | Fast paid search until 500 searches are left, then save |
| 3 | Common Crawl | Not for finding answers; maybe later for ranking sites |
| 4 | Prompt ownership | Prompts stay in `local_ai_search`, where they are |
| 5 | When sources are enough | Nothing found means saying so, not guessing |
| 6 | Which sources to trust | Keep today's rules; two additions for later |
| 7 | Built for small models | Judge everything by how the 3B model uses it |

## 1. Speed target

**Decision**

- On the dev box, half of new web questions are answered within 15 seconds,
  and half of those with a saved search within 10.
- A step that adds more than 2 seconds stays in the normal path only if it
  makes answers better.
- A speed change is compared on the same questions before it is kept, and
  dropped if answers get worse.

**Why:** a new search takes 13.1 s at the median, before the model starts
writing. Page discovery is 13.0 s of that; the wikis, Exa and Tavily together
take 1.0 s. The model then takes about 8 s, sometimes over 20.

**What it means:** with decision 2, a typical new question should take about
10 s instead of 20 or more. That is an estimate, not a measurement.

Joe: yes

## 2. Search budget: fast first, then saving

**Decision**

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

**To decide:** is 500 right for both together? The alternative is a limit for
each provider, for example 200 for Tavily and 300 for Exa.

Joe:  Yes.  500 for both.

## 3. Common Crawl

**Decision**

- Do not use Common Crawl to find or read pages for an answer.
- Keep its site rankings as an idea for decision 6, to be tried only if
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

Joe: yes

## 4. Who owns the prompts

**Decision**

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

Joe: Yes.  leave it.

## 5. When sources are enough

**Decision** (the 2026-12-21 proposal, with one change)

- A page counts only if it is about the question.
- With fewer sources than wanted, answer from them and show a warning.
- When a new search fails, older saved results may be used, with a warning.
- **Changed:** when a web search finds nothing, say so. Do not let the model
  answer from memory.

**Why the change:** with no sources the model made things up, such as Vladimir
Putin being a playable ruler in a game.

**Not built yet:** a search that found too little is still reused for 24 hours.

Joe: yes

## 6. Which sources to trust

**Decision** (the 2026-12-21 proposal, as built)

- English only by default. Other scripts and other-language Wikipedias are
  dropped.
- Social media, content farms and AI chat sites are blocked by a list.
- Quora is used only after others, and Wikipedia goes first among equals.
- At most two pages from one site.

**For later:** put Reddit below others too, and prefer official and primary
sources in general.

Joe: yes

## 7. Built for small models

**Decision** (the 2026-12-21 proposal, with what we learned)

- Every choice is judged by how well the small model (qwen2.5:3b) uses it.
- Give it few sources, best first.
- Put important notes right beside the question. It ignores general rules.
- Whatever must always hold is done in code, not asked for in the prompt.

**Tabled:** checking that an answer agrees with the sources it cites.

Joe: yes
