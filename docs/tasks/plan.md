# Plan: milestone 4, cleaning

Source: [M4 intent in prd.md](../prd.md#milestone-4-intent-confirmed-2026-12-14), [ADR-0005](../adr/0005-verify-each-operation-by-re-profiling.md), [ADR-0014](../adr/0014-apply-operations-in-a-fixed-order.md). Tasks: [todo.md](todo.md). Milestone 3 is merged (PR #3); its plan is in git history.

## Overview

```
uv run eda-agent samples/online_retail_5k.csv --yes
→ ... approve (as in M3) → clean: apply each approved operation, cell check it, undo it if it went out of scope
→ runs/<time>/cleaned.parquet, cleaned.csv, cleaning_log.json, profile_clean.json
→ report: Cleaning section (planned vs actual, ✓ / undone) + before/after table per column
→ prints "Cleaned: runs/<time>/cleaned.csv (N rows, N applied, 0 undone)"
```

The input data (`data.parquet`, the CSV) is never changed.

## Decisions

Settled in the interview and grill (2026-12-14): see the M4 intent in `prd.md`. Build rules that follow from them:

| # | Rule | Why |
|---|---|---|
| 1 | Fixed order by kind: merge, trim, blank→missing, drop duplicates, drop rows, cap, fill, convert. Plan order only decides the prompt order. | ADR-0014 |
| 2 | Fill values and cap limits are stored as numbers in `Impact` at measure time and applied exactly. Clean never recomputes them. | Grill: "the prompt number is a promise" |
| 3 | `parse_type` uses `TRY_CAST`: values that don't convert become missing. `measure` counts them (`Impact.lost`) and the prompt says `N values become missing`. | Grill Q2 |
| 4 | Clean adds a hidden row number (`__row_id`) before the first operation and drops it from every output. Drop duplicates ignores it (groups on the other columns, keeps the lowest). | Cell check needs to match rows |
| 5 | Scope: a cell operation may change its column's cells only, with every row kept; a row operation may only remove whole rows. Anything else fails the cell check. Cells compare with `IS DISTINCT FROM` as text, so missing ↔ value and type changes count. | Glossary: Scope, Cell check |
| 6 | A failed cell check undoes that operation (the table before it is kept) and cleaning goes on. Planned ≠ actual counts are shown, never a failure; an actual count above the planned one is marked `⚠ more than planned`. | Grill Q4 / round 2 Q1; plan approval |
| 7 | Clean reuses `impact.py`'s helpers (`_condition`, `cap_limits`, the regexes `EDGES`, `BLANK`, `TARGET_TYPES`); the private ones become public. No copies. | One meaning per operation |
| 8 | One graph node `cleaner` after `approve`: it writes `plan.json`, then cleans, cell checks, profiles the result. `stages/clean.py` and `stages/verify.py` stay plain functions. | Architecture: stages have no LangGraph |
| 9 | `profile()` gets an output file name so the cleaned profile goes to `profile_clean.json` and `profile.json` is never overwritten. | `profile()` writes its file every time |
| 10 | Duplicate rows left after `convert` are read from `profile_clean.json`. Values a convert turned into missing are counted by `clean` itself (`CleanedOperation.lost`), because the profile cannot tell them from other missing values. Both are shown in the report. | Grill Q11 |

## Interfaces

As built (the first draft of this block differed in a few names: `cell_check` takes the row-id name, `clean` takes `apply=`, and `CleanedOperation` gained `column`, `more_than_planned` and `lost`).

```python
# schemas.py (additions)
ROW_ID = "__row_id"      # the hidden column; no input column may use the name, in any case
class Impact:            # + fill_value: int | float | str | None, cap_low / cap_high: float | None, lost: int = 0
class CellCheck:         # changed_cells per column, rows_removed, rows_added, in_scope, problem
class CleanedOperation:  # issue_id, description, column, unit, planned, actual, status (applied | undone),
                         #   more_than_planned, lost, check: CellCheck
class CleaningLog:       # rows_before, rows_after, operations (in the order they ran)

# stages/clean.py
def clean(parquet_path: Path, saved: SavedPlan, run_dir: Path, *, apply: dict | None = None) -> CleaningLog
#   writes cleaned.parquet, cleaned.csv, cleaning_log.json; approved operations only, fixed order;
#   `apply` swaps the table of apply functions (tests make an operation misbehave with it)

# stages/verify.py
def cell_check(con, before: str, after: str, op: Operation, row_id: str) -> CellCheck   # table names

# stages/profile.py
def profile(parquet_path: Path, run_dir: Path, file_name: str = "profile.json") -> Profile

# graph.py
... measure → approve → cleaner → chart → insight → report
```

## Task order

```
T1 M3 leftovers
T2 promises in Impact ─► T3 clean: text and row operations ─► T4 clean: cap, fill, convert ─► T5 cell check + undo
T5 ─► T6 graph node + files ─► T7 report + CLI line ─► T8 docs + /verify ─► T9 PR
```

Riskiest first: the clean engine and the cell check (T3 to T5), tested on small hand-made tables before anything is wired. Checkpoints after T5 and T7.

## Tests that may change (expected values only; you approved this list on 2026-12-14)

- `test_graph`: file list (+4 files), step order (`cleaner` after `approve`), state keys (+ cleaning keys).
- `test_cli`: printed output (+ `Cleaned:` line), file lists (3 places).
- `test_impact`, `test_approval`: new tests only; no existing expected value changes (none compares whole `Impact` objects).
- Nothing else is expected to change. If another existing test breaks, I stop and ask.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Row order or row numbers shift between steps, so the cell check compares the wrong rows | High | Row number added once, before the first operation; a test drops rows and checks the kept rows still match |
| `cleaned.csv` writes dates and decimals in a different format from the input CSV | Low | Accept and note it in the README: values are equal, text format may differ (`2010-12-01 08:26:00`) |
| Copying the table before each operation is slow at 10M rows | Low now | Fine for the sample; measure in M8 before the public demo |
| A promised fill value no longer fits after an earlier operation | Low | Fixed order runs convert last, so every value meets the type it was planned for (ADR-0014) |
| `parse_type` on text → date reads formats differently from ingest | Med | Same `TRY_CAST` as `measure`'s round trip; `lost` shows the count before you approve |

## Open questions

- None. Plan approved 2026-12-14, with `⚠ more than planned`.
