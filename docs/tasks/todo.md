# Todo: milestone 4, cleaning

One task ≈ one commit. Each task: write the test first, make it pass, run `/verify`, commit. Plan: [plan.md](plan.md). Expected values in tests come from hand counts on small tables or a second tool, never from the code under test. Approved test changes (2026-12-14): `test_graph` and `test_cli`, expected values only (see `plan.md`).

## Phase 0: leftovers

### T1: M3 leftovers (XS)

- [x] Delete the empty `tests/cassettes/` folder
- [x] CLAUDE.md: "(cassettes filter auth headers)" → "(saved replies never hold the key)"
- Files: `tests/cassettes/`, `CLAUDE.md`

## Phase 1: the clean engine

### T2: Promises in `Impact` (S)

- [x] `Impact` gains `fill_value`, `cap_low`, `cap_high` (set by `measure`, exact numbers; the prompt still shows them rounded) and `lost` (values `parse_type` cannot convert)
- [x] The prompt for a lossy convert reads `convert Quantity to integer   -> 5000 cells (100.00%), 1 value becomes missing (0.02%)   y/n/note:` (the share is of the cells being converted)
- [x] Only new tests: no existing expected value changes (no test compares whole `Impact` objects)
- [x] Hand-counted test: `["12", "abc", "7"]` → integer: `lost` 1; fill median of `[1, 1, 1, 5, 9]` → 1; IQR limits of the sample's `Quantity` → −12.5 to 23.5
- Files: `src/eda_agent/schemas.py`, `src/eda_agent/stages/impact.py`, `src/eda_agent/approval.py`, `tests/test_impact.py`, `tests/test_approval.py`
- Note: `fill_value` is an int, float or text (dates and text stay text; Clean casts back to the column type); a fixed fill keeps `operation.value`. Added `_lost()` in `impact.py`. No existing test changed: 8 new tests in `test_impact` and `test_approval`.

### T3: Clean, text and row operations (M)

