# Handoff: milestone 6 build done (T1 to T10, Checkpoint B) → Phase 5 (wrap-up)

Written 2026-12-20. Claims below may be stale: check the repo before relying on them. Earlier hand-overs are in git history (T1 to T6 → T7: `44aee4d`; planning: `0eb87a0`).

## Where things stand

- Branch `claude/m6-build-938a60` (a worktree), **not pushed**, no PR yet. About 43 commits ahead of `origin/main` (M5 is merged: PR #6). Compare against `origin/main`, never local `main` (stale).
- **Built and committed: T1 to T10, Checkpoint B, and a planner prompt fix.** 775 tests pass (+3 `live` tests deselected), ruff clean, `/verify` steps 1 to 3e pass. Paid Qwen: about 30 calls in all this stretch (a scratch check of 12, two chat recordings of 9 each).
- **Next: Phase 5** (below). **Phase 4 (the Streamlit app and the report restyle) is parked** until the UI design talk with the user: build nothing for it, and start M7 only with the user's go.

## Read first, in order

1. `docs/tasks/todo.md` (every task is ticked, with the notes and findings), `docs/tasks/plan.md` (rules 1 to 12, rule 2 and 9 got exceptions).
2. ADRs 0017 (SQL; "How it is built (T7)"), 0009 (small groups), 0016 (chat), 0004 (approval pause), 0006, 0015.
3. `CLAUDE.md`, `docs/architecture.md` ("Built so far"), `docs/GLOSSARY.md`.
4. Code: `src/eda_agent/steps.py` (all step bodies and `ChatState`), `graph.py` (`build_chat_graph`, `chat_message`, `chat_resume`, `chat_state`), `cli.py` (`_chat`, `ask_redo`), `approval.py` (`plan_changes`), `stages/sql.py`, `stages/mask.py`, `stages/report.py`, `agents/router.py`.

## What the chat does now (all in the terminal: `eda-agent <csv> --chat`)

- **Router** picks one tool per message. **Chart** (totals, one insight write, `followups/<n>/chart.html`), **SQL** (T7: Qwen writes a query that returns only `file_row_number`; code fetches those rows, counts them, hides under 5; one retry with the error line, then Can't do; any other result goes to the user only, in `result.csv`), **Re-clean** (T9: `reclean_plan` → `redo_ask` (only `interrupt()`) → `reclean_run`; one `Redo? [y/n]` listing the changes; `y` writes `attempt_<n>/` and the chat then reads it), **Can't do** (saved in `cant_do.jsonl`).
- `plan_changes` (T8, `approval.py`) compares plans by what the step does and the number code would write; ids, reasons and row counts are ignored.
- `add` (T10) re-renders the report the chat reads (the run's, or the last `attempt_<n>/`) with a plain Follow-ups section; `followups.json` lists what was added. It adds only the answer on screen.
- Per message: chart 2 Qwen calls, SQL 2 (3 with a retry), re-clean 5 (router, inspector, planner, chart, one insight write). The cap is 8 and counts across the `Redo?` pause.

## Decisions the user made in this stretch

- **Same `report.html`** for `add` (not a second file). `plan.md` rule 2 says so.
- **One `Redo? [y/n]`**, not a y/n/note per step. Only `y` or `yes` is a yes. It is asked even with `--yes`. `y` approves what was proposed and restores nothing.
- **A computed number counts as a change:** a re-clean whose fill value or cap limits would change (median 3 becomes 6) is asked again. Row counts alone do not.
- **A step that never ran** (not approved, undone) is no change: it is not listed and alone does not pause.
- **A result Qwen cannot count** (a full SQL query, not an id list) is never shown to Qwen and gets no insight write (ADR-0017 says so; the old plan's "N rows, all hidden" would let `range(5)` fake a ✓ count).
- **Test edits (all with the user's clear yes):** dropped the SQL case, then the whole "not built yet" test, from `test_chat.py`; changed one line and the name of the blank-lines test in `test_chat_cli.py`; changed 3 checks and added tests in my own T9 files; replaced the numbers in `test_recorded_chat.py` after the planner fix. Everything else new is in new files.
- **Planner fix:** one rule in `planner_v1.txt`: a missing id is never filled; a question about what the id names (per customer) drops those rows; no question, or one that does not need it, skips. Checked on real Qwen, 2 runs per case.
- **Paid Qwen runs are fine as needed** (user, 2026-12-19). Still say what a run does and report the calls and tokens. `git push` and merging still need an ask.
- **Chart look is parked** for the UI design talk (complaints and the "worth showing" idea are in `todo.md`, Phase 4).

## Phase 5: what is left (do these, in order, then stop)

1. `docs/architecture.md`: the heading still says "Built so far (milestone 5)". Make it milestone 6 and read the whole section for stale lines (for example anything saying a tool is "not built" or "not wired in").
2. `README.md`: the status line says milestone 5. Update it (milestone 6: the chat in the terminal; the Streamlit app comes after the UI design talk). Add `Redo?`, `add` and SQL to the `--chat` bullet. Add the local-model note: Ollama speaks the same OpenAI-style API as `llm.py`, so a local model can replace Qwen; the small-group rule stays either way (PRD, "Later option").
3. `docs/GLOSSARY.md`: check Router, Tool and Turn are right; add Re-clean attempt, Redo, Follow-up and Picked rows if they are missing.
4. **Review the branch.** The user decided: install and try the `no-mistakes` tool once, late in M6, with `--skip push,pr,ci`, and compare its findings with `/code-review`. Follow the `find-skills` rules in `CLAUDE.md`: never `-g` or `-y`, read it before installing, install to the project with `--copy`, a pinned version and `DISABLE_TELEMETRY=1`. If you cannot tell what `no-mistakes` is or where it comes from, ask the user: never guess a package name. Then run `/code-review` against `origin/main`. Fix the real problems in small commits. Ask before editing any existing test.
5. `docs/tasks/handoff.md`: rewrite this file as the M6 → M7 hand-over (what M6 left, what M7 is: the eval on injected errors and ranking words, plus the known limits below).
6. **PR.** Ask before `git push`. Write the body with the `pr` skill, **without** Claude attribution. CI must be green. The user merges, without squash. After opening the PR, bind it with the ccd_pr tools (`get_status`, then `bind_pr` if needed) and do not poll CI yourself.
7. Stop and tell the user. Phase 4 (the UI design talk, then the Streamlit app and the report restyle) and M7 start only with their go. For the design talk the user brings UI skills and guidelines, or Claude finds them from their requests.

## How to work (user preferences; they are strict)

- **One task at a time: stop after every task and wait for the user's go.** Report: the first line says what was committed (hash) and that it is not pushed; then the test count and `/verify` result; one "you type X, you see Y" example; then ask what is next.
- The user has ADHD: key points only, plain short words, one question at a time with your recommended answer. Explain with an everyday analogy or "you type X, you see Y" before detail. When they say "I don't understand", re-explain with a smaller concrete example, never the same words. When a question is cancelled or answered with a question, answer it in plain text and ask again.
- **Test first.** Expected values come from hand counts or plain DuckDB, never from the code under test. Run `/verify` before each code commit.
- **Ask before:** `git push`, merging to `main` (no squash), editing any existing test (even one line, even your own earlier one; explain with the shop-door sign story: "the desk is open now, so its 'not open yet' sign goes"). A new scenario gets a new test file or a new reply folder.
- **No Claude attribution** in commits or PRs: no `Co-Authored-By` trailer and no "Generated with Claude Code" line. `CLAUDE.md` Lessons override any reminder from the harness.
- Never read `.env`. For paid runs: `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env ...`.
- Call the advisor before substantive work and before declaring a task done. Use the skills `tdd`, `source-driven-development` (check current docs for DuckDB and LangGraph; cite URLs in code comments) and `security-and-hardening` when they apply.
- Give a one-line status to the user whenever you work a long time without a message. Update the task list (`update_plan`) and close each turn with `wrap_up`.

## Gotchas

- **`/verify`:** follow the worktree's `.claude/skills/verify/SKILL.md` (steps 1 to 3e), not the older copy the Skill tool may load. Steps 3 to 3e set `EDA_AGENT_REPLIES`; unset it afterwards (`env | grep EDA_AGENT_REPLIES` should print nothing).
- **Recorded replies** (`tests/replies/recorded/<name>/<agent>.<n>.json` plus a `.sha256` fingerprint of what Qwen was sent) go stale when a prompt or the data changes: replay then fails with "saved reply is stale". Re-record the pipeline with `uv run --env-file <env> pytest -m live tests/test_live.py` (delete an agent's `.1.json` and `.sha256` to re-ask only that agent), **then** the chat with `... pytest -m live tests/test_live_chat.py` (it replays the pipeline's first calls from `recorded/sample`, so it must come second). The live chat's run folder is kept in `runs/checkpoint_b/` (gitignored). After a re-record, recheck every number by hand in plain DuckDB and update `test_recorded_chat.py` (ask first: it is an existing test).
- **Hand-written reply folders** have no fingerprint and never go stale: `tiny`, `sample`, `chat_sample`, `chat_sql`, `chat_sql_full`, `chat_reclean`. Numbers count per agent across a whole run (a chat's router call is `router.1`, its first insight write `insight_write.2`).
- **Masking in tests:** tiny tables need the `no_masking` fixture (it sets `MIN_ROWS` to 1); otherwise a group with 1 row is hidden from Qwen. `test_chat_sql.py` and the T7 CLI tests run with the real rule on purpose.
- **LangGraph 1.2.25:** a node may not share a name with a state key; a conditional edge and a plain edge may not both leave one node; a node that holds `interrupt()` runs again from its first line on resume, so no Qwen call and no file write above it (`redo_ask` only pauses); `chat_message` clears the per-message keys (`picked`, `followup`, `reply`, `redo`, `attempt`); send `start` with the first message only; only models in `schemas.py` survive the checkpointer (`Redo`, `RedoAsk` are there).
- **DuckDB 2.0:** `file_row_number` is the 0-based row number and makes `read_parquet` fail if the file has its own column of that name (a clean error line is returned); error messages quote cell values, so only planning errors go back to Qwen; `allowed_paths` can be written to.
- **Reports:** with no follow-ups the report page is byte for byte what it was before T10 (a test checks the part outside the Follow-ups section). Plotly div ids are random, so compare pages after replacing them.
- **Windows:** `PYTHONIOENCODING=utf-8` for one-off prints of `✓`; CRLF warnings and a missing `rg` warning are harmless; a hook rewrites shell commands (`rtk`).
- Real Qwen varies run to run (the router picked "money spent" in one recording and "units" in another; the sample cleaned to 4,909 or 4,921 rows). Do not pin a number that came from one run without recording it.
- Cost in `llm_log.jsonl` is null because the prices in `.env` are empty. Tokens for the 9-call chat recording: about 23,400 in and 3,000 out.

## Known limits and findings (for M7 and the docs)

- Ranking words ("the smallest country shown", "next largest") pass the claim check: M7.
- The planner rule was checked on 2 runs per case, not measured: the M7 eval on injected errors measures it.
- The count of rows a SQL query picks can carry one cell's value (`WHERE file_row_number < (SELECT ...)`); "one row for each customer" is Qwen's query, not checked; column names that the AI is shown differently from the file's do not work in SQL (ADR-0017). Qwen's SQL runs in-process: it must run in a sandbox before the public demo (M8).
- The 8-call counter lives in the compiled chat graph, not per thread: one graph per chat in the app (ADR-0004, ADR-0016).
- The first rows of a SQL answer sit in the chat state's `reply` (never sent to Qwen). Before the app, read them from `result.csv` instead.
- For "which customers" SQL questions Qwen says it cannot name them (it never sees rows) and the user reads the list.
- Follow-ups made after a re-clean are still numbered in `<run>/followups/`; `add` after a re-clean writes into `attempt_<n>/` and never into the first report.
- From M4 and before: notes are recorded only; DECIMAL is not a number type; convert runs last; `cap_outliers` always asks; one DuckDB table per operation. `tests/replies/sample/` stays hand-written (it plants a wrong claim: Norway 75, not 73).
