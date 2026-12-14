# Handoff: milestone 4 → milestone 5

Written 2026-12-14 at the end of milestone 4. Claims below may be stale: check the repo before relying on them.

## Where things stand

- **Milestone 4 (cleaning) is built** on `claude/m4-apply-and-verify-b576fa`. Left: the review, the PR, CI and the merge (T9 in `docs/tasks/todo.md`). Check whether it is merged before starting M5.
- `uv run eda-agent <csv> [--question TEXT] [--yes]` now also cleans a copy of the data. A run folder holds `data.parquet` (input, never changed), `profile.json`, `llm_log.jsonl`, `plan.json`, `cleaned.parquet`, `cleaned.csv`, `cleaning_log.json`, `profile_clean.json`, `report.html`. It prints `Cleaned: ... (N rows, N applied, N undone)`.
- What is real and what is a stub: "Built so far" in `docs/architecture.md`. Terms: `docs/GLOSSARY.md`. Decisions: M4 intent in `docs/prd.md`, ADR-0005, ADR-0014.
- On the sample with `--yes` and the hand-written replies: 5,000 rows → 4,909 (79 duplicates and 12 zero-price rows dropped, `Description` trimmed), none undone.

## Milestone 5: charts and insights

Start with `interview-me`, then `grill-with-docs`, then `planning-and-task-breakdown`. `plan.md` and `todo.md` still hold M4: replace them once the PR is merged. The question is answered here (it only steers ranking until now).

## What M5 can rely on

- **Use the cleaned data.** `cleaned.parquet` is the table to chart. `profile_clean.json` (`state["cleaned_profile"]`) is its profile. The stub `chart` and `insight` agents still receive `state["profile"]`, the input profile: switch them.
- **`cleaning_log.json`** (`CleaningLog`) says what each operation did: planned and actual counts, `applied` or `undone` (with the reason in `check.problem`), `more_than_planned`, `lost` (values a convert turned into missing). An insight about a column should know if its fix was undone.
- **Cell check** (`stages/verify.py`) compares every cell between two tables joined on the hidden `__row_id`. The eval (M7) can reuse it to count damaged cells.
- **Apply functions** are one table, `APPLY` in `stages/clean.py`, each returning `(select_sql, params)`; `clean(..., apply=)` takes another table, which is how tests make an operation misbehave.

## Known limits carried over

- Notes are recorded only; the AI re-planning from a note is M6. A badly formed CSV can load wrongly with no error (guard planned for M6).
- Constant columns and inf/nan are profile facts only. Input is UTF-8 CSV only. fg-data-profiling is not added yet (ADR-0001).
- Only `IngestError`, `ConfigError`, `LLMError` and `NoTerminalError` become one-line messages. A column named `__row_id` or `file_row_number` (any case) is refused at ingest with a one-line message, before any Qwen call (`reserved_name` in `schemas.py`).
- **New in M4:**
  - Convert runs last (ADR-0014). Values that do not convert become missing, and rows like `"12"` and `"12.0"` become equal only afterwards. The report lists what is left; nothing fixes it.
  - DECIMAL columns are not in the profile's number types, so `cap_outliers` and `fill_missing` do not support them (`cap_limits` would crash on one). CSV ingest never gives DECIMAL today; Parquet or SQL input (later) could.
  - `cleaned.csv` writes values the same but maybe in other text (`18` → `18.0` in a decimal column).
  - Clean keeps one DuckDB table per operation (it drops the older one); measure the memory before the public demo (M8).
  - The `Cleaned:` line prints only if `cleaning_log.json` exists. Two `test_cli` tests fake the whole pipeline and write no files, so I added the guard instead of editing them. A real run always writes the log.
  - The standalone replay script and re-applying a saved plan without the AI are M8 (ADR-0008).
  - `measure()` does not `SET TimeZone` the way `profile` and `clean` do, so a `fill_missing most_common` on a `TIMESTAMPTZ` column can hit the missing-tzdata error (found in the M4 review; from M3, not fixed).
  - `cap_outliers` stays in the whitelist and always asks; revisit after the eval (capping real wholesale quantities shrinks totals).

## How to work (user preferences)

- One step at a time; the user approves each step and every push and merge. Ask before `git push` and before merging to `main`.
- Key points only, plain words. For a choice, show what the user types and sees: one prompt line, then "A gives X in the file, B gives Y". A table of numbers or a long explanation did not land three times in the M4 grill.
- No Claude attribution in commits or PRs (see `CLAUDE.md` Lessons).
- Never edit, loosen or delete a test to make code pass. Expected values come from hand counts or plain DuckDB, never from the code under test. Ask first for an existing test; say so in the commit when an approved test string changes.
- Paid Qwen calls only when the user says so.
- The user runs Sonnet with `/advisor opus`; call the advisor before substantive work, at checkpoints and before declaring done. Run the `/verify` skill itself before each commit.

## Gotchas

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
