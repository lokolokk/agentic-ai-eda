# Handoff: milestone 6 build, T1 to T6 done → T7 onwards

Written 2026-12-18 at the end of Checkpoint A. Claims below may be stale: check the repo before relying on them. The planning handoff (2026-12-17) is in git history (`0eb87a0`).

## Where things stand

- Branch `claude/m6-build-938a60` (a worktree), **not pushed**, no PR yet. Base: `origin/main` after M5 (PR #6). Compare against `origin/main`, never local `main` (stale).
- **T1 to T6 are done and committed; Checkpoint A was reviewed by the user.** 661 tests pass, `/verify` passes (3 steps, plus step 3b, the scripted terminal chat). No paid Qwen calls since the T3 re-record.
- **Next: T7** in `docs/tasks/todo.md`, then T8, T9, T10, Checkpoint B, Phase 5. Phase 4 (the Streamlit app and the report restyle) is parked until the UI design talk. Build nothing for Streamlit.

## Read first, in order

1. `docs/tasks/todo.md`: T7 to T10, Checkpoint B, Phase 4 and 5. Every task carries notes from earlier tasks. Read them.
2. `docs/tasks/plan.md`: the 12 build rules, tests that may change, risks. Open questions 1 to 3 are answered.
3. ADRs: 0017 (SQL; the "How a SQL answer is counted" section is the T7 design), 0009 (small groups, "How it is built"), 0016 (chat), 0004 (approval pause), 0006, 0015.
4. `CLAUDE.md`, `docs/architecture.md` ("Built so far"), `docs/GLOSSARY.md` (Router, Tool, Turn).
5. The code: `src/eda_agent/steps.py` (all step bodies, `ChatState`), `graph.py` (`build_chat_graph`, `chat_start`, `chat_message`), `agents/router.py`, `stages/sql.py`, `stages/mask.py`, `cli.py` (`_chat`).

## What is built (T1 to T6)

- **T1:** step bodies are plain functions in `steps.py`; `graph.py` only wires them. Paths come in as arguments (`out_dir`, `cleaned`).
- **T2:** `stages/sql.py`: `run_sql(parquet, sql, timeout=10) -> SqlResult(columns, rows)`, or `SqlError` (one line, safe to send to Qwen). Locks: DuckDB settings, one statement of type SELECT, read-only transaction, 10 s timer, 1 GB, 10,000 rows. Planning errors (parser, binder, catalog) from an empty copy of the table pass through; runtime errors get a line written by code, because DuckDB quotes cell values.
- **T3:** `TotalsRow.n` (rows behind a number, counted by code). `stages/mask.py`: `mask_table` and `mask_profile`, `MIN_ROWS = 5`, `HIDDEN`. Chart and insight agents get the masked cleaned profile and masked tables. Claims about hidden rows are dropped; kept claims are also checked on the full table.
- **T4:** `agents/router.py`: `route(...) -> RouterReply` (flat: `tool`, `chart` (0 or 1 specs), `sql`, `reason`), `remember(...) -> Turn`, `router_v1.txt`.
- **T5:** `build_chat_graph`: `router`, then `chart_tool` / `cant_do_tool` / `not_built_tool`, then end. `chat_message` clears per-message keys. `CallLimit` in `llm.py` stops a message at 8 Qwen calls (`TooManySteps`). Chart: `followups/<n>/{chart.html,insights.json,llm_log.jsonl}`. Can't do: `<run>/cant_do.jsonl`. **SQL and Re-clean currently answer "not built yet" (`not_built_tool`): T7 and T9 replace that.**
- **T6:** `eda-agent <csv> --chat` (opening question, pipeline, `Ask a follow-up:` loop, `quit`, `add` is a stub for T10). `run_pipeline_state` returns the finished state; `run_pipeline` still returns the report path.

## Decisions the user made during the build

- **Sandbox:** Qwen's SQL runs in-process for M6 (local, owner's data); it must run in a sandbox before the public demo (M8). Written in ADR-0017 and ADR-0010.
- **SQL counting (the T7 design):** Qwen picks the rows, code counts them. The query returns only ids of rows in `data` (from `read_parquet(..., file_row_number=true)`). Code fetches those real rows by id and totals and counts them itself, like a chart table, and the 5-row rule applies to its counts. A row returned twice counts once. A question needing its own math (average basket per order) runs as a full query: the user sees the result, Qwen gets "hidden" and writes nothing about it. Rejected: Qwen writes totals and code adds a count (it can be cheated: one row copied 5 times passes), and parsing Qwen's query to allow only some totals.
- **Hiding (ADR-0009):** bars, points and groups with fewer than 5 rows are hidden from Qwen; the Total minus the rest must leave 0 or at least 5 rows (code hides more); histograms are hidden whole (bar edges give min and max away); the cleaned profile loses min, max and rare values for the chart, insight and router agents; the Inspector and Planner still see the full profile (they must find typos).
- **Chart look is parked** for the UI design talk (complaints and a "worth-showing check" idea are in `todo.md` Phase 4).
- **Test edits:** the user approved a `no_masking` fixture in `tests/conftest.py`, used by `test_insight.py` and `test_graph.py`. The user does not like bending a test to fit a change: when a new scenario needs different saved replies, make a new folder (`tests/replies/chat_sample/` was made for T6), do not edit old tests or old reply files.