- [x] `clean()` adds `__row_id`, runs approved operations in the fixed order, writes `cleaned.parquet` and `cleaned.csv` without `__row_id`; declined and dismissed operations never run
- [x] `merge_categories`, `trim_whitespace` (`\s`, whitespace-only cells left alone), `blank_to_missing`, `drop_duplicates` (groups on every column except `__row_id`, keeps the lowest `__row_id`), `drop_rows_where` (bound values, as `measure`)
- [x] One apply function per operation kind, looked up in a table, so T5's test can swap in a faulty one
- [x] Order test: the MUG table (`"MUG "` and `"MUG"`, both 6) with dedup ranked above trim → 1 row
- [x] Sample test: dedup drops 79 rows; trim changes 962 `Description` cells
- Files: `src/eda_agent/stages/clean.py`, `src/eda_agent/stages/impact.py` (helpers public), `tests/test_clean.py`
- Note: `clean(parquet_path, saved: SavedPlan, run_dir) -> CleaningLog` (`CleanedOperation`, `CleaningLog` in `schemas.py`). Each kind has an apply function in the `APPLY` table that returns `(select_sql, params)`; the runner builds one new table per operation (T5's undo keeps or drops it, and swaps a faulty function in through `APPLY`). The hidden row number is `__row_id`, from `file_row_number`; a column of that name is refused. `drop_rows_where` uses `IS NOT TRUE`, so rows with a missing value stay. Cap, fill and convert raise "not built yet" until T4. `impact.py` now exports `condition` and `quote`. Two deliberate breaks (plan order; `NOT` instead of `IS NOT TRUE`) fail the right tests.

### T4: Clean, cap, fill and convert (M)

- [x] `cap_outliers` uses the stored limits; `fill_missing` writes the stored value; `parse_type` runs last with `TRY_CAST`
- [x] Cap before fill: fill 0 + cap 5 to 90 → the filled cell stays 0
- [x] Promise test: the Price table (1, 1, 1, 5, 9, missing) with dedup approved → the missing cell gets 1, not 5
- [x] Convert-last test: `drop rows where CustomerID > 17000` + `convert CustomerID to text` → customer 9 is kept
- Files: `src/eda_agent/stages/clean.py`, `tests/test_clean.py`
- Note: cap limits on a whole-number column round inward in `measure` (`whole_limits`: -12.5 and 23.5 become -12 and 23; outward if inward would cross), so the prompt shows what is written and the column keeps its type (you decided 2026-12-14). Approved test edits: the one assertion in `test_impact` (`limits -1.7 to 11.7` → `limits -1 to 11`), and my own T2 tests for the cap limits. Apply functions now take `(op, impact, src)`; cap and fill read the promised numbers from `Impact`, convert uses `TRY_CAST`. Cap is a CASE (not `least/greatest`, which would fill missing cells). DECIMAL columns are not in the profile's number types, so they are not capped or filled (same as M3). Three deliberate breaks (limit swapped, fill cast to text, fill before cap) fail the right tests.

### T5: Cell check and undo (M)

- [x] `cell_check()` counts changed cells per column and removed rows, joined on `__row_id`, with `IS DISTINCT FROM` on both sides cast to text (so missing → value, value → missing and a type change all count); says in or out of scope
- [x] Actual count = cells whose text form changed or became missing, or rows removed. For a convert it is the cells converted (17850 → "17850" changes no text, so the cell check alone would say 0); the lost values show in `changed_cells`
- [x] Out of scope (a faulty apply function swapped in through T3's table: it also edits another column, or drops a row in a cell operation) → undone, the table before it is kept, the next operation still runs
- [x] `cleaning_log.json` lists each operation that ran: planned count, actual count, status, changed cells per column
- [x] Planned 2 → actual 1 (the cap example) is `applied`, not undone
- [x] Actual above planned (blank→missing, then `drop rows where Description is missing`: planned 12 → actual 15) is `applied` and marked `more_than_planned`
- Files: `src/eda_agent/stages/verify.py`, `src/eda_agent/stages/clean.py`, `src/eda_agent/schemas.py`, `tests/test_verify.py`
- [x] An operation that raises a DuckDB error is undone too, with `error: <first line>` as its reason, and cleaning goes on (decided at Checkpoint A, 2026-12-14)
- Note: `cell_check(con, before, after, op, row_id)` in `verify.py` returns `CellCheck` (changed cells per column, rows removed, rows added, in scope, one-line problem). `clean(..., apply=)` takes the apply table, so tests swap in a faulty function. An undone operation's new table is dropped and the next one starts from the table before it. `cleaning_log.json` is written by `clean()`; `CleanedOperation` now has `actual`, `more_than_planned` and `check`. My own T3 file-list test now expects `cleaning_log.json`. On the real sample (dedup, zero prices, trim, negative quantity, cap, fill, convert) nothing is undone: negative-quantity drop planned 72 → actual 70, cap 572 → 558, a fill of Description 12 → 0 (those rows were dropped as zero-price rows first). Three deliberate breaks (plain `<>`, always keep, never mark) fail the right tests. Demo numbers hand-counted in plain DuckDB (trim 962, dedup 79, zero price 12, negative quantity 70 left, cap 558, convert 3,646). Convert's `actual` is the cells converted (changed from "text changed" at Checkpoint A: 17850 → "17850" changes no text).

### Checkpoint A (after T5)

- [x] `/verify` passes; the engine cleans the sample in a test with hand-counted numbers; review with you
- Done 2026-12-14: the engine cleans the sample with hand-counted numbers; advisor reviewed; you chose undo-and-go-on for a crashing operation.

## Phase 2: wire it in and show it

### T6: Graph node and files (M)

- [x] Node `cleaner` after `approve`: writes `plan.json`, runs `clean()`, then `profile(..., name="profile_clean.json")`
- [x] `test_graph` updated (approved): files, step order, state keys
- Files: `src/eda_agent/graph.py`, `src/eda_agent/stages/profile.py`, `src/eda_agent/stages/report.py`, `tests/test_graph.py`, `tests/test_profile.py`
- Note: node `cleaner` (after `approve`) saves `plan.json`, reads it back as a `SavedPlan` and cleans from that, so the file really is the contract; it also profiles `cleaned.parquet` into `profile_clean.json` (`profile()` takes a file name). `report_step` no longer writes `plan.json`. New state keys `cleaning` and `cleaned_profile`. Approved test edits: file lists in `test_graph` and the first one in `test_cli`, step order, state keys. New tests: cleaned copy and `profile_clean.json` in `test_graph`, the sample ends at 4,909 rows in `test_cli`, the file name in `test_profile`. Real sample run: input 5,000 rows, cleaned 4,909 with no duplicates; I4 962, I1 79, I3 12, all applied. Known gap for T8: a column called `__row_id` raises a traceback (one-line message later).

### T7: Report and CLI line (M)

- [x] Report "Cleaning" section: one line per operation (what, planned, actual, ✓, `⚠ more than planned`, or undone in red with the reason)
- [x] Before/after table per column (rows, missing, distinct), plus "left after cleaning": duplicate rows and new missing values after convert
- [x] CLI prints `Cleaned: runs/<time>/cleaned.csv (N rows, N applied, N undone)` before the `Report:` line
- [x] `test_cli` updated (approved): output line, file lists
- Files: `src/eda_agent/stages/report.py`, `src/eda_agent/templates/report.html.j2`, `src/eda_agent/cli.py`, `tests/test_report.py`, `tests/test_cli.py`
- Note: `report()` takes `cleaning` and `cleaned_profile`; with them it adds `<h2>Cleaning</h2>` (rows before → after, one line per operation: planned, actual, `✓ applied`, `⚠ more than planned` or `undone: <reason>` in red), `Before and after` (missing and distinct per column) and `Left after cleaning` (duplicate rows still there, values a convert turned into missing; shown only when there is something). `CleanedOperation` gained `lost` (cells a convert turned into missing, counted by `clean`). The CLI prints `Cleaned: ... (N rows, N applied, N undone)` read from `cleaning_log.json`, only if that file exists (two existing `test_cli` tests stand in for the whole pipeline and write no files; I did not touch them). Approved test edits: the sample run's printed output in `test_cli`. Real sample report read: 5,000 → 4,909 rows, I4 962, I1 79, I3 12, all ✓; `Description` missing 12 → 0 (those rows were the zero-price rows).

### Checkpoint B (after T7)

- [x] `/verify` passes on the hand-written sample replies; you read the report; one real paid run only if you ask
- Done 2026-12-14: you read the sample report and said OK; the advisor reviewed T7 first (one fix: the convert column is a field now).

## Phase 3: ship

### T8: Docs and `/verify` (S)

- [x] `architecture.md` "Built so far", README usage and the CSV-format note, `handoff.md` (M4 → M5)
- [x] `/verify` step 3 also checks `cleaned.csv`, `cleaning_log.json`, `profile_clean.json`, and that `profile_clean.json` says `rows` 4909 (hand count in DuckDB: 4921 distinct rows, minus 12 with `UnitPrice` 0; with `--yes` the saved replies approve dedup and that drop, and the negative-Quantity drop stays dismissed)
- Files: `docs/`, `README.md`, `.claude/skills/verify/SKILL.md`
- Also done: a column named `__row_id` is refused at ingest with a one-line error (before any Qwen call); `clean()` keeps its own guard. README gets the new files, the planned/actual/⚠ words and the `cleaned.csv` text note. `/verify` step 3 checks the 9 files, the `Cleaned:` line, 4,909 rows in `profile_clean.json`, and 3 applied operations in the log. Handoff lists the M4 limits (convert last, DECIMAL, csv text, memory, the `Cleaned:` guard).

### T9: PR

- [x] `review-2axis` on the branch; fix real findings
- [x] PR → `main` with the `pr` skill; ask before push (PR #4, opened 2026-12-14)
- [x] CI green; you approve and merge (no squash) (2 checks green; merged 2026-12-14)
- Review 2026-12-14 (Standards + Spec), fixed: dropping every row crashed the cleaned profile (`null_pct` divided by zero); a column named `__ROW_ID` slipped past the case-sensitive guards; an undone operation still showed a non-zero `actual`; stale docs (README, PRD, architecture, plan Interfaces and rule 10); `ROW_ID` moved to `schemas.py` (ingest no longer imports clean); `clean()` split into `_run` per operation, tables renamed `table_N` (glossary: a Step is a stage or agent); the plural wording is one helper (`describe_lost`). Left as they are: the `check` field name on `CleanedOperation` (a rename touches many tests and JSON), the `apply=` test seam, the `Cleaned:` guard, `cleaner` in `graph.py` (small), and `measure()` having no `SET TimeZone` (from M3, in the handoff).
- Found by the advisor's probe: a column named `file_row_number` made DuckDB fail inside `clean()` (the name of the option that numbers rows), after the paid calls. Both reserved names (`__row_id`, `file_row_number`, any case) are now refused at ingest with one line, and in `clean()` as a backstop.
