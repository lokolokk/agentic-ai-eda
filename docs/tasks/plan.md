# Plan: milestone 5, charts and insights

Source: [M5 intent in prd.md](../prd.md#milestone-5-intent-confirmed-2026-12-15), [ADR-0006](../adr/0006-chartspec-instead-of-generated-code.md), [ADR-0007](../adr/0007-insights-as-checked-claims.md), [ADR-0015](../adr/0015-charts-and-claims-share-totals-tables.md). Tasks: [todo.md](todo.md). Milestone 4 is merged (PR #4); its plan is in git history.

## Overview

```
uv run eda-agent samples/online_retail_5k.csv --yes --question "which countries buy the most?"
→ ... clean (as in M4) → chart agent orders 3 to 6 chart specs → code computes each totals table
→ insight agent reads specs + tables, asks for up to 3 more, writes claims → code checks every number
→ runs/<time>/insights.json
→ report: question + ✓ answer (or Key findings) · charts · data and cleaning · dropped claims
→ prints "Answer: ..." and "Report: runs/<time>/report.html (3 findings, 4 charts, 1 dropped)"
```

## Decisions

Settled in the interview and grill (2026-12-15): see the M5 intent in `prd.md`. Build rules that follow from them:

| # | Rule | Why |
|---|---|---|
| 1 | Graph: `cleaner → chart → totals → insight → report`. Node `totals` writes the state key `tables` (a node cannot share a state key's name). Both agents get `cleaned_profile`, never `profile`. | ADR-0015, handoff gotcha |
| 2 | The spec form: `type` (bar, line, histogram, table), `by`, `time_step`, `measure`, `times`, `total` (sum, count, mean), `top` (≤ 10), one filter (`filter_column`, `operator`, `value`), `log_scale`, `title`. Flat, no `oneOf` (ADR-0003). `table` is the insight agent's extra table: same form, not drawn. | Grill Q13 |
| 3 | Code checks a spec against the cleaned profile: real column, `measure` and `times` are number columns, `time_step` only on a date or timestamp column, `top` ≤ 10. A broken spec is retried with the error. | ADR-0006 |
| 4 | Others, Total and (missing): bar and table with `sum` or `count` get an "Others" row and a "Total" row; `mean` gets neither (a share of a mean means nothing). Line: no `top`, every time step in order. Histogram: 20 bins, no Others or Total. Missing `by` values show as "(missing)" and count in the total. | Grill Q10, Q14; defaults for cases the grill did not cover |
| 5 | Claim kinds: `total`, `share`, `top`. A claim names its table and its group. Code recomputes the value from that table. `share` needs a Total row (bar or table with sum or count). `top` ranks by value, never by time order. Histogram tables allow `total` only. | Grill Q6; rule 4 |
| 6 | Numbers in a claim's text: every number must match a checked number (value, share, rank) to the number's own shown digits: "65%" passes for 64.7, "110" for 110.0, "4,909" for 4909. Numbers that are part of the group label, the filter value or the measure's name ("2011", "85123A") are not checked. Anything else fails, and the claim is dropped. | Grill Q6 |
| 7 | Insight agent: `insight_ask` rounds, then one `insight_write`, each with its own prompt file and reply schema, each validated and retried as usual. The cap is a setting, `EDA_AGENT_INSIGHT_CALLS`, default 2: N calls = N−1 ask rounds, then the write. An ask round that wants no tables ends the asking early. | ADR-0015 |
| 8 | The `<data>` block for both agents: cleaned profile, question, column meanings, cleaning summary (applied, undone, not approved). Nothing else. | Grill Q9, ADR-0009 |
| 9 | ⚠ notes come from code, not the AI: a claim whose group, measure or filter column had a fix undone or not approved gets "⚠ the fix for X was undone/not approved". No ⚠ for a fix the Inspector dismissed and that stayed dismissed: it was never meant to run (user chose, Checkpoint B). A whole-table fix (e.g. drop duplicates) that was undone or not approved adds no ⚠ to claims; the report shows one banner above Insights instead (T7). | Grill Q4, Checkpoint A |
| 10 | `insights.json` holds the specs, tables and claims (kept and dropped, with what code found). The CLI reads it for `Answer:` and the counts. No file means no counts, like `Cleaned:` (the faked-pipeline tests stay as they are). | Grill Q18 |
| 11 | Charts: Plotly figures, HTML divs with `include_plotlyjs=False`; the report loads plotly.js once from the CDN. The divs go into the report unescaped, so all text in them (column names, AI titles) is escaped before the figure is built. A test uses a column named `</script><script>x`. | Grill Q3, ADR-0009 |
| 12 | The CLI writes stdout as UTF-8 (`✓`, `→` and non-Latin group names fail under cp1252). A test runs it with a cp1252 stdout. | Handoff gotcha |
| 13 | No currency signs anywhere. Every answer names its measure: "by money spent (Quantity × UnitPrice)". | Grill Q2, Q15 |

## Task order

```
T1 totals engine ─► T2 draw ─► T3 chart agent ─┐
T1 ─► T4 claim check ─► T5 insight agent ──────┴─► T6 wire into graph + re-record ─► T7 report ─► T8 CLI
T8 ─► T9 three real runs + sample replies ─► T10 docs, review, PR
```

Riskiest first: the totals engine and the claim check (T1, T4) are pure code, tested on small hand-made tables before any AI is involved. Checkpoints after T5, T8 and T9.

## Tests that may change (needs your OK)

Expected values only, unless marked. Values come from hand counts or plain DuckDB, never from the new code.

- `test_stub_agents.py`: **deleted**. Both agents become real; new tests replace it (`test_chart_agent.py`, `test_insight.py`).
- `test_schemas.py::test_agent_outputs_start_empty`: stops calling `ChartSpec()` and `Claim()` with no fields (they get required fields). `CleaningPlan().operations == []` stays.
- `test_graph.py`: `send.calls == 2` becomes 5; state keys gain `tables`; the run-file list gains `insights.json`.
- `test_graph.py::test_nothing_pending_means_no_pause`: **input change**. Its `FakeSend(inspector, planner)` runs out at the chart agent, so it gets chart and insight replies too.
- `test_cli.py::test_sample_runs_end_to_end`: the `Report:` line gains counts; the file list gains `insights.json` (the only full-run file list in `test_cli`; the others stop before cleaning).
- `test_report.py::test_unbuilt_sections_say_so`: "Not built yet" count 2 becomes 0; it checks the new empty texts and the section order.
- `test_recorded.py`: no edit, but it goes red at T6 (no recorded chart or insight replies). T6 re-records **only the new agents** (paid, a few cents), replaying the old inspector and planner recordings, so its expected counts stay the same.
- `.claude/skills/verify/SKILL.md` step 3: new expected lines (not a test), updated in the task that changes each output: T6, T7, T8.

If any other existing test breaks, I stop and ask.

## Paid Qwen calls (needs your OK when we get there)

- T6: record chart and insight replies for `tiny` and `sample` (2 runs). The recorder replays the old inspector and planner recordings and copies their `.json` and `.sha256` files into the new folder, so the swap keeps them.
- T9: the three real runs from the success line. Re-record `recorded/` if prompts changed. `tests/replies/sample/` stays hand-written (changed 2026-12-16, user chose): it holds a planted wrong claim the tests rely on, and it has no `.sha256`, so `/verify` does not go stale.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| The AI words claims so that good numbers fail the text check ("about a third") | Med | The prompt asks for digits; the three real runs show the dropped list; tune the prompt, not the check |
| The answer claim is dropped on a real run | Med | It is shown as dropped with what code found (Grill Q16); counts as a finding in T9, not a crash |
| plotly.js from the CDN: the report shows no charts offline | Low | Accepted (Grill Q3); the tables stay readable under each claim |
| A chart title or group name breaks out of the Plotly div | High | Rule 11 and its test |
| Re-recording replays changes inspector or planner output | Low | Only new agents are recorded in T6 (rule above) |

## Open questions

- None. Plan approved 2026-12-15, with the four defaults in rule 4 and the `table` spec type, the test list above (including deleting `test_stub_agents.py` and the `FakeSend` input change in `test_graph`), and the paid runs in T6 and T9.