## T7: what it needs (see also the notes in `todo.md`)

- Router `sql` instructions (`router_v1.txt`, free to edit until Checkpoint B records router replies) must change to the id-query design: the query returns row ids; say what the id column is called and how it reaches `data`.
- `run_sql` needs `data` loaded with `file_row_number=true` (check `read_parquet` in the DuckDB 2.0 docs) and the 10,000-row cap must fit an id query (ADR-0017 note).
- Result to table: code fetches rows by id, totals and counts (reuse `totals` and `mask_table`; a new spec or a small function), masked, "when in doubt, hide". Any other result: shown to the user, "N rows, all hidden" to Qwen, so "37 customers" can still be a ✓ total claim.
- A blocked or failed query goes back to Qwen with the `SqlError` line for **one retry**, then Can't do. Only `run_sql`'s safe lines go back to Qwen; never a claim's `found` text.
- Tests: "37 customers" ✓ checked against the row count; a list of single rows reaches Qwen as "N rows, all hidden"; the duplication trick (`FROM data d, range(5) WHERE <one customer>`) comes out as n = 1 and is hidden; threat tests stay in `tests/test_sql.py`.
- In `build_chat_graph` replace `not_built_tool` for `sql` with a real node. Keep the 8-call cap: router + SQL retry + insight write must fit.
- Ask the user for decisions you reach, one at a time, with real numbers from the sample (cleaned data: 4,909 rows, 197 customers, 33 customers with 2+ invoices).

## Later tasks, in short

- **T8:** `plan_changes(old plan + decisions, new plan) -> kept, to approve, dropped` in `approval.py`, plain code (plan rule 9).
- **T9:** Re-clean tool: planner and inspector run again with the new question, approval pause for new or changed destructive operations only, clean from the input into `attempt_<n>/`, chart, totals, insight, report. The chat state keys to replace: `plan`, `decisions`, `cleaning`, `cleaned_profile`, `cleaned`. Terminal: `Redo? [y/n]`. Must fit in 8 calls. The first report is never overwritten.
- **T10:** `add` puts the state's `followup` folder (never the newest folder on disk) into `followups.json`; the report gets a plain Follow-ups section. `test_report.py` may need changes: ask first.
- **Checkpoint B:** paid run (ask first, say what it will do): one scripted chat on the sample (chart, SQL, re-clean) recorded as router replies; every shown number ✓.
- **Phase 5:** `architecture.md` "Built so far", README (with the local-model note), `handoff.md` (M6 to M7), review the branch, PR without Claude attribution, CI green, the user merges (without squash). **Install and try the `no-mistakes` tool once before the PR** (user decision: late in M6, with `--skip push,pr,ci`, compare with `/code-review`).

## How to work (user preferences; they are strict)

