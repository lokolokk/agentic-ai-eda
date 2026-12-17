# Handoff: milestone 5 → milestone 6

Written 2026-12-17 at the end of milestone 5. Claims below may be stale: check the repo before relying on them.

## Where things stand

- **Milestone 5 (charts and insights) is built** on `claude/m5-charts-insights-3d41ba`. Left: the PR, CI and the merge (T10 in `docs/tasks/todo.md`). Check whether it is merged before starting M6.
- `uv run eda-agent <csv> [--question TEXT] [--yes]` cleans, then charts and answers. A run folder also holds `insights.json`. It prints `Cleaned:`, `Answer:` (with a question) and `Report: ... (N findings, N charts, N dropped)`.
- What is built: "Built so far" in `docs/architecture.md`. Terms: `docs/GLOSSARY.md`. Decisions: M5 intent in `docs/prd.md`, ADR-0006, ADR-0007, ADR-0015.

## Milestone 6: the app, with chat mode

The goal was re-confirmed on 2026-12-16: read "Project intent" in `docs/prd.md` first. Start with `interview-me`, then `grill-with-docs`, then `planning-and-task-breakdown`. `plan.md` and `todo.md` still hold M5: replace them once the PR is merged.

What we expect to need (not designed yet):

- **First:** call the stage functions with no graph, to prove they work as tools for a router agent.
- The step bodies are closures inside `build_graph` (`graph.py`). Extract them so a router loop can reuse them; the pipeline graph stays as auto mode.
- A run folder holds one run. Cleaning again in a chat needs a folder per attempt, or files get overwritten.
- `question` is an input at the start. Chat passes it per turn; the agents already take it as an argument.
- An ADR for the router and its fixed tool menu.
- **Read-only SQL tool for Qwen** (user chose, 2026-12-17; see "SQL direction" in `docs/prd.md`). The hard parts: DuckDB can read and write other files unless that is switched off, and "summaries only" needs a real check.
- **Before the repo goes public:** a `table` spec grouped by a near-unique column (e.g. mean of Salary by an id) sends single rows' real values to Qwen today, against ADR-0009. Close this, together with the same risk in the SQL tool.
- Restyle the report with the app (answer card, finding cards, chart grid, data folded away, dropped claims as "what code caught").

## Known limits carried over

- **Ranking words are not checked.** "most", "highest" or "second-largest" in a `total` claim keeps its ✓ if the numbers match; only digits (`#2`, `2nd`) and `kind: top` are verified. Decided 2026-12-17: left for M7. Let the eval show how often it happens, then choose a prompt rule or a code check.
- A claim may only use its own row and the Total, so a comparison of two rows is dropped. The prompt asks for one row per sentence.
- `cannot_answer` text is shown as Qwen wrote it, unchecked.
- Only stdout is UTF-8. An error line with non-Latin text can still fail under a cp1252 stderr.
- Real Qwen plans cleaning differently between runs: the sample cleaned to 4,909 or 4,921 rows. A live demo should expect that. The eval (M7) should average over seeds.
- `tests/replies/sample/` stays hand-written: it holds a planted wrong claim (Norway, 75 not 73) that tests rely on. To re-record one agent in `recorded/`, delete its `.json` and `.sha256` and run the live test.
- Carried from M4:
  - Notes are recorded only. A badly formed CSV can load wrongly with no error. DECIMAL columns are not number types. `measure()` does not `SET TimeZone`.
  - Convert runs last (ADR-0014); values that do not convert become missing, and nothing fixes what is left.
  - `cleaned.csv` holds the same values but the text may differ from the input (`18` → `18.0`).
  - Clean keeps one DuckDB table per operation: measure the memory before the demo.
  - `cap_outliers` always asks; revisit after the eval.
  - Only `IngestError`, `ConfigError`, `LLMError` and `NoTerminalError` become one-line messages.

## How to work (user preferences)

- One task at a time: stop after each task and wait for the user's go, not only at checkpoints.
- Expected values in tests come from hand counts or plain DuckDB, never from the code under test.
- Run the `/verify` skill before each code commit. Call the advisor before substantive work, at checkpoints and before declaring done.
- For a choice, show what the user types and sees: "you type X, you see Y".
- Ask before `git push` and before merging to `main`. Ask before editing an existing test, and before paid Qwen calls.
- The user has ADHD: key points only, plain words, one question at a time. Explain with a tiny everyday example or "you type X, you see Y" before any detail.
- No Claude attribution in commits or PRs (see `CLAUDE.md` Lessons).

## Gotchas

- **In a worktree there is no `.env`.** It lives in the main checkout: `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env ...`.
- **`.env` is off limits to the agent.** Run scripts that need the key with `uv run --env-file .env ...`.
- **Qwen:** Singapore workspace key and workspace URL. Strict `json_schema` works (ADR-0003); temperature 0 is accepted.
- **Qwen settings are removed from the environment in every non-`live` test** (`tests/conftest.py`).
- **Saved replies:** hand-written ones (`tests/replies/tiny`, `sample`) feed the prompt, restore and note tests and `/verify` step 3. Recorded ones (`tests/replies/recorded/`) carry fingerprints; re-record with `uv run --env-file .env pytest -m live tests/test_live.py` (paid). Their fingerprints hash the profile text; if CI says "saved reply is stale", check float formatting first.
- **Terminal check:** `cli._has_terminal()` also asks Windows for the console mode. In PowerShell, unset `EDA_AGENT_REPLIES` after `/verify` step 3.
- **DuckDB 2.0:** relations have no `fetchone()`. A connection refuses a new query while a result is unfinished. Paths with `[ ] * ?` are read as patterns (`glob.escape`). CSV ingest turns empty cells into missing. `row_number() OVER ()` has no guaranteed order: use `read_parquet(..., file_row_number=true)`. `NOT (cond)` drops rows where `cond` is NULL: use `(cond) IS NOT TRUE`. `least`/`greatest` skip NULLs and would fill them: use `CASE`. Bound `?` works inside `CREATE TABLE ... AS`.
- **LangGraph:** a node cannot share its name with a state key. Config and the sender are never in graph state. No LLM call may sit above `interrupt()`.
- **Jinja2:** `select_autoescape` ignores `.j2` files, so `autoescape=True` is set directly.
- **Windows console:** printing the report's `→` or `✓` from a one-off Python command fails under cp1252; set `PYTHONIOENCODING=utf-8`.
- **Shell:** a hook rewrites commands (`rtk`); `rg` is not on PATH (harmless warning). CRLF warnings on commit are harmless.
- **Cleanup the user may want:** old branches and old folders in `runs/`.
