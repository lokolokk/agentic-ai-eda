# Product requirements

## Problem

Exploratory data analysis (EDA) starts with the same chores every time: load the file, profile it, find the problems, clean them, chart the data and write up what it shows. LLM agents can automate this, but the popular ones either only report on the data or change it with little oversight. When an agent cleans data, nobody checks whether the cleaning was right, and no widely used tool measures how often it is wrong.

## Goal

An agentic EDA pipeline whose cleaning is **gated, verified and measured**:

- **Gated:** every destructive change waits for a human to approve it.
- **Verified:** code compares every cell before and after each change, and undoes a change that went further than it should.
- **Measured:** an evaluation on datasets with known, injected errors reports how many errors the pipeline finds and fixes, and how many clean cells it damages.

## Users

- **User:** a data scientist or other data-role person who wants to hand off the boring, repeated EDA and cleaning, and still gets a trustworthy cleaned dataset and report. Later users go deeper: modeling, machine learning, deep learning.
- **Audience:** tech recruiters and interviewers. The README and a video of about a minute present the project (since 2026-12-27, instead of a live presentation); they do not run it. The docs, ADRs and eval results are part of the product.

## What it does

1. Upload a table (a UTF-8 CSV; Excel, Parquet and SQL query results are not built), optionally with an EDA question ("which countries buy the most?"). The question steers which issues and fixes come first and, after cleaning, gets an answer from checked numbers.
2. The pipeline profiles it and lists the data-quality issues it found, ranked and explained.
3. It proposes a cleaning plan made of whitelisted operations.
4. Lossless fixes (trim whitespace, parse types and dates) apply on their own. Destructive fixes (drop duplicates, impute, merge categories, cap outliers) wait for the user to approve or reject each one.
5. Code applies the approved operations, checks each one, profiles the cleaned data, and shows what each one changed.
6. The pipeline draws charts and writes insights. Every number in an insight is recomputed, and unsupported claims are dropped.
7. The user downloads an HTML report and the cleaned dataset; the cleaning log is in the run folder. A standalone script that reproduces the cleaning without the LLM is not built.

## Why the question comes first

The right cleaning depends on what you want to learn. Same sample, one run each of the real Qwen model (2026-12-13), so an example, not a measured effect:

- Asked "which countries buy the most?", it ranked repeated rows first and missing customer ids low: country totals do not need a customer id.
- Asked nothing, it ranked missing customer ids first and added a type issue on that column.

A repeated row is a bad idea to keep when you total sales. A missing customer id only hurts when you count buyers. So the question is optional, but it is asked up front: it steers which destructive fixes are proposed first. Until milestone 5 it only steers; it is answered after cleaning.

## Scope

In scope:

- Tables only. Date and free-text columns are handled as column types.
- Small to medium data: up to about 10M rows locally (about 1 to 2M on a public demo, on hold).
- A single-page Streamlit app: upload, working, approve, results.
- An `eval/` harness with baselines and published results.

Out of scope:

- Images, documents, nested JSON or other non-tabular data.
- Modelling or prediction.
- Repairing semantic or functional-dependency errors (for example, a wrong city for a zip code). The whitelisted operations cannot express them; the eval reports this limit per error type.
- Running LLM-written code in the app.

## Success

- On the injected-error eval, the LLM pipeline beats a rules-only baseline on detection recall **without** damaging more clean cells.
- It does better than an "LLM writes free pandas code" baseline on collateral damage.
- Results are reported as mean ± std over 3 seeds, per error type, under both an auto-approve and a rule-based reject policy.
- On hold since 2026-12-27, not part of success for now: a visitor runs a public demo end to end on a sample dataset ([ADR-0010](adr/0010-public-demo-owner-key-with-caps.md)).

## Constraints

- LLM: Qwen API (Singapore region), OpenAI-compatible. Model name comes from config.
- The LLM sees summaries, never raw rows.
- Public demo (on hold since 2026-12-27, no date): if it comes, Streamlit Community Cloud (about 2.7 GB RAM, sleeps after 12 hours idle). It uses the owner's API key with per-visitor and global daily call caps.

