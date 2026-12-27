local_search
  owns retrieval, indexing, artifacts, and evidence generation

local-ai-search inspect-evidence PATH
  calls: local-search evidence PATH --limit N --max-chars N
  validates retrieval_version and required fields
  enforces bounded evidence character count
  formats evidence for inspection
  logs evidence.inspect lifecycle events

local-search evidence PATH
  passes the saved results through the current result filter (excluded
  domains, script, relevance to the saved query, at most two per site), so
  a filter change applies to saved searches too
  reports dropped_by_filter: saved results the filter removed

local-ai-search, loading saved evidence (exact or related cache)
  uses the related cache only for the same question in other words
  treats a package with no results as a miss
  treats a package the filter thinned below the evidence limit as a miss,
  so a new search (often answered from the provider cache) runs instead
