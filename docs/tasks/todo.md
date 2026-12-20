# Todo: milestone 6, chat and the app

One task ≈ one commit. Each task: write the test first, make it pass, run `/verify`, commit, then stop for the user's go. Plan and build rules: [plan.md](plan.md). Expected values in tests come from hand counts or plain DuckDB, never from the code under test. Test changes need the user's OK (list in `plan.md`).

## Phase 1: foundations

### T1: Steps without the graph (M)

- [x] Step bodies move from `build_graph` into `steps.py` (rule 1); `graph.py` only wires them
- [x] A test calls every step in order with no graph on `tests/replies/tiny` and gets the same `plan.json` and `insights.json` as a graph run
- [x] Output paths come from arguments, so a follow-up or attempt folder can be passed in (rule 2)
- [x] Existing tests pass unchanged
- Files: `src/eda_agent/steps.py`, `src/eda_agent/graph.py`, `tests/test_steps.py`

### T2: SQL lockdown spike (M)

- [x] Threat tests first: reading a temp file (`read_csv`, `read_text`), `COPY TO`, `ATTACH`, `INSTALL`/`LOAD`, `SET` back on, a write, two statements, a query over 10 s: all blocked; `SELECT ... FROM data GROUP BY ...` runs
- [x] `run_sql(parquet_path, sql) -> result or error line` in `stages/sql.py`, locks per rule 10, settings checked against the DuckDB 2.0 docs
- [x] Try designs for open question 3 and bring one back to the user; record the pick in ADR-0017
- Files: `src/eda_agent/stages/sql.py`, `tests/test_sql.py`, `docs/adr/0017-...md`

### T3: Rows behind every number (M), after open questions 1 and 2

