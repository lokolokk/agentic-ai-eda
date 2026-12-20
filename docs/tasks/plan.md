# Plan: milestone 6, chat and the app

Source: [M6 intent and grill decisions in prd.md](../prd.md#milestone-6-intent-confirmed-2026-12-17), [ADR-0009](../adr/0009-llm-sees-summaries-only.md), [ADR-0016](../adr/0016-chat-is-a-router-loop-over-a-fixed-tool-set.md), [ADR-0017](../adr/0017-qwen-writes-read-only-sql-and-sees-summaries.md). Tasks: [todo.md](todo.md). Milestone 5 is merged (PR #6, `c457399`); its plan is in git history.

## Overview

```
uv run eda-agent samples/online_retail_5k.csv --chat
What do you want to find out? (Enter to skip) which countries buy the most?
→ the M5 pipeline (approve with y/n/note) → Report: runs/<time>/report.html
Ask a follow-up: now just France, by month
✓ ... (checked findings)   Chart: runs/<time>/followups/1/chart.html
Ask a follow-up: add
Added to the report.
Ask a follow-up: which customers will leave?
This needs different cleaning: drop 1,454 rows with no CustomerID. Redo? [y/n]
```

The app (Streamlit) and the report restyle come last, after the UI design talk (parked by the user, 2026-12-17). Everything before that is built and checked through the terminal chat.

## Build rules

Settled in the interview and grill (2026-12-17). Rules that follow from them:

| # | Rule | Why |
|---|---|---|
| 1 | Step bodies leave `build_graph`: plain functions in `steps.py` (state in, dict out, config and sender passed in). `graph.py` only wires them; only `approve` (the `interrupt()`) stays in `graph.py`. | Handoff; first M6 check |
| 2 | Files never collide: a follow-up writes to `<run>/followups/<n>/`; a re-clean writes a new attempt folder `<run>/attempt_<n>/` that reuses the input `data.parquet`. The first report is never overwritten by the chat itself; only `add` re-renders the report the chat reads, by the user's choice (T10, 2026-12-19). | Advisor; handoff |
| 3 | Every totals row carries `n`, the rows behind it, computed by code. Qwen gets a masked copy: rows with `n` < 5 are hidden, and code hides more when the Total minus the shown rows would reveal one hidden row. The user, `insights.json` and the report keep the full table. Claims are checked against the masked copy, so a claim on a hidden row is dropped even if the number is right. | ADR-0009 |
| 4 | A table with nothing hidden is written to Qwen the same as before. (Every cleaned profile loses its min and max, so the chart and insight recordings went stale anyway: 6 paid calls in T3.) | Keeps paid re-recording small |
| 5 | The router reply is flat (ADR-0003): `tool` (`chart`, `sql`, `reclean`, `cant_do`) plus every field, `''` when unused. Its `<data>`: cleaned profile, cleaning summary, the last 5 messages (what was typed, the tool and its settings). Never rows, never a table Qwen was not already sent masked. | ADR-0016 |
| 6 | One chat message = one graph invoke: `router → tool → END`. Memory lives in the checkpointer under the chat's `thread_id`. | ADR-0016 |
| 7 | A counting wrapper around the sender stops a message at 8 Qwen calls: "This took too many steps. Try a simpler question." | Grill Q11 |
| 8 | Can't do saves what was typed and the reason to `<run>/cant_do.jsonl`. | Grill Q3 |
| 9 | Re-clean: inspector and planner run again with the new question; code compares the new plan with the decisions already made. Same operation (kind, column, settings, and the number code computes for a fill or a cap) keeps its decision; new or changed destructive ones go to the approval pause; dropped ones are listed. Then clean from the input into a new attempt folder, chart, totals, insight, report. The terminal asks one `Redo? [y/n]` that lists the changes; only `y` or `yes` is a yes, and `y` approves what was proposed and restores nothing (T9, user, 2026-12-19). | Grill Q1 |
| 10 | SQL locks per ADR-0017: only the cleaned table, no file access, read-only, one statement, 10 seconds (most queries: see ADR-0017, "Known limit"). Settings are checked against the DuckDB 2.0 docs, never taken from memory. Threat tests use a temp file, never `.env`. | ADR-0017 |
| 11 | Terminal chat is a flag, `eda-agent <csv> --chat`, not a subcommand: a subcommand would break `eda-agent sample.csv`. (Changes the PRD's `eda-agent chat <csv>`.) Inside: `add`, `quit`, y/n approvals; charts are saved as HTML files and their path printed. | Grill Q7; `test_cli` |
| 12 | Default `pytest` stays free: hand-written saved replies for the router; the `/verify` skill gets a scripted terminal-chat step. | CLAUDE.md |

## Task order

```
T1 steps without the graph ─► T2 SQL lockdown spike ─► T3 rows behind every number (leak fix)
   ─► T4 router agent ─► T5 chat graph: Chart + Can't do + cap ─► T6 terminal chat (--chat)
   ─► Checkpoint A ─► T7 SQL tool ─► T8 plan diff ─► T9 re-clean tool ─► T10 add to report
   ─► Checkpoint B (paid run, with OK) ─► UI design talk ─► T11+ app and report restyle ─► docs, PR
```

T2 comes second because it is the biggest unknown: if DuckDB cannot be locked down, ADR-0017 changes before anything builds on it.

## Tests that may change (needs your OK)

| Test | Why |
|---|---|
| `test_graph.py` | T1 moves the step bodies; expected results stay the same |
| `test_tables.py`, `test_check.py`, `test_insight.py` | T3 adds `n` to every row and the masked copy |
| `test_recorded.py` | T3 may make a recorded reply stale where a row is now hidden (re-record is paid) |
| `test_cli.py` | T6 adds `--chat` and the opening question |
| `test_report.py` | T10 adds a Follow-ups section |

## Paid Qwen calls (needs your OK when we get there)

- After T3: re-record the recorded replies that went stale (only if a row is hidden in them).
- Checkpoint B (done 2026-12-19, 9 calls): one scripted chat on the sample (a chart follow-up, a SQL follow-up, a re-clean) to record router replies and check the shape.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| DuckDB 2.0 cannot block file reads or switch settings back on | High | T2 spike first; if it fails, back to the user before ADR-0017 is built on |
| No native query timeout | Med | interrupt the connection from a timer; tested in T2 |
| Qwen picks the wrong tool or writes broken SQL | Med | checked reply, one retry, then Can't do; Checkpoint B shows how often |
| Hiding small groups empties daily lines or histograms on small data | Med | open question 1 |
| Re-clean costs about a full run | Low | 8-call cap; only when the router flags it |

## Open questions (answer before the task that needs it)

1. **Answered 2026-12-17/18:** hide them, and hide whole histograms from Qwen for now ([ADR-0009](../adr/0009-llm-sees-summaries-only.md)). Was: are histogram bins and line time steps with fewer than 5 rows hidden too? A daily line on the sample could lose many points.
2. **Answered 2026-12-18:** hide after cleaning only; the Inspector and Planner keep the full profile. Was: the profile already sends min, max and, for columns with 20 values or fewer, every value with its count. A max salary is one person's value. Same 5-row rule there?
3. **Answered 2026-12-17** (Qwen picks the rows, code counts: [ADR-0017](../adr/0017-qwen-writes-read-only-sql-and-sees-summaries.md)). Was: how an SQL result becomes a table code can check and count. A query can return any number of columns, and "code adds its own count" means code must know the query's grouping. T2 tries designs (for example, code wraps Qwen's query and does the grouping itself); the pick comes back to you.