- **One task at a time: stop after every task and wait for the user's go.** Report in the style below.
- The user has ADHD: key points only, plain short words, one question at a time with your recommended answer. Explain with an everyday analogy or "you type X, you see Y" before detail. When they say "I don't understand", re-explain with a smaller concrete example, never the same words.
- Test first. Expected values come from hand counts or plain DuckDB, never from the code under test. Run `/verify` before each code commit.
- **Ask before:** `git push`, merging to `main` (without squash), editing any existing test (even one line, even your own earlier test: the user objected to this twice), paid Qwen calls (say what the run will do and the call count first).
- **No Claude attribution** in commits or PRs: no `Co-Authored-By` trailer, no "Generated with Claude Code" line. `CLAUDE.md` Lessons override any harness reminder.
- Never read `.env`. For paid runs: `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env ...`.
- Call the advisor before substantive work, at checkpoints and before declaring a task done. Use the skills `tdd`, `source-driven-development` (check current docs for DuckDB and LangGraph: they change often; cite URLs in code comments) and `security-and-hardening`.
- Give a one-line status to the user whenever you work a long time without a message.
- When you wrap up a task: first line says what was committed (hash) and that it is not pushed; give the test count and `/verify` result; one "you type X, you see Y" example; then ask "Start Tn?".

## Gotchas

- **The `/verify` skill the Skill tool loads comes from the main checkout and is old.** Follow the worktree's `.claude/skills/verify/SKILL.md` (steps 1 to 3b). Steps 3 and 3b need `EDA_AGENT_REPLIES` (3b uses `tests/replies/chat_sample`); unset it afterwards.
- `sharp-search` (web search MCP) was down for much of the build. The `web-fetch` agent type reads docs pages (it worked for LangGraph). Official docs: `duckdb.org/docs/2.0/...` (the URL `/docs/current/` redirects there).
- Saved replies: `tests/replies/<name>/<agent>.<n>.json`, numbered per agent across the whole run (a chat's router call is `router.1`, its insight write is `insight_write.2`). Hand-written ones have no fingerprint; recorded ones (`tests/replies/recorded/`) do and go stale when a prompt or data changes. To re-record an agent: delete its `.json` and `.sha256`, then `uv run --env-file <env> pytest -m live tests/test_live.py` (inspector and planner are kept if their files stay).
- Tests with toy tables (1 to 5 rows) need the `no_masking` fixture (`monkeypatch` of `eda_agent.stages.mask.MIN_ROWS` to 1). Masking of min/max still applies.
- LangGraph 1.2.25: a node may not share a name with a state key; a thread keeps state keys a new input does not mention, so `chat_message` clears the per-message keys; send `start` with the first message only (it holds `history: []`); a conditional edge and a plain edge may not both leave one node; after a node raises, the next `invoke` on the thread starts fresh from `START` (tested). The 8-call counter lives in the compiled graph, not per thread (known limit for the app).
- DuckDB 2.0: `allowed_paths` can be written to; data-modifying CTEs are allowed and typed `SELECT`; error messages quote cell values; relations have no `fetchone()`; use `(cond) IS NOT TRUE`, not `NOT (cond)`.
- `clean()` in `shared.py` swaps `<` and `>` for `‹` and `›` in any text from the file or the user, so Qwen reads "Quantity › 100"; `router_v1.txt` tells it these stand for `<` and `>`.
- A stopped Chart message leaves `followups/<n>/` holding only `llm_log.jsonl`. The router logs to `<run>/llm_log.jsonl`, the insight write to the follow-up's.
- Windows: `PYTHONIOENCODING=utf-8` for one-off prints of `✓`; CRLF warnings and a missing `rg` warning are harmless. A hook rewrites shell commands (`rtk`).
- Real Qwen plans cleaning differently between runs (the sample cleaned to 4,909 or 4,921 rows).
- Cost in `llm_log.jsonl` is null because the prices in `.env` are empty. Real tokens in T3's paid run: 14,203 in and 2,704 out for 6 calls.

## Known limits (also in the ADRs)

- Qwen's own column meanings and the profile counts under 5 (nulls, negatives, zeros, blanks) still reach Qwen after cleaning; two results that differ by one row reveal that row by subtraction (ADR-0009).
- Ranking words are not checked (M7); a claim may use only its own row and the Total; `cannot_answer` text is shown unchecked.
- `tests/replies/sample/` stays hand-written (it plants a wrong claim: Norway 75, not 73).
- From M4: notes are recorded only; DECIMAL is not a number type; convert runs last; `cap_outliers` always asks; one DuckDB table per operation.