- [x] `n` on every totals row (groups, Others, Total, (missing), time steps, bins), counted by code
- [x] Masked copy for Qwen (rule 3), text of a table with nothing hidden unchanged (rule 4); claims about a hidden row are dropped, and kept claims are also checked on the full table
- [x] Chart and insight agents get the cleaned profile without min, max and rare values; the Inspector and Planner still get the full one (answers to open question 2)
- [x] Histograms are hidden from Qwen whole, because their bar edges give min and max away (user, 2026-12-18, kept after the paid run)
- [x] Hand-count tests: salary by id (all hidden), a country with 2 rows (hidden), one small group plus a Total (the subtraction leak closed), a small group inside Others
- [x] Re-recorded the stale chart and insight replies (paid, 6 calls, user's OK)
- Files: `src/eda_agent/schemas.py`, `src/eda_agent/stages/tables.py`, `src/eda_agent/stages/mask.py`, `src/eda_agent/agents/chart.py`, `src/eda_agent/agents/insight.py`, `tests/test_mask.py`, `tests/conftest.py` (a `no_masking` switch the user approved for `test_insight.py` and `test_graph.py`)

## Phase 2: first chat slice (Chart and Can't do)

### T4: Router agent (M)

- [x] Prompt `router_v1.txt`; flat reply (rule 5); checked like the chart agent (a chart spec through `check_spec`); a broken reply is retried
- [x] Hand-written saved replies; `FakeSend` tests: each tool picked, unknown column retried, "now just France" uses the last messages, no rows in the prompt
- Files: `src/eda_agent/agents/router.py`, `src/eda_agent/prompts/router_v1.txt`, `src/eda_agent/schemas.py`, `tests/test_router.py`, `tests/replies/`

### T5: Chat graph: Chart, Can't do, call cap (M)

- Only keep `Turn`s made by `remember()` (it cleans the texts). Never send a checked claim's `found` text back to Qwen: it can name a hidden group and its value (ADR-0009). The same goes for T4's router.

- [x] Chat graph `router → tool → END` (rule 6), memory of the last 5 messages in the checkpointer
- [x] Chart tool: totals, masked, one insight write, files in `followups/<n>/`; Can't do writes `cant_do.jsonl` (rule 8)
- [x] Counting sender stops at 8 calls (rule 7); tests on saved replies, including the stop
- Files: `src/eda_agent/graph.py`, `src/eda_agent/steps.py`, `src/eda_agent/llm.py`, `tests/test_chat.py`

### T6: Terminal chat `--chat` (M)

- `run_pipeline` returns only the report path, but `chat_start` needs the finished run's state (`inspected`, `plan`, `decisions`, `cleaning`, `profile`, `cleaned_profile`). The CLI has to get it (for example a variant that also returns the state), without changing what `run_pipeline` returns for `test_live`, `test_recorded` and `eda-agent <csv>`.
- Catch `TooManySteps` (an `LLMError`) per message and carry on with the next one.
- Pass `start` (`chat_start`) with the first message only: sending it again wipes the chat's memory.
- The folder to print comes from the state's `followup`, never from the newest folder on disk: a stopped message leaves a folder with only its `llm_log.jsonl`.

- [x] `eda-agent <csv> --chat`: asks "What do you want to find out? (Enter to skip)", runs the pipeline, then `Ask a follow-up:` until `quit`; chart paths printed (rule 11)
- [x] `eda-agent <csv>` without `--chat` works as before; scripted chat test on saved replies; UTF-8 output
- [x] `/verify` SKILL.md gets a scripted terminal-chat step
- Files: `src/eda_agent/cli.py`, `src/eda_agent/graph.py`, `tests/test_chat_cli.py` and `tests/replies/chat_sample/` (new: no old test or reply file changed), `.claude/skills/verify/SKILL.md`

### Checkpoint A (after T6)

- [x] ruff, pytest, `/verify` pass; a chart follow-up works end to end in the terminal on saved replies; review with the user (user OK 2026-12-20)

## Phase 3: the other tools

### T7: SQL tool (M), after open question 3

- The router's `sql` instructions (`router_v1.txt`) only say "one SELECT over data" and must change to the id-query design of ADR-0017 (the query returns row ids; code counts), with what the router is shown about the id column. The prompt is free to edit until Checkpoint B records router replies.

- [x] Router may pick `sql`; the query runs through `run_sql`; the result becomes a checkable table per the T2 design, masked, "when in doubt, hide"
- [x] A blocked or failed query goes back with the error for one retry, then Can't do
- [x] Tests: "33 customers" ✓ checked against the row count (the sample's real number; the old 37 was a guess); a list of single rows reaches Qwen as hidden; the copied-row trick is n = 1
- [x] A result that is not a list of rows is shown to the user only; Qwen sees nothing and writes nothing (the ADR's rule; the handoff's "N rows, all hidden" would have let `range(5)` fake a ✓ count)
- [x] One old test edited with the user's OK: the SQL case of "tool not built yet" in `test_chat.py` (Re-clean stays)
- Files: `src/eda_agent/stages/sql.py`, `src/eda_agent/steps.py`, `src/eda_agent/agents/router.py`, `src/eda_agent/cli.py`, `tests/test_sql_ids.py`, `tests/test_chat_sql.py`, `tests/test_chat_cli_sql.py`, `tests/replies/chat_sql/` (new files; `test_chat.py` lost one case)

### T8: Plan diff (S)

- [x] `plan_changes(old plan.json lines, new plan, new impacts) -> PlanChanges(kept, changed, dropped)` (rule 9), plain code. `kept` are the old decisions re-keyed to the new ids; `changed` are new or changed operations; `dropped` are old ones gone
- [x] Hand-made cases: same plan (nothing to ask), one new drop-rows, a changed fill value, a dropped operation; plus new ids and reasons, a "no" stays a "no", duplicates, merge pair order
- [x] User decision (2026-12-18): an operation whose words are the same but whose number code computes changes (median 3 becomes 6 after dropping 1,193 rows; cap limits) is asked again. Row counts alone do not count
- For T9: `plan_changes` does not say which `changed` operations wait for the user. Run `sort_operations` on them with the new impacts and the new Inspector result: lossless ones run alone, the rest are the approval pause. Its inputs: the old `plan.json` lines (`SavedPlan.operations`: operation, impact, decision), the new plan, the new impacts
- Files: `src/eda_agent/approval.py`, `tests/test_plan_changes.py` (new; `test_approval.py` untouched)

### T9: Re-clean tool (M)

- The chat state has the keys to replace after a re-clean: `inspected`, `plan`, `decisions`, `cleaning`, `cleaned_profile`, `cleaned` (the new attempt folder's Parquet) and `question` (the message that asked for it).

- [x] Router may pick `reclean`; inspector and planner run with the new question; the pause shows only the changes; clean from the input into `attempt_<n>/`; chart, totals, insight, report
- [x] Terminal: one `Redo? [y/n]` (user choice, 2026-12-19); the first report stays; 5 Qwen calls (router, inspector, planner, chart, one insight write) of 8
- [x] Only `y` or `yes` is a yes (blank, EOF or anything else is no); `y` approves what was proposed and restores nothing, with source `you`; asked even with `--yes`
- [x] Nothing to change (same plan) is not a pause: "already fits". Only steps that really ran count as dropped: one that never ran (not approved, undone) is no change, so it neither shows in the list nor makes a pause (fix after the first T9 commit, user OK 2026-12-19)
- [x] Old test deleted with the user's OK (2026-12-19): `test_chat.py`'s "tool not built yet" test and the `not_built` code
- For T10: follow-ups made after a re-clean are still numbered in `<run>/followups/`; the report to add them to is the attempt's `report.html`, not the first run's; `state["attempt"]` is cleared by the next message, so find the current report from `state["cleaned"].parent`; a re-clean stopped after `y` leaves a half-filled `attempt_<n>/` with no report, so never pick the newest folder on disk
- Files: `src/eda_agent/graph.py` (`redo_ask`, `chat_resume`), `src/eda_agent/steps.py`, `src/eda_agent/schemas.py` (`Redo`, `RedoAsk`), `src/eda_agent/cli.py`, `tests/test_chat_reclean.py`, `tests/test_chat_cli_reclean.py`, `tests/replies/chat_reclean/` (new files; `test_chat.py` lost one test)

### T10: Add to report (S)

- The follow-up to add is the state's `followup`, never the newest folder on disk (a stopped message leaves one with only a log).
- A SQL follow-up saves `charts` = 1 but has no chart (`chart.html` is missing): `add` must not try to draw T1. Its table is one Total row.

- [x] `add` puts the answer on screen (its claims, chart and a link to its rows) into `followups.json`; the report gets a plain Follow-ups section (restyle comes later)
- [x] User decision (2026-12-19): `add` re-renders the same `report.html` (the plan's "first report is never overwritten" is for the chat's own work); the report is the one the chat reads: the run folder's, or `attempt_<n>/` after a re-clean
- [x] `add` adds the answer on screen only: nothing after a Can't do, a re-clean, a "no", a failed or stopped message, or before any question. The same answer twice: "Already in the report."
- [x] Old test changed with the user's OK: `test_chat_cli.py`'s blank-lines test now expects "Nothing to add yet: ask a question first." (renamed)
- Files: `src/eda_agent/stages/report.py` (`followups=` parameter, default empty: `test_report.py` untouched), `src/eda_agent/templates/report.html.j2`, `src/eda_agent/steps.py` (`add_followup_step`), `src/eda_agent/graph.py` (`chat_state`), `src/eda_agent/schemas.py` (`SavedFollowups`), `src/eda_agent/cli.py`, `tests/test_report_followups.py`, `tests/test_chat_cli_add.py` (new)

### Checkpoint B (after T10)

- [x] Paid (user said use as many runs as needed, 2026-12-19): one scripted chat on the sample, recorded in `tests/replies/recorded/sample_chat/` by `tests/test_live_chat.py`; replayed free by `tests/test_recorded_chat.py`. 9 paid calls, no retries, 23,310 tokens in and 2,863 out (the pipeline's 5 calls were replayed from `recorded/sample`)
- [x] Every shown number ✓ by code and again by hand in plain DuckDB (UK 42,904 units, 93.74%; 33 customers with 2+ invoices; customer 15061 9,407.34; 17850 297 lines; 1,205 lines, 24.49%, with no CustomerID). Netherlands (2 rows) was never claimed
- Findings from real Qwen (first recording): the router picked chart, sql, reclean. The SQL id query was right on the first try. For "which customers will leave?" the router said to drop rows with no CustomerID, but the planner did not plan it (it read "never fill an id" as "do nothing"), so the re-clean changed almost nothing
- [x] Fix (user, 2026-12-19): one rule in `planner_v1.txt`: a missing id is never filled; if the question is about what the id names (per customer), drop those rows (`drop_rows_where`, `is_missing`); with no question, or one that does not need it, skip. Checked on real Qwen, 2 runs each: churn question drops (2 of 2), "which countries buy the most?" skips (2 of 2), no question skips (2 of 2). Re-recorded `tiny` and `sample` planner replies (same operations as before, so `test_recorded.py` is unchanged) and the chat
- [x] Second recording (9 paid calls, 23,383 tokens in and 2,972 out, no retries): the Redo? list is `new: drop rows where CustomerID is missing -> 1,205 rows (24.10%)`; the re-clean goes 5,000 to 3,716 rows with no missing id. Every shown number is ✓ by code and by hand in plain DuckDB (UK 97,878.97 money, 96.06%; 33 customers; customer 15061 9,407.34; 17850 297 lines; UK 95.48% after the drop). Qwen's chart pick differed from the first recording (money instead of units): that is normal run to run, so `test_recorded_chat.py` holds the new numbers (user OK)
- Known: "Germany is the smallest country shown" passes the check (ranking words are M7); one prompt line checked on 2 runs per case is not a measurement: the M7 eval on injected errors measures it
- [x] Review with the user (user OK 2026-12-20)

## Phase 4: the app (gated on the UI design talk)

- The first rows of a SQL answer sit in the chat state's `reply` (checkpointed, never sent to Qwen). Before the app, read them from `followups/<n>/result.csv` instead, so no row sits in state (needs edits to `test_chat_sql.py`: ask first).
- The 8-call count lives in the compiled chat graph, which `st.cache_resource` shares between browser sessions (ADR-0004): two users would reset each other's count. Use one graph per chat, or count by `thread_id`.

- Chart complaints from the user after trying T6 (2026-12-18), for the design talk. Seen on `followups/1/chart.html` (a line over 2 days):
  - the value axis starts at 1,800, not 0, so a drop of 36% looks like a crash;
  - a line between 2 points implies a trend; dots with labels, or bars, would read better;
  - no values on the points: you hover to read 2,895 and 1,851;
  - raw axis names ("InvoiceDate", "count of rows"), very wide and short, a lot of empty space;
  - the page holds only the chart: the checked claims are only in the terminal, not next to it.
- Idea from the same talk: a **"worth showing" check**. Today a chart or claim is made whenever the form fits, even when it says little: "per day" over 2 days gives a 2-point line. A code rule (no extra Qwen call) could say so instead, for example a line with under about 5 points becomes "only 2 days of data, so this is a comparison, not a trend". Code: the rule and its limits. Design talk: how it reads to the user. Data: try it on a file with more days. Not a T7 job.
- [ ] UI design talk: the user brings UI skills and guidelines (or Claude finds them from the user's requests); decide the screen, layout and report look
- [ ] Tasks for the Streamlit app and the report restyle are written after that talk

## Phase 5: wrap up

- [x] `architecture.md` "Built so far" (milestone 6), README (the chat tools, a saved-reply example, the local-model note), glossary (one Tool entry; Router, Turn, Follow-up, Picked rows, Re-clean attempt, Redo)
- [x] `handoff.md` (M6 → M7)
- [x] Review the branch: `no-mistakes` not installed (see the handoff); a fresh read-only session ran `/code-review` and `review-2axis` (17 findings). Fixed with new tests: a crash in one chat message, terminal escape codes, formula cells in `result.csv`, typing `y/n` at the approval prompt, the "10 seconds" wording. The rest is listed in the handoff
- [ ] PR without Claude attribution; CI green; the user merges
