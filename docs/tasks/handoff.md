# Handoff: milestone 3 → milestone 4

Written 2026-12-13 at the end of milestone 3. Claims below may be stale: check the repo before relying on them.

## Where things stand

- **Milestone 3 (LLM brain) is built** on `m3-llm-brain`. T15 (review, PR, CI, merge) is left: check whether it is merged before starting M4.
- `uv run eda-agent <csv> [--question TEXT] [--yes]` runs ingest, profile, rules, Inspector, Planner, measure, approve, report. It writes `data.parquet`, `profile.json`, `llm_log.jsonl`, `plan.json`, `report.html`. **The data is never changed.**
- What is real and what is a stub: "Built so far" in `docs/architecture.md`. Terms: `docs/GLOSSARY.md`. Decisions: `docs/prd.md` (M3 intent) and ADR-0013.
- Checked on real Qwen (`qwen4-max`, temperature 0, 2026-12-13): the sample runs end to end, no retries, about 2,100 + 2,500 tokens in.

## Milestone 4: cleaning

Apply the approved operations, re-profile, and show what each one changed (see the milestone map in `docs/prd.md`). Start with `interview-me`, then `grill-with-docs`, then `planning-and-task-breakdown`. `plan.md` and `todo.md` still hold M3: replace them once the PR is merged.

## What M4 can rely on

- **`plan.json` is the contract** (`SavedPlan` in `schemas.py`): the question plus, in plan order, each operation with its `impact` and its `decision` (`approved`, `note`, `source`: `auto`, `you` or `--yes`). Apply the operations with `approved: true`. Operations for dismissed issues are in the file with `approved: false` unless the user restored them.
- **Lossless operations run without asking** (`trim_whitespace`, `parse_type` when every value survives a round trip). Their decision has `source: auto`.
- **`measure()` in `stages/impact.py` already defines what each operation means.** Reuse it, do not re-derive it:
  - whitespace is `\s`, trimmed with `regexp_replace(col, '^\s+|\s+$', '', 'g')`, never `trim()`;
  - trim skips whitespace-only cells (they belong to `blank_to_missing`);
  - a whole-number fill value is `round()`ed, as `measure` shows;
  - merge mappings apply all at once (chains are refused by the Planner);
  - `cap_limits` computes cap limits; the LLM never types them;
  - comparison values are bound as numbers, not cast to the column type.
- **Notes are recorded only.** The AI re-planning from a note is M6.
- **The question is not answered yet.** It only steers ranking. Answering it is M5.

## Known limits carried over

- A badly formed CSV can load wrongly with no error (see Risks in `plan.md`). Guard planned for M6.
- Constant columns and inf/nan are profile facts only: no code flag, no issue kind, no operation (decided at checkpoint A).
- Only `IngestError`, `ConfigError`, `LLMError` and `NoTerminalError` become one-line messages. A crash in a later step shows a traceback.
- Input is UTF-8 CSV only. fg-data-profiling is not added yet (ADR-0001).
- Without a question, real Qwen ranks differently and adds its own issues (it added a "wrong type" issue on `CustomerID`, which then converts to text on its own because that is lossless). That is by design.
- Recorded replies hash the profile text, which prints raw `mean` and `std`. If CI says "saved reply is stale", check float formatting first.

## How to work (user preferences)

- One step at a time; the user approves each step and every push and merge.
- Key points only, plain words. Explain with what they type and what they see, on real project data; one analogy is fine.
- No Claude attribution in commits or PRs (see `CLAUDE.md` Lessons).
- Never edit, loosen or delete a test to make code pass. Expected values come from hand counts, never from the code under test.
- Paid Qwen calls only when the user says so.
- The user runs Sonnet with `/advisor opus`; call the advisor before substantive work and before declaring done.

## Gotchas

- **`.env` is off limits to the agent.** Run scripts that need the key with `uv run --env-file .env ...`.
- **Qwen:** Singapore workspace key and workspace URL. Strict `json_schema` works (ADR-0003); temperature 0 is accepted.
- **Qwen settings are removed from the environment in every non-`live` test** (`tests/conftest.py`). A test that forgets to fake Qwen fails instead of billing.
- **Saved replies:** hand-written ones (`tests/replies/tiny`, `sample`) feed the prompt, restore and note tests and `/verify` step 3. Recorded ones (`tests/replies/recorded/`) carry fingerprints; re-record with `uv run --env-file .env pytest -m live tests/test_live.py` (paid).
- **Terminal check:** `cli._has_terminal()` also asks Windows for the console mode, because `isatty()` is True for `< NUL`. In PowerShell, unset `EDA_AGENT_REPLIES` after `/verify` step 3.
- **DuckDB 2.0:** relations have no `fetchone()`. A connection refuses a new query while a result is unfinished. Paths with `[ ] * ?` are read as patterns. CSV ingest turns empty cells into missing.
- **LangGraph:** a node cannot share its name with a state key. Config and the sender are never in graph state. No LLM call may sit above `interrupt()`.
- **Jinja2:** `select_autoescape` ignores `.j2` files, so `autoescape=True` is set directly.
- **Shell:** a hook rewrites commands (`rtk`); `rg` is not on PATH (harmless warning). CRLF warnings on commit are harmless.
- **Cleanup the user may want:** old branches and old folders in `runs/`.
