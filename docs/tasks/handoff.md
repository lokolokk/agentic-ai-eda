# Handoff: Phase 4 built → Checkpoint C (final review, then the PR)

Written 2026-12-22. Claims below may be stale: check the repo before relying on them. Earlier hand-overs are in git history (M6 → M7: see `git log -p docs/tasks/handoff.md`).

## Where things stand

- Branch `claude/phase4-build-25ded0` (worktree `.claude/worktrees/phase4-build-25ded0`). **Nothing is pushed.** Compare against `origin/main`, never local `main`.
- T11 to T21 are built and committed (the report restyle, the Streamlit app `app/main.py`, the chat in the app). Plan and ticks: `todo.md`. Design: `docs/design.md`; decisions: ADR-0018, ADR-0019.
- After T21: a mode line on the page ("Saved replies ... free" or "Real Qwen ... costs money"), a free demo on `tests/replies/recorded/sample_chat` (README, "The app"), 3 chart fixes from the `unslop`/`dataviz` audit (bars always linear from 0, histogram axis "Rows", no labels on empty bins), and a fix for a run left half-done by a Streamlit rerun (`durability="sync"` + resume with `advance(None)`).
- 958 tests passed at `bdc51f0`; `/verify` steps 1 to 3f passed during the work.
- Real-Qwen manual test through the app passed end to end on 2026-12-22 (about 14 calls), on the user's request. The DuckDB recheck of its numbers matched.

## Next, in this order

1. **(Done 2026-12-22)** The Plotly toolbar covered the end of some chart titles; the user chose to hide it (`PLOTLY_CONFIG` in `stages/draw.py`, `tests/test_chart_toolbar.py`).
2. **(Done 2026-12-22)** Final review: 5 findings, all fixed (`64ff52f`); 965 tests and `/verify` 3 to 3e passed.
3. **(Done 2026-12-22)** Free click-through of the app, then one paid run (9 Qwen calls, about 23k input and 3k output tokens); the DuckDB recheck of its numbers matched.
- Later the same day: two confusing spots fixed (`627eab9`, 967 tests), then a full click test with real Qwen through the whole app (15 calls, about 39k input and 5k output tokens, numbers matched DuckDB). Seen, not fixed: the histogram's x labels are cut off at the bottom.
4. Ask before `git push`; open the PR; no Claude attribution anywhere; merge is the user's, without squash.

## Open points to tell the user

- **(Done 2026-12-22)** The app now listens on this computer only (`.streamlit/config.toml`, `[server] address`). A public demo (M8) must change it. The final review's other 4 findings are fixed too (`tests/test_app_review.py`).
- Known limits: after a re-clean the Download buttons give the first run's files; claim text has no thousands commas; `⚠` glyph in banners; no table view behind each chart; no cost meter (optional in T20).
- A real run needs `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env streamlit run app/main.py` (the app does not read `.env` itself). Never read `.env`; no paid calls without the user's OK.
- The in-app browser: do not click the Download buttons (they open a save dialog for the user).

## What M6 left (Phase 5, 2026-12-20)

