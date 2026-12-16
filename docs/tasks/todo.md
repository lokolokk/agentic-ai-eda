# Todo: milestone 5, charts and insights

One task ≈ one commit. Each task: write the test first, make it pass, run `/verify`, commit. Plan: [plan.md](plan.md). Expected values in tests come from hand counts on small tables or plain DuckDB, never from the code under test. Test changes need the user's OK (list in `plan.md`).

## Phase 1: numbers and charts, no AI

### T1: Totals engine (M)

- [x] `ChartSpec` (rule 2) and `TotalsTable` in `schemas.py`; `check_spec(spec, profile) -> str` returns "" or one line saying what is wrong
- [x] `totals(parquet_path, spec) -> TotalsTable` in DuckDB: group by a column or a time step, measure or measure × times, sum/count/mean, top ≤ 10, one filter (bound values, as `measure`)
- [x] Others, Total and (missing) per rule 4; line keeps every time step in order; histogram has 20 bins
- [x] Hand-count tests on small tables (the 3-row France/UK table: France 110, UK 50, France 69%); sample check against plain DuckDB (money by Country)
- [x] `test_schemas::test_agent_outputs_start_empty` changed as approved
- Files: `src/eda_agent/schemas.py`, `src/eda_agent/stages/tables.py`, `tests/test_tables.py`, `tests/test_schemas.py`

### T2: Draw a chart (S)

- [x] Add `plotly` to `pyproject.toml`
- [x] `draw(spec, table) -> str`: a Plotly HTML div for bar, line, histogram, with `include_plotlyjs=False`; title and axis labels name the measure; no currency sign
- [x] Injection test: a column named `</script><script>x`, a title with `<b>` and a label `<a href="javascript:x">` come out as text; open one in the browser pane to see it reads as plain text, not garbled entities
- Files: `pyproject.toml`, `src/eda_agent/stages/draw.py`, `tests/test_draw.py`

## Phase 2: the two agents

### T3: Chart agent (M)

- [x] Prompt `chart_v1.txt`; reply `ChartReply` (3 to 6 specs); the `<data>` block per rule 8 (cleaning summary built in `agents/summary.py`, values marked as data)
- [x] `_check`: each spec through `check_spec`, 3 to 6 charts, shown names map back to real column names; a broken reply is retried with the error
- [x] Tests with `FakeSend`: a good reply, an unknown column (retried), a sum on a text column (retried), 7 charts (retried), the agent sees the cleaned profile and no rows
- Files: `src/eda_agent/agents/chart.py`, `src/eda_agent/agents/summary.py`, `src/eda_agent/prompts/chart_v1.txt`, `tests/test_chart_agent.py`

### T4: Claim check (M)

- [x] `Claim` in `schemas.py` (kind, table, group, value, text, answer yes/no); `check_claim(claim, table) -> CheckedClaim` (kept, or dropped with what code found)
- [x] `total`, `share` (of Total), `top` (rank 1 by value); mean tables allow `total` and `top` only; histogram tables `total` only; line tables rank by value, not by time
- [x] One hand-made case per pairing: share on a mean table ✗, share on a line table ✗, top on a line table ranks by value ✓, top on a histogram ✗
- [x] Text rule 6, with hand-made cases: "65%" vs 64.7 ✓, "66%" vs 64.7 ✗, "4,909" vs 4909 ✓, "110" vs 110.0 ✓, "in 2011" with filter 2011 ✓, "85123A" as group ✓, "#1" on a top claim ✓, a stray "3 times more" ✗
- [x] ⚠ notes per rule 9 from a `CleaningLog` and the plan decisions
- Files: `src/eda_agent/schemas.py`, `src/eda_agent/stages/check.py`, `tests/test_check.py`

### T5: Insight agent (M)

