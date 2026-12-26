# Dependencies

## Philosophy

`local_ai_search` integrates existing tools.

It does not replace them.

The project assumes:

```text
local_ai_search
    depends on
        local_search
        local_ai
```

All three packages live in this repository under `src/` and are installed
together.

Cross-package calls from `local_ai_search` go through
`local_ai_search/adapters/` (decision 2026-12-21 In-process adapter
boundary). Some modules still import `local_ai` directly; moving them
behind adapters is tracked in Phase 2.3.0.2. Evidence still crosses the
boundary as versioned JSON from `local-search` commands.

## Required Commands

The following commands must be available:

```bash
local-ai-search
local-search
local-ai
```

Verify:

```bash
which local-ai-search
which local-search
which local-ai
```

## local_search Dependency

`local_search` is responsible for:

```text
- indexing
- retrieval
- search providers
- artifact persistence
- artifact cleanup
- evidence generation
```

`local_ai_search` consumes evidence through:

```bash
local-search evidence PATH
```

Example:

```bash
local-search evidence artifact.json
```

`local_ai_search` should not parse raw artifacts directly at the first integration boundary.

## local_ai Dependency

`local_ai` is responsible for:

```text
- model interaction
- prompt construction
- shell UX
- profiles
- workspaces
```

`local_ai_search` may delegate AI operations to `local_ai`.

## Installation

From the repository root, in its virtual environment:

```bash
cd ~/local_ai_search
source .venv/bin/activate

pip install -e .
```

Verify:

```bash
local-search status
local-ai status
local-ai-search status
```

## Runtime Dependency

AI-backed commands require Ollama.

Verify:

```bash
bash ~/scripts/ollama_status.sh
```

or:

```bash
local-ai doctor
```

Search-only operations do not require Ollama.

Web retrieval needs network access. Discovery and Wikipedia need no
account; Tavily and Exa are optional and need API keys outside the
repository; see `web-retrieval.md`.

## Ecosystem Verification

Verify the complete stack:

```bash
local-ai-search doctor
```

Verify only the integration layer:

```bash
local-ai-search doctor --self
```