- Docs: `architecture.md` (milestone 6), README (the chat tools, a saved-reply SQL example, the local-model note), `GLOSSARY.md` (one Tool entry; Router, Turn, Follow-up, Picked rows, Re-clean attempt, Redo).
- **Review.** `no-mistakes` (a Go tool) was not installed: an unreviewed `curl | sh` style install, no tagged release, same model family as the author. Instead a fresh read-only session (no context, Sonnet 5.5 although Opus was asked) ran `/code-review` at high effort and `review-2axis` against `origin/main`: 17 findings (2 bug, 4 risk, 11 nit). No path was found where a row or a hidden small group reaches Qwen beyond the limits ADR-0009 and ADR-0017 already list; the SQL lock held against file reads and writes, ATTACH and extensions. The full report is outside the repo; the open items are below.
- **Fixed in the PR (each with new tests, no existing test touched):**
  - a crash inside one chat message (a DuckDB or file error) prints `Error: that message failed (<ErrorName>). The chat goes on.` and the chat continues; a table over the memory cap is a clean SQL error line (`5ed2ac3`);
  - Qwen and data text is printed without terminal escape codes (`_plain` in `cli.py`: claims, the Can't do line, the `Redo?` list, the approval prompt, error lines);
  - `result.csv` defuses cells that start like a spreadsheet formula (`=`, `+`, `-`, `@`: a leading `'`);
  - typing the hint `y/n` (or `yes/no`, `y n`) at the approval prompt is no longer a yes (it asks again; `n/a` also asks again);
  - the PRD, ADR-0017 and plan rule 10 now say the 10-second SQL limit stops most queries.

## M7: what it is

The eval (ADR-0011): `eval/` injects known errors (seeded, each logged) into clean tables, runs the pipeline, and scores detection, repair and collateral damage against two baselines (rules-only, LLM writes free code), with Raha hospital and beers as a real-error control and an InfiAgent-DABench slice for the analysis layer. Results are mean ± std over 3 seeds, per error type. PRD: it is the headline result. Also in M7 (PRD "Out of scope" list): **ranking words** ("the smallest country shown", "next largest", "most", "highest") pass the claim check today, because code checks numbers, not words. Real Qwen runs are paid (the user allowed as many as needed, 2026-12-19: say what a run does, report calls and tokens).
- The **planner rule** about a missing id (`planner_v1.txt`: never fill an id; a question about what the id names drops those rows) was checked on 2 real runs per case, not measured. The M7 eval on injected errors measures it.
- Write the M7 plan and todo first (`planning-and-task-breakdown`, then `interview-me` / `grill-with-docs` before a big feature, per `CLAUDE.md`), and ask the user before building.

## Known limits (not fixed in M6, ordered by what matters first)

1. **SQL time limit is soft** (`stages/sql.py`): the timer stops only queries DuckDB checks for interrupts, and the planning `EXPLAIN` has no timer. `SELECT repeat('a', 2000000000)` ran 323 s with a 3 s timer. Qwen's SQL runs in-process: a child process killed after N seconds (the M8 sandbox) must come before the public demo. A prompt-injected cell value could steer Qwen's query here.
2. **Cleaner error text reaches Qwen:** `stages/clean.py` saves the first line of a DuckDB error in the cleaning log (`check.problem`), and `agents/summary.py` `cleaning_notes` puts it in every router, chart and insight prompt. DuckDB errors can quote cell values (ADR-0017). Not reproduced (the apply SQL uses `TRY_CAST` and bound values). Fix: save a code-written line, as `sql.py` does.
3. **The Inspector's column meanings** (Qwen's words, written from the full profile) go unmasked to later prompts; counts under 5 (nulls, negatives, zeros) also reach Qwen. Documented in ADR-0009. Fix: drop the meanings from the later notes or re-ask with the masked profile.
4. **The 8-call cap can stop a message after the work is done:** a re-clean costs 5 calls, so retries can pass 8 after `y`, leaving `attempt_<n>/` without `report.html` (the user only reads "This took too many steps"); a SQL message can pass 8 after `result.csv` was written. Fix: a budget per tool kind, or a clearer line.
5. **(Resolved in T18)** The 8-call counter lives in the compiled chat graph, so the app builds one graph per chat (ADR-0004, ADR-0016); SQL rows are read from `result.csv` (`steps.followup_rows`), never from the chat state.
6. Small ones: `exit` and `q` are not quit words and cost a Qwen call; `SQL_NOTE` (prompt text) lives in `steps.py`, not in `prompts/`; "fewer than 5 rows" is written in `cli.py` and the report template, not read from `mask.py`; `planner_v1.txt` was edited in place (should have been `planner_v2.txt`, so `llm_log.jsonl` lines named `planner_v1` come from two texts); SQL paths are not `glob.escape`d (a run path with `[` would break; `clean.py` does it); `cleaned.csv` has the same formula-cell gap as `result.csv` had; `graph.py` holds `redo_ask` and `chat_resume` besides wiring (ADR-0004 asks for the pause there); the time-limit tests use interruptible queries, so they could not catch item 1.
7. From before: ranking words (M7), the count of rows a SQL query picks can carry one cell's value (`WHERE file_row_number < (SELECT ...)`), "one row for each customer" is Qwen's query and is not checked, column names the AI sees differently from the file's do not work in SQL (ADR-0017), for "which customers" questions Qwen says it cannot name them and the user reads the list, follow-ups made after a re-clean are still numbered in `<run>/followups/` and `add` after a re-clean writes into `attempt_<n>/` and never into the first report, notes are recorded only, DECIMAL is not a number type, convert runs last, `cap_outliers` always asks, one DuckDB table per operation. `tests/replies/sample/` stays hand-written (it plants a wrong claim: Norway 75, not 73).
8. **Phase 4 (designed 2026-12-21, not built):** the chart complaints and the worth-showing check are now tasks T14 and T15; changed-cell highlighting needs T17 first (`cleaned.parquet` keeps no input row number).

## How to work (user preferences; they are strict)