- [x] Prompts `insight_ask_v1.txt` (up to 3 extra `table` specs, or none) and `insight_write_v1.txt` (the answer claim if there is a question, or a reason it cannot be answered; then findings, strongest first)
- [x] Code computes the extra tables (T1), checks every claim (T4), keeps the first 5 checked findings; `EDA_AGENT_INSIGHT_CALLS` (default 2) in `config.py`
- [x] Tests with `FakeSend`: no extra tables; 1 extra table; a wrong number is dropped with what code found; "can't answer" with a reason; cap 2 never asks twice; cap 3 allows a second ask; an ask with no tables goes straight to the write
- Files: `src/eda_agent/agents/insight.py`, `src/eda_agent/prompts/insight_ask_v1.txt`, `src/eda_agent/prompts/insight_write_v1.txt`, `src/eda_agent/config.py`, `tests/test_insight.py`

### Checkpoint A (after T5)

- [x] ruff, pytest, `/verify` pass; both agents tested alone; nothing wired yet

## Phase 3: wire it up

### T6: Graph, `insights.json`, re-record (M)

- [x] Nodes `chart`, `totals`, `insight` per rule 1; `insights.json` written per rule 10
- [x] Hand-written `tiny/` and `sample/` replies: `chart.1.json`, `insight_ask.1.json`, `insight_write.1.json`, values counted by hand or in plain DuckDB (`sample/` is needed now: `test_cli` and `/verify` run the full pipeline on it)
- [x] `/verify` SKILL.md step 3: the Charts section no longer says "Not built yet"; `insights.json` in the file list
- [x] Approved changes in `test_graph.py`; `test_stub_agents.py` deleted
- [x] Paid (with OK): record chart and insight replies into `recorded/tiny` and `recorded/sample`, replaying the old inspector and planner recordings and copying their `.json` and `.sha256` files into the new folder before the swap; `test_recorded` green with its counts unchanged
- Files: `src/eda_agent/graph.py`, `tests/replies/`, `tests/test_graph.py`, `tests/test_stub_agents.py`, `tests/test_live.py`, `.claude/skills/verify/SKILL.md`

### T7: Report (M)

- [x] Order (Grill Q17): question + ✓ answer, or "can't answer" / "no checked answer", then Key findings; charts; data and cleaning (M2 to M4 sections); dropped claims with what code found
- [x] Each claim links to its chart, or shows its extra table under it; ⚠ notes; plotly.js loaded once from the CDN
- [x] One banner above Insights for each whole-table fix that was undone or not approved (e.g. "⚠ duplicates were not removed, numbers include them"); claims get no extra ⚠ for it (user chose, Checkpoint A)
- [x] Approved change in `test_report.py`; new tests for each top-of-report case
- [x] `/verify` SKILL.md step 3: the report's new sections and order
- Files: `src/eda_agent/stages/report.py`, `src/eda_agent/templates/report.html.j2`, `tests/test_report.py`, `.claude/skills/verify/SKILL.md`

### T8: CLI lines and `/verify` (S)

- [x] `Answer: ...` (only with `--question`) and `Report: ... (N findings, N charts, N dropped)` from `insights.json`; stdout as UTF-8 (rule 12) with a cp1252 test
- [x] Approved change in `test_cli.py`; `/verify` SKILL.md step 3: the `Answer:` and `Report:` lines
- Files: `src/eda_agent/cli.py`, `tests/test_cli.py`, `.claude/skills/verify/SKILL.md`

### Checkpoint B (after T8)

- [x] `/verify` passes end to end on saved replies; review the report together

## Phase 4: real runs and ship

### T9: Three real runs (S, paid, with OK)

- [ ] `--question "which countries buy the most?"`, `--question "which products sell the most?"`, no question: each report has the agreed shape and every shown number ✓
- [x] Tune prompts if claims are dropped for wording; note what changed (4 drops in the three runs, all wording; `insight_write_v1` gained "one row per sentence" and "never write the top-N", and the drop message names the other row)
- [x] Keep the hand-written replies in `tests/replies/sample/`: the planned copy of a real run is dropped (user chose, 2026-12-16), because they hold a planted wrong claim and the tests assert it is dropped. `recorded/` was re-recorded for the prompt change
- Files: `src/eda_agent/prompts/`, `tests/replies/`

### Checkpoint C (after T9)

- [ ] The three reports reviewed with the user

### T10: Docs, review, PR (S)

- [ ] `architecture.md` "Built so far", `README`, `handoff.md` (M5 → M6)
- [ ] Review the branch; PR without Claude attribution; CI green; the user merges
- Files: `docs/`, `README.md`
