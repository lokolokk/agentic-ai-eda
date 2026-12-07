# Plan: milestone 2, skeleton (no LLM)

Source: [M2 intent in prd.md](../prd.md#milestone-2-intent-confirmed-2026-12-07). Tasks: [todo.md](todo.md).

## Overview

One command runs a CSV through ingest → profile → 4 stub agents → report, wired in LangGraph, with no LLM calls:

```
uv run eda-agent samples/online_retail_5k.csv
→ Report: runs/2026-12-07_143005/report.html
```

## Decisions (settled with the user, 2026-12-07)

| # | Decision | Why |
|---|---|---|
| 1 | DuckDB loads the CSV (`read_csv`) and writes Parquet. No pandas in M2. | One tool for load and stats. pandas joins in M4 (cleaning). |
| 2 | Pin `langgraph==1.2.25` exactly. Others get a minimum version. `uv.lock` pins all. | ADR-0004: interrupt shape changes between versions. |
| 3 | Report uses Jinja2 with autoescape. | Column names are user data. `<script>` must show as text. |
| 4 | Profile = rows, columns, exact duplicate rows; per column: name, DuckDB type, nulls, null %, distinct, min, max (numbers, dates), mean (numbers). | Enough for M2. Top values, samples, histograms come later. |
| 5 | Graph state holds paths, the profile and the 4 agent outputs. No DataFrames. No checkpointer until M3. | ADR-0004. Nothing pauses in M2. |
| 6 | Run folder `runs/<YYYY-MM-DD_HHMMSS>/`. If it exists, stop with an error. | Never overwrite a run. |
| 7 | Terms in `docs/GLOSSARY.md` (done). | Shared words. |
| 8 | UTF-8 only. Other encodings stop with a clear message. | Detection comes with uploads (M6). |
| 9 | Bad input (missing, empty, not UTF-8, unreadable) → one line `Error: ...`, exit code 1. No traceback. | Readable failures. |
| 10 | Unit tests per step on a tiny hand-made CSV, plus one end-to-end test on the sample. | Small tests catch wrong numbers; the big one catches broken wiring. |

fg-data-profiling is deferred (ADR-0001 still holds, it just lands later).

## Interfaces

```python
# stages/ingest.py
class IngestError(Exception): ...
def ingest(csv_path: Path, run_dir: Path) -> Path            # writes run_dir/data.parquet

# stages/profile.py
def profile(parquet_path: Path, run_dir: Path) -> Profile    # writes run_dir/profile.json

# stages/report.py
def report(profile: Profile, run_dir: Path, *, issues=(), plan=None, charts=(), claims=()) -> Path   # writes run_dir/report.html

# agents/*.py  (stubs, no LLM)
triage(profile) -> list[Issue]           # []
planner(issues) -> CleaningPlan          # CleaningPlan(operations=[])
chart(profile) -> list[ChartSpec]        # []
insight(profile) -> list[Claim]          # []

# graph.py
class PipelineState(TypedDict): run_dir, csv_path, parquet_path, profile, issues, plan, charts, claims
def build_graph() -> CompiledGraph       # linear, no checkpointer
def run_pipeline(csv_path: Path, run_dir: Path) -> Path   # returns report path

# cli.py  ([project.scripts] eda-agent = "eda_agent.cli:main"; __main__.py calls main)
def main(argv: list[str] | None = None) -> int
```

`schemas.py`: `ColumnProfile` and `Profile` are real. `Issue`, `CleaningPlan`, `ChartSpec`, `Claim` are small typed shells; their fields get filled in M3 and M5.

## Task order

```
T1 deps ─► T2 schemas ─► T3 ingest ─► T4 profile ─► T5 report
                     └──► T6 stub agents
T3..T6 ─► T7 graph ─► T8 CLI ─► T9 docs + verify step 3 ─► T10 PR
```

Checkpoints after T5 (all stages work alone) and after T8 (one command works end to end).

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| DuckDB 2.0 API differs from what we expect (read_csv options, COPY to Parquet) | Med | Check the DuckDB docs before T3 (`source-driven-development`). |
| Jinja2 template not found once installed (file outside the package) | Med | Keep the template inside `src/eda_agent/templates/`, load via `PackageLoader`, test it. |
| Duplicate count differs from samples/README (79) because of how "duplicate" is counted | Low | Define it as `rows - distinct rows`; the end-to-end test checks 79 and 1,205 missing `CustomerID`. |
| LangGraph state merges lists in a surprising way | Low | Plain TypedDict, no reducers; the graph test checks the final state. |
| Malformed CSVs are read wrongly without an error: DuckDB's auto-detect can drop leading lines or squash uneven rows into one column | High | Not guarded in M2 (the end-to-end test protects the sample). Add a guard in M6, when strangers upload files; check what `sniff_csv` reports. |
| The profile does not record that a column holds `inf` or `nan` (min, max and mean skip them), so Triage cannot flag them | Low | Add a count to `ColumnProfile` in M3 if Triage needs it. |

## Open questions

None.
