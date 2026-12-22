# Architecture

**Core rule:** the LLM decides, code computes. The LLM sees summaries, never raw rows, and every LLM output is validated before code acts on it.

## Built so far (milestone 6)

- **Runs:** `uv run eda-agent <file.csv> [--question TEXT] [--yes] [--chat]` writes `runs/<date_time>/` with `data.parquet` (the input, never changed), `profile.json`, `llm_log.jsonl`, `plan.json`, then `cleaned.parquet`, `cleaned.csv`, `cleaning_log.json`, `profile_clean.json`, `insights.json` and `report.html`. The CLI prints `Cleaned: ...`, then `Answer: ...` (only with `--question`: the checked answer, `can't answer: <reason>` or `no checked answer`), then `Report: ... (N findings, N charts, N dropped)`; the last two read `insights.json`, and stdout is UTF-8.
- **Real:** ingest, profile (DuckDB stats, plus counts the rules need), rules (code flags), Inspector and Planner agents (Qwen through `llm.py`: validate, retry, log), measure (how many rows or cells each operation would touch, plus the numbers it promises), approve (pauses with `interrupt()`; the CLI asks y/n/note), clean (applies the approved operations), verify (a cell check after each one), report (issues, plan, decisions, cleaning).
- **Charts and insights:** the chart agent (3 to 6 `ChartSpec`s), `totals` (code computes one table per chart from `cleaned.parquet`) and the insight agent (asks for up to 3 more tables, writes claims, code checks every number) are wired in. Both agents read `cleaned_profile` and the cleaning summary, never raw rows. `insights.json` holds the tables and every claim, kept and dropped, and the report renders from that file. Report order: the question and its ✓ answer (or "Can't answer" with the reason, or "No checked answer" with what code found), Key findings, the charts (Plotly, plotly.js loaded once from the CDN; "Others" gets no bar and is one line under its chart), the data and cleaning sections, then the dropped claims. A claim from a chart links to it; a claim from an extra table shows that table under it; a ⚠ banner sits on top for each whole-table fix that was undone or not approved.
- **Locked SQL (M6, T2 and T7):** `stages/sql.py` runs one SELECT over a cleaned Parquet file in a locked-down DuckDB and returns the rows or a one-line error that is safe to send to Qwen. A query that returns only `file_row_number` picks rows: code fetches them, counts them and builds the one-row table Qwen may read (`row_ids`, `picked_rows`, `sql_table`) ([ADR-0017](adr/0017-qwen-writes-read-only-sql-and-sees-summaries.md)).
- **Terminal chat (M6, T6):** `--chat` asks "What do you want to find out? (Enter to skip)" (unless `--question` is given), runs the pipeline as before, then asks "Ask a follow-up:" until `quit` or the end of the input. A chart answer prints its checked claims (`✓ ...`), how many were dropped, and `Chart: <path>`; a Can't do prints its one line; `add` puts the answer on screen into the report the chat reads (T10: `add_followup_step` renders that `report.html` again with a plain Follow-ups section: question, the answer first, checked claims with their ⚠ notes, how many were dropped (unconfirmed and hidden from the AI counted apart), the chart of a Chart answer, a link to the rows of a SQL answer; with no follow-ups the page is byte for byte what it was; `followups.json` next to it lists the answers added, as paths relative to the run folder). Nothing is on screen after a Can't do, a re-clean, a "no" or a failed message, so `add` then says so. A SQL answer prints the same way (its ✓ count, or the first rows of any other result, which are also in `followups/<n>/result.csv`). A re-clean prints `This needs different cleaning:` with one line per change (`  new: ...`, `  also, by itself: ...`, `  no longer planned: ...`), then `Redo? [y/n]`; only `y` or `yes` is a yes, and it is asked even with `--yes`. After a `y` the usual `Cleaned:`, `Answer:` and `Report:` lines print for the attempt. A message that fails prints one line and the chat goes on. The chat starts from the finished run's state, which `run_pipeline_state` returns (`run_pipeline` still returns the report path).
- **Chat graph (M6, T5):** `build_chat_graph` in `graph.py` is a second graph, `router`, then one tool node, then the end. One message is one `chat_message` call on a thread; the checkpointer keeps the run's summaries (never rows) and the last 5 `Turn`s between messages, and `chat_message` clears what belongs to one message. Tools: **Chart** (totals for the picked form, one insight write with the typed message as the question, `chart.html` and `insights.json` in `<run>/followups/<n>/`, the first report never touched), **Can't do** (one line for the user, `{typed, reason}` added to `<run>/cant_do.jsonl`). **SQL** (T7: run Qwen's query, one retry with the error line, then Can't do; a list of rows is counted by code and gets one insight write; any other result goes to the user only, in `followups/<n>/result.csv`). **Re-clean** (T9): `reclean_plan` (inspector and planner again with the message as the question, `plan_changes` against the plan next to the chat's cleaned file), then `redo_ask` (only `interrupt()`: ADR-0004), then `reclean_run` (clean from the input into `<run>/attempt_<n>/`, chart, totals, one insight write, report). No change means "already fits" and no pause; `n` means nothing is redone. The chat then reads the new cleaning. 5 Qwen calls; the cap counts across the pause (`chat_resume`). The router logs to the run's `llm_log.jsonl`, the insight write to the follow-up's. A `CallLimit` around the sender stops a message at 8 Qwen calls (`TooManySteps`: "This took too many steps. Try a simpler question."); the next message on the thread starts fresh.
- **Plan diff (M6, T8):** `plan_changes` in `approval.py` compares a re-clean's new plan with the old `plan.json` lines: operations that do the same thing (and would write the same computed numbers) keep their answer under the new ids, new or changed ones are listed, gone ones are listed. Used by Re-clean.
- **Router (M6, T4):** `agents/router.py` reads one chat message and picks a tool (`chart`, `sql`, `reclean`, `cant_do`) as one flat reply. It sees the masked cleaned profile, the cleaning summary, the first question and the last 5 messages with the tool each got, never rows or a number code found ([ADR-0016](adr/0016-chat-is-a-router-loop-over-a-fixed-tool-set.md)). A chart pick is checked like any chart spec.
- **Hidden small groups (M6, T3):** every totals row carries `n`, the rows behind it. `stages/mask.py` makes the copy Qwen reads: rows with under 5 rows behind them are hidden, code hides more where Total minus the rest would give one away, histograms are hidden whole, and the cleaned profile loses min, max, and rare values. The user, `insights.json` and the report keep everything ([ADR-0009](adr/0009-llm-sees-summaries-only.md)).
- **Not built:** `app/` (the Streamlit app and the report restyle: designed on 2026-12-21, see "App" below; Phase 4 tasks in `docs/tasks/todo.md`), `eval/` (milestone 7), the standalone replay script and the sandbox for Qwen's SQL (milestone 8).
- **Steps:** each step's body is a plain function in `steps.py` (state in, the keys to update out, no LangGraph). The folder it writes to and the cleaned table it reads are arguments, so a chat follow-up or a re-clean attempt can pass its own. `graph.py` only wires them; only the approval pause (`interrupt()`) lives there.
- **Graph:** a straight line: ingest, profiler, rules, inspector, planner, measure, approve, cleaner, chart, totals, insight, report. It has an `InMemorySaver` checkpointer that knows the `schemas.py` types. A node cannot share its name with a state key, hence `profiler`, `inspector` and `totals` (which writes `tables`). Config and the Qwen sender reach the nodes by closure, never through state, so the checkpointer never stores the key.
- **Cleaning:** the `cleaner` node saves `plan.json`, reads it back (that file is the contract), runs `stages/clean.py`, then profiles `cleaned.parquet` into `profile_clean.json`. Approved operations run in a fixed order by kind, not plan order ([ADR-0014](adr/0014-apply-operations-in-a-fixed-order.md)). Fill values and cap limits are the numbers shown at the prompt, never recomputed; cap limits on a whole-number column round inward so the column stays whole. After each operation the cell check ([ADR-0005](adr/0005-verify-each-operation-by-re-profiling.md)) compares every cell with the table before it (a hidden `__row_id` matches rows). An operation that goes out of scope, or that raises a DuckDB error, is undone and cleaning goes on. The report shows planned vs actual counts, `⚠ more than planned`, undone operations in red, and what is left (duplicates, values a convert turned into missing).
- **Approval (built, T19):** `approve` pauses once with the whole list of waiting operations and resumes with the whole list of answers, so the app shows one `st.form`: a Yes/No radio per operation that starts empty (nothing is approved by default; an unanswered fix shows an error and does not resume), an optional note, one "Approve fixes" button. A dismissed issue asks "Restore and apply?". Answers are `Decision(source="you")`, checked with `check_answers`, and resume once. Qwen's explanations are shown with `st.text`, never as markdown. `Redo?` in chat is one y/n the same way ([ADR-0004](adr/0004-approval-node-only-interrupts.md)).

The rest of this document describes the finished design.

## Pipeline

```mermaid
flowchart TD
    A[Ingest] --> B[Profile]
    B --> R[Rules]
    R --> C[Inspector agent]
    C --> D[Planner agent]
    D --> M[Measure]
    M --> E{{Approve: human}}
    E --> F[Clean + cell check]
    F --> H[Chart agent]
    H --> T[Totals]
    T --> I[Insight agent]
    I --> J[Report]
```

| Step | Kind | File | In → out |
|---|---|---|---|
| Ingest | stage | `stages/ingest.py` | uploaded file → Parquet + column types (encoding, delimiter and types detected) |
| Profile | stage | `stages/profile.py` | Parquet → `Profile` (fg-data-profiling + DuckDB stats) |
| Rules | stage | `stages/rules.py` | `Profile` → flags with ids (duplicates, missing, negatives, zeros, extra spaces, blanks) |
| Inspector | agent | `agents/inspector.py` | `Profile` + rule-based flags → ranked, explained `Issue` list |
| Plan | agent | `agents/planner.py` | issues → `CleaningPlan` of whitelisted operations (validated JSON) |
| Measure | stage | `stages/impact.py` | plan + Parquet → rows or cells each operation would touch (nothing changes) |
| Approve | graph node | `graph.py` | plan → user decision per operation (`interrupt()`) |
| Clean | stage | `stages/clean.py` | Parquet + `SavedPlan` → cleaned Parquet and CSV, in a fixed order; runs the cell check after each operation and undoes one that went out of scope |
| Verify | stage | `stages/verify.py` | two tables → per-column changed cells, rows removed or added, in scope or not (called by Clean after each operation) |
| Charts | agent | `agents/chart.py` | cleaned profile + question + cleaning summary → 3 to 6 `ChartSpec`s, checked against the real columns |
| Totals | stage | `stages/tables.py` | `ChartSpec` + cleaned Parquet → a small totals table per spec (DuckDB); `stages/draw.py` renders it with trusted Plotly code |
| Insights | agent | `agents/insight.py` | specs + totals tables → asks for up to 3 more tables, then writes `Claim`s; `stages/check.py` recomputes each number and drops unsupported claims ([ADR-0015](adr/0015-charts-and-claims-share-totals-tables.md)) |
| Report | stage | `stages/report.py` | everything → HTML report, cleaned data, cleaning log, reproduction script |

- **Agents** (5) call the LLM. Each has its own name, prompt file and role. Their tests replay saved LLM replies.
- **Stages** (12) are plain code: data in, data out. No LLM calls, no LangGraph imports, so each is testable alone.
- There is no "coder" agent. Code that runs on the data is always ours; the "LLM writes free code" style exists only as an eval baseline.

## Modules

```
src/eda_agent/
├── config.py       # settings from env vars (API key, base URL, model)
├── approval.py     # what runs alone, what waits, what --yes does, how answers are read
├── llm.py          # the ONLY place that calls Qwen; validate + retry; logs model, prompt version, tokens, cost
├── replay.py       # saved replies instead of Qwen (tests, /verify); recorder; fingerprints
├── schemas.py      # Pydantic: Profile, Issue, Operation, CleaningPlan, Decision, ChartSpec, Claim
├── shared.py       # small helpers both stages/ and agents/ use
├── prompts/        # prompt text files, versioned
├── agents/         # inspector, planner, chart, insight, router (LLM)
├── stages/         # ingest, profile, rules, impact, clean, verify, tables, mask, draw, check, report, sql (plain code)
├── templates/      # report HTML template
├── cli.py          # the eda-agent command (__main__.py runs it too)
├── steps.py        # each pipeline step as a plain function, called by the graph
└── graph.py        # LangGraph wiring only
app/                # Streamlit app: no pipeline logic
eval/               # injected-error evaluation (real Qwen, run manually)
tests/              # pytest; tests/replies/ holds saved Qwen replies (hand-written and recorded)
```

## Data flow

- Data lives on disk as Parquet, keyed by run. Graph state holds the **path** and small summaries, never a DataFrame (checkpointers serialize state at every step).
- The LLM receives profiles, issue summaries and the totals tables code computes, never rows (ADR-0009, with one known gap listed there). Column names and sample values are delimited, truncated and marked as data.
- Every LLM reply is parsed into a Pydantic model. A failed parse is retried with the error message.
- `plan.json` holds the operations with their size, the numbers they promise and the decision (`SavedPlan`); Clean applies the approved ones. Later the approved plan is also exported with a standalone pandas/DuckDB script.
- Clean builds one DuckDB table per operation from the one before, so an undone operation just drops its table. Each operation kind is one function that returns the SQL (the `APPLY` table); values are bound parameters and column names are quoted.

## App

Planned, not built; `streamlit==1.68.0` is a dependency since T13 (design settled 2026-12-21: [PRD, App UI intent](prd.md#app-ui-intent-confirmed-2026-12-21)). One page (`app/main.py`), top to bottom: upload and question, CSV preview, the station map, the approval form, the results (answer, trail, charts with their claims, before and after data), the chat box, the downloads. `app/` holds no pipeline logic.

- **Running (built, T19):** `app/main.py` keeps the run in `st.session_state`: one graph per run (its sender counts calls, so a graph cached for every session would break a second run), the nodes that finished, the questions waiting. The Run button starts `graph.stream(..., stream_mode="updates")`; each finished node lights its station (`stages/stations.py` maps nodes to the 8 stations, `templates/parts/stations.html.j2` draws it into one `st.empty()` slot); after the stream the pause is read from `graph.get_state(...).tasks[0].interrupts`. The uploaded file is saved under a fixed name (`upload.csv`) in a temp folder, never under the user's file name; a "Use the sample file" button is the other way in. `.streamlit/config.toml` forces the light theme, turns usage stats off and hides the Deploy toolbar. Docs: [st.form](https://docs.streamlit.io/develop/api-reference/execution-flow/st.form), [st.radio](https://docs.streamlit.io/develop/api-reference/widgets/st.radio), [config.toml](https://docs.streamlit.io/develop/api-reference/configuration/config.toml), [AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest), [LangGraph streaming](https://docs.langchain.com/oss/python/langgraph/streaming).
- **Approval:** `approve` already pauses once with the whole list of waiting operations and resumes with the whole list of answers, so the app shows one form (a y/n per operation, one "Approve fixes" button) and resumes once. `Redo?` in chat is one y/n the same way ([ADR-0004](adr/0004-approval-node-only-interrupts.md)).
- **Results:** the app and `report.html` use the same pieces: the report template is split into parts (answer, trail, chart with its claims, data details) and `stages/draw.py` builds a Plotly figure that the report turns into HTML and the app passes to `st.plotly_chart(fig, theme=None)`. **T13 spike (2026-12-22, Streamlit 1.68.0): C holds** ([ADR-0019](adr/0019-app-and-report-share-pieces-through-st-html.md)). `st.html` is not iframed, so the parts show with no box; a scoped `<style>`, inline styles and `<details>` survive its DOMPurify pass; the chart draws offline in our colors. App rules: force the light theme in `.streamlit/config.toml`, scope every piece's CSS under one class, no `unsafe_allow_javascript`. Docs: [st.html](https://docs.streamlit.io/develop/api-reference/text/st.html), [st.plotly_chart](https://docs.streamlit.io/develop/api-reference/charts/st.plotly_chart) (`width="stretch"` replaces the deprecated `use_container_width`; `theme=None` keeps Plotly's own colors). Fallback if this breaks later: the whole report in a framed box. **Report layout (built, T16):** `report.html.j2` includes `templates/parts/` (style, answer, trail, charts with their claims, dropped); all CSS is scoped under `.lab`. Each chart's ✓ and ✗ claims sit under it; there is no Key findings section. Claims that cite an extra table are listed under More findings (kept) or Dropped claims (dropped). **App results (built, T20):** `report.results_view(...)` is the one view both the report and the app draw from (the app gets its inputs from the graph's final state, since `inspected` is not saved to a file). The app shows the answer, trail, each chart with its claims and note, More findings, Before and after, Dropped claims and two downloads (`on_click="ignore"`, so a click reruns nothing). Each chart goes through `st.plotly_chart(figure(spec, table, form), theme=None)`: `st.html` would drop a chart div's script. Before and after shows the first 10 rows that changed (`before_after(..., changed_only=True)`), the old value in quotes under each changed cell, and the first removed rows. Not built: the cost meter (optional) and the folded Data details.
- **Worth-showing check (built, T15):** `stages/worth.py`, `worth(spec, table) -> (form, note)`, plain code on the full totals table ([ADR-0018](adr/0018-worth-showing-is-a-code-rule-at-draw-time.md)). A line with under 5 drawn points is drawn as bars with "Only N days of data, so this compares the days. It can't show a trend."; a bar chart with exactly one group (no (missing), no Others) is one line of text ("Only one Country in the data: United Kingdom. Units sold: 42,845."), no chart. The report and the chat's `chart.html` call it and show the note under the chart as "Code checked: ..."; `figure()` and `draw()` take its form and never change the spec. The note is made at draw time and never saved. The terminal chat prints no note.
- **Trail (built, T16):** `stages/trail.py`, `trail(question, inspected, plan, decisions, cleaning, insights)` gives up to 5 lines (Issues and Plan, Approve, Cell check, Charts, Claims check), each tagged AI decided, You decided or Code checked, from the objects the report already has (the app passes the same ones read from `plan.json`, `cleaning_log.json`, `insights.json`). Approve counts only fixes a person was asked about; a step that did not run has no line.
- **Before and after data (built, T17):** Clean also writes `cleaned_rows.parquet` (one column `input_row`, 0-based: the input row each cleaned row came from; row k lines up with row k of `cleaned.parquet`, which gains no column). `stages/before_after.py` `before_after(run_dir, n, data=None)` (an attempt folder passes the parent run's `data.parquet` as `data`) returns the first n cleaned rows with changed cells marked (same rule as the cell check: compared as text) and what they were, plus the first n removed rows and the removed total. Read-only; nothing reaches Qwen.
- **Chat (built, T18):** one chat graph per chat, because the 8-call count and the saved state live in the compiled graph and `st.cache_resource` would share them between browser sessions ([ADR-0016](adr/0016-chat-is-a-router-loop-over-a-fixed-tool-set.md); `tests/test_chat_two.py` guards it). A SQL answer's rows are never in the chat state (`reply` is empty): `steps.followup_rows(folder)` reads them from `followups/<n>/result.csv` (the count from `insights.json`) and `steps.rows_text` formats them; the terminal chat prints the same lines as before.
- `app/demo.py` (M8) holds the public-demo limits (row cap, call caps, sample dataset).

## Evaluation

`eval/` injects known errors (seeded, each logged) into clean tables, runs the pipeline and scores detection, repair and collateral damage against two baselines (rules-only, LLM-writes-free-code). Raha hospital and beers act as a real-error control. See [ADR-0011](adr/0011-evaluate-on-injected-errors.md).

## Testing

- Default `pytest`: fast, free, no API key. The Qwen settings are removed from the environment in every non-`live` test, so a test that forgets to fake Qwen fails instead of billing.
- Saved replies come in two kinds. **Hand-written** (`tests/replies/tiny`, `sample`, and the chat folders `chat_sample`, `chat_sql`, `chat_sql_full`, `chat_reclean`): made up for odd cases, such as the restore prompt or a SQL query that returns a full table. **Recorded** (`tests/replies/recorded/`: `tiny`, `sample`, and `sample_chat` for one real chat): real Qwen replies, each with a fingerprint of the prompt, data and schema it answered; if any of them changes, replay fails with "saved reply is stale".
- `pytest -m live`: real Qwen calls, paid, run by hand. `tests/test_live.py` re-records the pipeline, then `tests/test_live_chat.py` the chat (it replays the pipeline's first calls, so it runs second).
- CI on every PR: ruff, pytest, gitleaks.

Decisions behind this design: [docs/adr/](adr/).