## Milestones

A living plan: 1 setup ✓, 2 skeleton (no LLM) ✓, 3 LLM brain (inspector, planner, approval) ✓, 4 cleaning (apply, cell check, profile) ✓, 5 charts and insights ✓, 6 app with chat mode ✓, 7 eval ✓, 8 presenting: README and video, then the repo goes public. Deploying is on hold.

**Milestone 8 (2026-12-27):** the README and a video of about 60 seconds replace the live presentation; no live demo ([plan](tasks/plan.md)). Where the older intents below say the owner presents live, this replaces it.

### Project intent (confirmed 2026-12-16)

- **Outcome:** a portfolio project that proves three job-description skills: agent orchestration, reliable LLM output, and data handling with tests. Pitched as an agent that takes over a data scientist's boring EDA and cleaning: autonomous by default, asks before anything risky.
- **Why now:** M1 to M5 built the engine but no story, so the goal felt unclear.
- **Success:** in a 5-minute walkthrough on the sample, a recruiter can tick all three skills, each backed by something they see:
  - orchestration: the graph, the approval pause, the chat loop
  - reliability: checked numbers, dropped claims, the eval score (M7, the headline result)
  - data and tests: verified cleaning, the test suite, CI
- **Constraint:** the owner presents it live. The LLM never computes a number. API cost stays low.
- **Out of scope now:** training models, agents that write code, self-serve users. The README will show where modeling and ML plug in later.
- **Hybrid plan for M6:** one app, one flow on the same tools (changed from "two modes" on 2026-12-17, see "Milestone 6 intent" below).
  - Skip (no request): the fixed pipeline, one click. Also what the eval runs.
  - Chat: after the report, a router agent picks the next tool from a fixed menu, based on what the user types, in a loop. Destructive fixes still wait for approval and every claim is still checked.
  - First M6 check: call the stage functions with no graph, to prove they work as tools.
  - M6 also restyles the HTML report, which looks plain today (user asked, 2026-12-17).
- **SQL direction for M6 (user chose, 2026-12-17):** Qwen may write its own read-only SQL over the cleaned data, to ask questions the fixed chart and table form cannot. It gets summaries back, never rows, and claims are still checked against the result table. Not PowerShell or Python. This reverses "no LLM-written code in the app" for SQL only, so M6 writes an ADR for it (supersedes that part of ADR-0006) and settles how DuckDB is locked down (no other files, no writes) and how "summaries only" is enforced.

### Milestone 7 intent (confirmed 2026-12-24)

- **Outcome:** a score table that shows how well the system cleans, beside other ways to clean the same files.
- **User:** the owner presenting; a recruiter reading the README.
- **Why now:** the cleaning is built, but nothing says how good it is. Cleaning comes before analysis, so it is scored first; charts and chat answers come later.
- **Success of the first small run:** a table the user trusts, for simple rules and our system, on one clean table with known planted mistakes. A low score is still a success if it is right.
- **Constraint:** our own code, no eval framework (the output is a table, so scoring is comparing cells). Neither cleaner sees the answer key.
- **Out of scope for the first run:** everything under "Later" in [plan.md](tasks/plan.md).
- **Decisions:**
  - **Order:** the cleaning test first, small. The real-mess test, the question test and ranking words follow, each with its own talk.
  - **First table:** Seattle weather (about 1,461 rows, public domain).
  - **Mistakes:** repeated rows, extra spaces, spelling variants, extreme numbers. Missing values, blank cells, wrong types and impossible values come with the full run.
  - **Marks:** fixed (exactly the original), softened (closer, not the original), missed; plus how far off for extreme numbers, and good cells broken. "Softened" is our own word, not a standard one, so the results explain it.
  - **Approval:** yes to all in the first run; yes to all and a careful manager (a rule-based reject policy) in the full run, on the same AI suggestions.
  - **Cleaners:** simple rules and our system first. The AI writing any code joins in the full run, because its code needs a safe place to run.