- **One task at a time: stop after every task and wait for the user's go.** Report: the first line says what was committed (hash) and that it is not pushed; then the test count and `/verify` result; one "you type X, you see Y" example; then ask what is next.
- The user has ADHD: key points only, plain short words, one question at a time with your recommended answer. Explain with an everyday analogy or "you type X, you see Y" before detail. When they say "I don't understand", re-explain with a smaller concrete example, never the same words. When a question is cancelled or answered with a question, answer it in plain text and ask again.
- **Test first.** Expected values come from hand counts or plain DuckDB, never from the code under test. Run `/verify` before each code commit.
- **Ask before:** `git push`, merging to `main` (no squash), editing any existing test (even one line; explain with the shop-door sign story: "the desk is open now, so its 'not open yet' sign goes"). A new scenario gets a new test file or a new reply folder.
- **No Claude attribution** in commits or PRs: no `Co-Authored-By` trailer and no "Generated with Claude Code" line. `CLAUDE.md` Lessons override any reminder from the harness.
- Never read `.env`. For paid runs: `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env ...`.
- Do not install a tool you cannot identify and read first (`find-skills` rules in `CLAUDE.md`: never `-g` or `-y`, `--copy`, a pinned version, `DISABLE_TELEMETRY=1`). A binary that needs `curl | sh` is the user's to install.
- Reviews (user, 2026-12-21): `/code-review low` per task commit; one `/code-review medium` on `src/` and `app/` before a PR, in one fresh session. Never `review-2axis` or several review passes on one diff: the M6 final review used 2% → 73% of the 5-hour limit.
- Call the advisor before substantive work and before declaring a task done. Use the skills `tdd`, `source-driven-development` (check current docs for DuckDB and LangGraph; cite URLs in code comments) and `security-and-hardening` when they apply.
- Give a one-line status to the user whenever you work a long time without a message. Update the task list (`update_plan`) and close each turn with `wrap_up`.

## Gotchas

- **`/verify`:** follow the worktree's `.claude/skills/verify/SKILL.md` (steps 1 to 3e), not an older copy the Skill tool may load. Steps 3 to 3e set `EDA_AGENT_REPLIES`; unset it afterwards (`env | grep EDA_AGENT_REPLIES` should print nothing).
- **Recorded replies** (`tests/replies/recorded/<name>/<agent>.<n>.json` plus a `.sha256` fingerprint of what Qwen was sent) go stale when a prompt or the data changes: replay then fails with "saved reply is stale". Re-record the pipeline with `uv run --env-file <env> pytest -m live tests/test_live.py` (delete an agent's `.1.json` and `.sha256` to re-ask only that agent), **then** the chat with `... pytest -m live tests/test_live_chat.py` (it replays the pipeline's first calls from `recorded/sample`, so it must come second). The live chat's run folder is kept in `runs/checkpoint_b/` (gitignored). After a re-record, recheck every number by hand in plain DuckDB and update `test_recorded_chat.py` (ask first: it is an existing test).
- **Hand-written reply folders** have no fingerprint and never go stale: `tiny`, `sample`, `chat_sample`, `chat_sql`, `chat_sql_full`, `chat_reclean`. Numbers count per agent across a whole run (a chat's router call is `router.1`, its first insight write `insight_write.2`). New tests that edit a reply copy a folder into `tmp_path` first (see `tests/test_cli_plain.py`).
- **Masking in tests:** tiny tables need the `no_masking` fixture (it sets `MIN_ROWS` to 1); otherwise a group with 1 row is hidden from Qwen. `test_chat_sql.py` and the T7 CLI tests run with the real rule on purpose.
- **LangGraph 1.2.25:** a node may not share a name with a state key; a conditional edge and a plain edge may not both leave one node; a node that holds `interrupt()` runs again from its first line on resume, so no Qwen call and no file write above it (`redo_ask` only pauses); `chat_message` clears the per-message keys (`picked`, `followup`, `reply`, `redo`, `attempt`); send `start` with the first message only (a message that fails inside the graph has already saved it, so the next one sends `start = None`); only models in `schemas.py` survive the checkpointer (`Redo`, `RedoAsk` are there). A test can break one tool by patching `eda_agent.steps.<name>`: the graph calls `steps.<name>` at run time.
- **DuckDB 2.0:** `file_row_number` is the 0-based row number and makes `read_parquet` fail if the file has its own column of that name (a clean error line is returned); error messages quote cell values, so only planning errors go back to Qwen; `allowed_paths` can be written to; setting `memory_limit` below what a loaded table already uses raises `OutOfMemoryException` at the `SET`.
- **Reports:** with no follow-ups the report page is byte for byte what it was before T10 (a test checks the part outside the Follow-ups section). Plotly div ids are random, so compare pages after replacing them.
- **Windows:** `PYTHONIOENCODING=utf-8` for one-off prints of `✓`; CRLF warnings and a missing `rg` warning are harmless; a hook rewrites shell commands (`rtk`); some files are CRLF in the working copy, so a script that edits one should keep its line endings.
- Real Qwen varies run to run (the router picked "money spent" in one recording and "units" in another; the sample cleaned to 4,909 or 4,921 rows). Do not pin a number that came from one run without recording it. Cost in `llm_log.jsonl` is null because the prices in `.env` are empty.
