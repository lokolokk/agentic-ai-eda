# Todo: milestone 2, skeleton

One task ≈ one commit. Each task: write the test first, make it pass, run `/verify`, commit. Plan: [plan.md](plan.md).

## T1: Add runtime dependencies (XS)

- [x] `pyproject.toml` dependencies: `langgraph==1.2.25`, `duckdb>=2.0.1`, `pydantic>=2.14`, `jinja2>=3.1.6`
- [x] `uv lock` and `uv sync` work; `uv run pytest -q` still passes
- [x] A one-line test imports all four
- Files: `pyproject.toml`, `uv.lock`, `tests/test_import.py`

## T2: Schemas (S)

- [x] `ColumnProfile` and `Profile` (fields from plan decision 4) save to JSON and load back equal
- [x] `Issue`, `CleaningPlan`, `ChartSpec`, `Claim` exist as small typed shells; `CleaningPlan()` has `operations == []`
- Files: `src/eda_agent/schemas.py`, `tests/test_schemas.py`

## T3: Ingest stage (S)

- [x] Tiny fixture CSV (about 6 rows, known nulls and one duplicate) → `run_dir/data.parquet` with the right row count and column types
- [x] Missing file, empty file and non-UTF-8 file each raise `IngestError` with a one-line message
- Files: `src/eda_agent/stages/ingest.py`, `tests/fixtures/tiny.csv`, `tests/test_ingest.py`

## T4: Profile stage (S)

- [ ] On the fixture: rows, columns, duplicate rows, and per column nulls, null %, distinct, min, max, mean match hand-counted values
- [ ] Writes `run_dir/profile.json` that loads back into `Profile`
- Files: `src/eda_agent/stages/profile.py`, `tests/test_profile.py`

## T5: Report stage (S)

- [ ] `report.html` has one table row per column and a "not built yet" note for issues, plan, charts and insights
- [ ] A column named `<script>x</script>` appears escaped, not as a tag
- Files: `src/eda_agent/stages/report.py`, `src/eda_agent/templates/report.html.j2`, `tests/test_report.py`

### Checkpoint A (after T5)
- [ ] `/verify` steps 1 and 2 pass
- [ ] Each stage works alone in its tests

## T6: Stub agents (XS)

- [ ] `triage`, `planner`, `chart`, `insight` return `[]` / empty `CleaningPlan`, make no LLM call, import nothing from `llm`
- Files: `src/eda_agent/agents/{triage,planner,chart,insight}.py`, `tests/test_stub_agents.py`

## T7: LangGraph wiring (S)

- [ ] `run_pipeline(tiny.csv, tmp_path)` writes `data.parquet`, `profile.json`, `report.html`
- [ ] Final state holds paths and the profile, no DataFrame; graph compiled without a checkpointer
- Files: `src/eda_agent/graph.py`, `tests/test_graph.py`

## T8: CLI command (S)

- [ ] `uv run eda-agent samples/online_retail_5k.csv` prints `Report: runs/<date_time>/report.html`, exit 0; `python -m eda_agent` works too
- [ ] End-to-end test on the sample (in a temp folder): 3 files exist, profile shows 5,000 rows, 79 duplicate rows, 1,205 missing `CustomerID`
- [ ] Missing file → one line `Error: ...`, exit 1; existing run folder → error, nothing overwritten
- Files: `src/eda_agent/cli.py`, `src/eda_agent/__main__.py`, `pyproject.toml`, `tests/test_cli.py`

### Checkpoint B (after T8)
- [ ] One command works end to end on the sample
- [ ] Review with the user before docs and PR

## T9: Docs and verify step 3 (S)

- [ ] `.claude/skills/verify/SKILL.md` step 3: exact command and the 3 files a run must produce
- [ ] `docs/architecture.md`: M2 notes (DuckDB-only profile, DuckDB ingest, state shape); `README.md`: status and how to run
- [ ] `/verify` passes all 3 steps
- Files: `.claude/skills/verify/SKILL.md`, `docs/architecture.md`, `README.md`

## T10: Review and PR (S)

- [ ] `review-2axis` on the branch; fix real findings
- [ ] PR `m2-skeleton` → `main` with the `pr` skill; ask before push
- [ ] CI green; user approves and merges (no squash)
- [ ] Update `docs/tasks/handoff.md` for M3