### Milestone 6 intent (confirmed 2026-12-17)

- **Outcome:** upload a table, get clean data and a business report (findings, charts, checked numbers), then keep asking questions.
- **Why the request comes before cleaning:** the request decides the cleaning. Same file: "which country sells the most?" keeps rows with no customer id (they are still sales); "which customers will leave?" drops them. Looking at the data changes nothing, so profiling runs first.
- **Flow (one flow, not two mode buttons):** upload → profile (no changes) → the user types a request or clicks Skip → cleaning planned for that request, risky fixes wait for approval → report → a chat box under it. Skip is today's no-question run.
- **Follow-ups:** a new request gets new charts and claims when the current cleaning still fits. When it needs different cleaning, the app says what would change and asks before re-cleaning from the original file. Earlier results stay.
- **User:** the owner or a data person who then writes a business report or moves on to ML. In the demo: a recruiter watching the owner.
- **Report reader:** a business reader. Answer and finding cards and charts up top, technical sections folded away.
- **Success:** in 5 minutes on the sample, the owner uploads, asks, approves, sees a ✓ answer, asks a follow-up that needs a new chart, and downloads `cleaned.csv` and the report.
- **Constraints:** Qwen never computes a number and never sees single rows (known gaps, listed in ADR-0009: a near-unique `by` column, the Inspector's column meanings, and counts under 5 in the cleaning notes). Qwen may write read-only SQL and gets summaries back.
- **Out of scope:** "before you model" notes for ML (later), the replay script (M8), the eval and ranking words (M7), deploying (M8).
- **Grill decisions (2026-12-17):**
  - Re-cleaning on a follow-up: the chat agent flags that the new question needs different cleaning; only then the planner runs, and the user sees just the changes and approves. Not a re-plan on every follow-up (plans vary between runs and it costs 2 calls), and not only when the user asks.
  - Follow-ups and the report: each chat answer has an "Add to report" button; only the ones the user picks go into the downloaded report. A re-clean starts a fresh report, since its numbers come from different data.
  - Chat tools: the chat agent picks one of 4 per message: Chart (the existing chart form), SQL (its own read-only query, only when the chart form cannot answer), Re-clean (flags that cleaning should change; the planner proposes), Can't do (a one-line reason). Locked for the agent, open for developers. Every Can't do request is saved, so real use shows which tool to build next.
  - Small groups (closes the ADR-0009 gap): a number with fewer than 5 rows behind it is hidden from Qwen, in chart tables, extra tables and SQL results alike. The user still sees it. When hiding leaves a single group that the Total minus the shown groups would reveal, code hides more (the subtraction leak). Trade-off accepted: Qwen cannot answer one-row questions ("the biggest single order"). Research 2026-12-17: products like Snowflake Cortex Analyst and Databricks Genie send schema and sample values under zero-retention terms; none documented a minimum group size, so this is stricter than usual.
  - Chat memory: the chat agent sees the last 5 messages (what the user typed, the tool it picked and its settings), so "now just France" works. Never rows, only the summaries it already saw.
  - The chat loop is a second LangGraph graph (agent → tool → agent), reusing the approval pause and the checkpointer ([ADR-0016](adr/0016-chat-is-a-router-loop-over-a-fixed-tool-set.md)).
  - Terminal chat too: `eda-agent <csv> --chat` (a flag, so `eda-agent <csv>` keeps working) runs the same chat graph with the same tools, approval as y/n, `add` to put the last answer in the report, and charts saved as files (their path is printed). Plain text, no terminal polish. It lets chat be built and checked before the app's UI is designed. The one-shot `eda-agent <csv>` stays as it is for the eval.
  - SQL locks: no file access (only the cleaned table is visible), read-only, one statement, a 10-second time limit that stops most queries (a few, such as `repeat` with a huge count, ignore it: the M8 sandbox closes that gap). A blocked or failed query goes back to Qwen with the error for one retry, then Can't do. The 5-row rule applies to what comes back.
  - When in doubt, hide: a query that returns only row numbers (`file_row_number`) picks rows; code fetches them, counts them and gives Qwen one Total row, so "33 customers" is checked like any total. Any other SQL result is never shown to Qwen and gets no insight write; the user sees it all. ([ADR-0017](adr/0017-qwen-writes-read-only-sql-and-sees-summaries.md)).
  - Closing the app starts fresh: the chat is gone, the run folders stay in `runs/`. No list of past runs and no resume in M6.
  - Cost cap: at most 8 Qwen calls per chat message; past that the message stops with "This took too many steps". Real M5 runs (2026-12-15/16): a full run is about 16k tokens in and 2.4k out; a chart or SQL follow-up is estimated at about half that, a re-clean about one full run.
  - Later option, not M6: run with a local model (Ollama speaks the same OpenAI-style API as `llm.py`), noted in [run.md](run.md). The small-group rule stays either way.
  - The app's screen and UI design, parked on 2026-12-17, was settled in the UI design talk on 2026-12-21: see "App UI intent" below.

### App UI intent (confirmed 2026-12-21)

- **Outcome:** a one-page Streamlit app that shows the agent cleaning and analysing a CSV step by step, the human approving, and code proving every number.
- **User:** the owner presenting live; a recruiter watching.
- **Why now:** the engine and the terminal chat are built, but nothing shows the "how" visually. Recruiters need the how to trust the answer.
- **Success:** in 5 minutes on the sample, a recruiter sees the agent run (station map), the owner approves fixes, a ✓ answer with its tagged trail, charts that do not mislead, a chat follow-up, and the downloads.
- **Constraint:** calm and light, like a lab report, with no "AI demo" look (no gradients, glow, emoji icons or identical card grids). The worth-showing check is code only: no extra Qwen call and no prompt change, so no recorded reply goes stale.
- **Out of scope:** dark mode (later), more worth-showing rules, public-demo limits (M8), the eval (M7), new chat tools.
- **Decisions:**
  - **What the page must show (7 musts):** the agent running (a station map), the chat box, the uploaded CSV (a preview of the first rows), the approval form, the data before and after cleaning, the answer and charts with their ✓ claims beside each chart (dropped claims shown too), and the downloads (`cleaned.csv`, `report.html`). A cost meter (Qwen calls and tokens) is optional.
  - **Station map:** the pipeline as stations in a row (Upload, Issues, Plan, Approve, Clean, Charts, Claims, Report). The current one is lit, done ones get ✓, later ones are grey. Approve gets its own "waiting for you" color. A chat message gets a short map (Router, the tool, Claims check).
  - **Trail:** 5 steps under the answer, one line each, each opening for detail: Issues and Plan (as one line), Approve, Cell check, Charts, Claims check. Profile and Totals prove nothing on their own and stay folded under "Data details".
  - **Who-did-it tags:** every trail line carries one of three tags: **AI decided**, **You decided**, **Code checked**. They show in the live progress, on the results, under each chat answer, and in the downloaded report. They map to what the demo proves: agentic, human in the loop, evidence.
  - **Look:** a calm lab report in light colors, in both the app and the report: a white page, one accent color, plain readable text, big clear numbers. (Replaced on 2026-12-23 by [ADR-0020](adr/0020-the-stitch-look-and-an-app-only-style-file.md).) Dark mode was considered and left for later (a projector can wash it out, and the report gets printed).
  - **Charts (the user's complaints from 2026-12-18):** every value axis starts at 0; a line over time with under 5 points is drawn as bars; values are written on the bars (and on a long line only the first, last and highest point); axis names are plain words ("Day", "Order lines"), made for display only; a fixed, taller shape; the chart's ✓ claims sit right under it.
  - **Worth-showing check:** a code rule on the chart's table before drawing. A line over time with under 5 points becomes bars with a note ("Only 2 days of data, so this compares the days. It can't show a trend."). A bar chart with only 1 real group becomes one line instead of a chart ("Only one country in the data: United Kingdom, 42,845 units."). The note is tagged **Code checked**. It changes only how the chart is drawn, never the chart spec Qwen picked or what claims are checked against ([ADR-0018](adr/0018-worth-showing-is-a-code-rule-at-draw-time.md)).
  - **Results on the app page:** the app and `report.html` are built from the same pieces (the same template pieces for the text, the same chart function for the figures), so the results show once on the app page with no box around them, and the download looks like the screen. If Streamlit cannot show those pieces, the fallback is the whole report in a framed box. A spike decides before the app is built.
  - **UI skills:** `frontend-design` (Anthropic, a design plan before code) and `unslop` (an audit for the "AI look" after building) are copied into the project at a pinned commit, with their licenses and credit. `dataviz` (installed) checks the charts. `impeccable` is skipped: its installer turns on telemetry, adds hooks and downloads a binary, and it grew out of `frontend-design`.

### Milestone 2 intent (confirmed 2026-12-07)

- **Outcome:** `uv run eda-agent samples/online_retail_5k.csv` runs ingest → profile → 4 stub agents → report, wired in LangGraph.
- **User:** the developer while building, plus `/verify` and CI.
- **Why now:** build and test the pipeline's wiring first with stub agents. M3 to M5 swap in real agents and add new steps (Approve, Clean, Verify) without rebuilding what works.
- **Success:** a run writes `runs/<date_time>/` with `data.parquet`, `profile.json` and `report.html`. The report has one row per column and a "not built yet" note per agent section. `/verify` passes all 3 steps.
- **Constraint:** profile with DuckDB only (fg-data-profiling comes later, see ADR-0001). No LLM calls. Stub agents return empty lists.
- **Out of scope:** fg-data-profiling, cleaning, charts, real agents, the Streamlit app, and Excel, Parquet or SQL input (CSV only).

### Milestone 3 intent (confirmed 2026-12-09)

- **Outcome:** `uv run eda-agent <csv> [--question "..."] [--yes]` lists the issues, proposes fixes from the whitelist, asks y/n/note for each destructive fix, then writes `plan.json` and a report with the issues, the plan and the decisions. The data is not changed yet.
- **User:** the developer while building, plus `/verify` and CI.
- **Why now:** M4 (cleaning) needs an approved plan to apply.
- **Success:** a real Qwen run on the sample works end to end. Default `pytest` stays free and needs no key. `/verify` passes; the PR has green CI and is merged by the user.
- **Constraint:** the LLM sees the profile, never rows. Code validates every LLM reply. Only `llm.py` calls Qwen. Paid calls only when the user says so.
- **Decisions:**
  - `--question` only re-ranks issues and fixes in M3. It is answered in M5, after cleaning. The eval runs without it.
  - Issues: code rules flag the obvious ones. The LLM ranks, explains and adds issues; code drops additions whose column or kind is unknown. The LLM may soft-dismiss a rule flag with a reason; the user sees it and can restore it.
  - Profile adds: counts of negatives, zeros, leading or trailing spaces, and inf/nan; top values, value shapes (letters → A, digits → 9), std, text length min/max, blank count (empty or whitespace-only text; CSV ingest already turns empty cells into missing), constant flag, all-unique flag. Text columns with 20 distinct values or fewer list all values; otherwise the 5 most common. A text column where every value is different lists none, and shapes are skipped for values longer than 20 characters. Stored values are cut to 50 characters. The LLM labels what a column means in Inspector.
  - Fix whitelist (9 since 2026-12-26: `empty_cells_where` makes the cells of one column missing where a condition holds and keeps the rows; it always asks; 8 before): `trim_whitespace`, `parse_type`, `drop_duplicates`, `fill_missing`, `merge_categories`, `cap_outliers`, `drop_rows_where`, `blank_to_missing` (whitespace-only text becomes missing; renamed from `empty_to_missing` on 2026-12-12 because empty cells already load as missing). Code decides which are lossless (auto) and which ask.
  - Approval: one destructive fix at a time, y/n/note. `--yes` approves all. A note is recorded only; `n` always skips the fix.
  - Tests: hand-written fake replies for odd cases, recorded Qwen replies for normal runs, `pytest -m live` by hand.
  - The user approved updating 5 existing tests (`test_stub_agents`, `test_graph`, `test_report`, `test_profile`, `test_cli`), expected values only.
- **Grill decisions (2026-12-10):**
  - Terms: Flag, Issue, Dismissed issue, Operation, Whitelist, Lossless and Destructive operation (see `GLOSSARY.md`). Issue design: ADR-0013.
  - Lossless (no approval): `trim_whitespace`, and `parse_type` only when every value converts. All other operations ask.
  - Issue kinds (8): `missing`, `duplicate`, `whitespace`, `wrong_type`, `spelling_variants`, `outlier`, `impossible_value`, `blank`.
  - Issues are ranked and labelled HIGH / MEDIUM / LOW; code rejects a reply where a lower label sits above a higher one.
  - The Planner proposes at most one operation per issue, or none with a reason. It also plans one for each dismissed issue, off unless the user restores it at the same prompt.
  - Each prompt shows the rows or cells affected and their %, counted by code before anything is applied.
  - `--yes` approves proposed operations only; dismissed issues stay dismissed.
  - Qwen gives no valid answer in 3 tries (2 retries): stop with a one-line error; the run folder keeps the data and profile.
  - No terminal and no `--yes`: stop at the start, before any LLM call.
  - Qwen temperature is 0 and logged. `cap_outliers` takes a method (`iqr`, `percentile_1_99`); code computes the limits. Constant columns and inf/nan are profile facts only, with no code flag.
  - Run state is kept in memory during approval; on disk comes with the app (M6).
  - Each run writes `llm_log.jsonl` (model, prompt version, tokens, cost, retries; never the key).
- **Out of scope:** applying fixes (M4); answering the question (M5); the LLM re-planning from a note (M6); the app (M6); sample rows for the LLM (later, only if the eval shows they help); resuming a run after quitting; cross-column checks; non-CSV input.

### Milestone 4 intent (confirmed 2026-12-14)

- **Outcome:** after approval, `uv run eda-agent <csv>` applies the approved operations, checks each one, and writes `cleaned.parquet`, `cleaned.csv`, `cleaning_log.json` and `profile_clean.json`. The report shows what each operation changed. The input data is never changed.
- **User:** the developer while building, plus `/verify` and CI.
- **Why now:** charts and insights (M5) must run on cleaned data, and the eval (M7) needs the exact count of damaged cells.
- **Success:** the sample cleans end to end on saved replies with counts that match hand counts; `/verify` passes; the PR has green CI and is merged by the user.
- **Decisions (interview and grill, 2026-12-14):**
  - Fixed order by kind: merge, trim, blank→missing, drop duplicates, drop rows, empty cells, cap, fill, convert (ADR-0014). The ranking only decides the prompt order.
  - The number on a prompt is a promise: fill values and cap limits are applied exactly as shown, never recomputed.
  - A cell check after every operation compares every cell (hidden row number). Changes outside the operation's scope undo it and cleaning goes on (ADR-0005). Planned vs actual counts are shown, never a failure; more than planned is marked ⚠.
  - Convert turns values that don't fit into missing; the prompt now says how many before you answer. Duplicates or new missing values left after convert are shown in the report.
  - `cap_outliers` stays in the whitelist (asks every time); revisit after the eval.
  - The cleaned data is profiled once at the end; the report gets a Cleaning section and a before/after table. The CLI prints a `Cleaned:` line.
- **Out of scope:** the standalone replay script and re-applying a saved plan without the AI (M8); the AI re-planning from notes (M6); answering the question (M5).

### Milestone 5 intent (confirmed 2026-12-15)

- **Outcome:** after cleaning, the report opens with the question and a ✓ checked answer, or with **Key findings** (3 to 5 checked insights) when there is no question. Then 3 to 6 charts, then the dropped claims (numbers code could not confirm) at the bottom.
- **User:** the developer while building, plus `/verify` and CI. Later, reviewers reading the report.
- **Why now:** M4 made cleaned data; the question has only steered ranking so far. M5 answers it.
- **Success:**
  1. The sample run on saved replies shows that shape.
  2. Three real paid Qwen runs on the sample, run with the user's OK, show the same shape with every shown number ✓: "which countries buy the most?", "which products sell the most?", and no question.
  3. `/verify` passes; the PR has green CI and is merged by the user.
- **Constraint:** charts and insights use the cleaned data. The LLM sees summaries and totals computed by code, never rows (ADR-0009). Charts are specs that code checks and draws from a fixed menu of chart functions; the LLM never writes code (ADR-0006). Every number in a claim is recomputed by code (ADR-0007). The insight agent may loop with code (ask for totals, read them, write claims), capped at a few rounds. Default `pytest` stays free: a small set of saved replies, one of them recorded from a real run.
- **Interview decisions (2026-12-15):**
  - Answer first, charts after: explanatory reports lead with the answer (Minto's pyramid, BLUF, Knaflic's exploratory vs explanatory); profilers such as ydata-profiling lead with stats and answer nothing.
  - Dropped claims are shown, with what code found, so the check is visible.
  - Each agent is a separate Qwen call; they share only what code puts in their `<data>` block.
- **Grill decisions (2026-12-15):**
  - Code computes every number; the LLM picks what to look at and writes the words (ADR-0007, updated).
  - Charts and claims share the totals tables code computes: `cleaner → chart → tables → insight → report`. The chart agent orders 3 to 6 chart specs (1 call). The insight agent reads the specs and their tables, may ask for up to 3 more tables (call 1), then writes claims (call 2). The call cap is a setting, default 2 (ADR-0015).
  - Chart menu: bar (totals per group), line (totals over time: day, week, month, year), histogram (20 bins, set by code). Scatter later.
  - The form for a chart or table: type, `by` (a column or a time step), measure (a number column, or one number column times another, such as Quantity × UnitPrice), total (sum, count, mean), top (at most 10), at most one filter (`==`, `!=`, `<`, `<=`, `>`, `>=`), log scale yes/no. Every answer names its measure.
  - Code always adds an "Others" row and a "Total" row, so a share is of all rows. Rows with no value in the `by` column show as "(missing)" and count in the total.
  - Claim kinds: total ("France: 110"), share ("65% of sales"), top ("France is #1"). Every number in the sentence must match code at the sentence's own rounding. Comparisons come later.
  - A claim from a chart table points to its chart; a claim from an extra table shows that small table under it.
  - The agents get the cleaned profile, the question, the Inspector's column meanings and a cleaning summary (applied, undone, not approved). Not the input profile, flags, plan, notes or rows.
  - No currency signs: the CSV does not say which currency, so code could not check one.
  - A claim on a column whose fix was undone or not approved is kept, with a ⚠ note.
  - The question cannot be answered from the table: one line with the reason, then Key findings. The answer claim is dropped: "No checked answer" plus the dropped claim, then Key findings. Fewer than 3 findings pass: show those that passed.
  - Report order: question and answer (or Key findings), charts, data and cleaning (the M2 to M4 sections), dropped claims.
  - Charts are Plotly, with plotly.js loaded from the web, so the report stays small (it needs internet to show charts); Streamlit (M6) shows the same figures.
  - The CLI adds `Answer: ...` (only with `--question`) and counts on the `Report:` line: `(3 findings, 4 charts, 1 dropped)`.
- **Out of scope:** follow-up chat about charts and insights (M6, a chat box in the app that reuses M5's specs and checks); report and app styling (M6); the Streamlit app (M6); the eval (M7); the replay script (M8); non-CSV input.

Background research: [research report](research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md). Decisions: [docs/adr/](adr/).
