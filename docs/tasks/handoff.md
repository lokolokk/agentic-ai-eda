# Handoff: building the new look (Phase 6), starting with the trial T22

Written 2026-12-23. Claims below may be stale: check the repo before relying on them. Earlier hand-overs are in git history (`git log -p docs/tasks/handoff.md`).

## Where things stand

- M6 merged (PR #7). Phase 4, the Streamlit app, merged (PR #8, `785e562`, CI green on `main`).
- Everything since is on local branches, **not pushed, no PR**: `claude/before-m7-list` (fixes from the user's play-testing, 977 tests at `2102213`), then `claude/ui-redesign-9911b7` on top of it (designs and plan, docs only). Keep building on that work.
- Before a PR: `/verify` steps 3 to 3e were not rerun after the counts-table change, and no `/code-review` has run on these branches (one `/code-review medium` on `src/` and `app/`).

## Now: Phase 6, the new look

- **Read first:** `plan.md` "Phase 6" (rules 20 to 27, the 5 design changes, what will differ from the pictures, tests that may change) and `todo.md` T22 to T29.
- **Target:** `docs/design-stitch/`: `upload.html`, `approve.html`, `run-results.html` (made by Stitch, then edited by us with the user's changes; Stitch's own copies are older), `design-system.md`, `tailwind.config.js` (Stitch's own). The user likes the look and approved all three.
- **To view them:** the HTML loads `../../tailwind.config.js`, Tailwind and Google fonts from the web. Serve a scratch copy laid out as `x/tailwind.config.js` + `x/screens/<name>/<file>.html` with `python -m http.server` on 127.0.0.1 and open it in the built-in browser at 1440 wide. A `file://` page has no network.
- **Permission:** the user said "no coding without my permission". On 2026-12-23 they then asked for the code work to start in a fresh Sonnet session. That covers **T22 only**. Stop after it, and after every later task, and wait for their go.
- **Told the user:** "Send answers" always works and says "Answer every fix first." if pressed early (the picture greys it out); the chat may scroll with the page (T22 decides); about 85% of the look is possible in Streamlit (an estimate).
- **Ask before:** downloading the three fonts (T23: name, source, license, size), renaming the button in 8 test files (T25), the chart colors in `test_draw_look.py` (T26).
- **Design skills:** `frontend-design` and `unslop` already checked the pictures; do not redesign while building. `dataviz` for charts and colors, `unslop` again in T29. Not Impeccable (`THIRD_PARTY.md`).

Streamlit 1.68 facts read in the docs on 2026-12-23 (check again before use, and cite the URL in code):

- `st.container(key="x")` gives the CSS class `st-key-x`. No sticky option in `st.container` or `st.columns`: only our own CSS could do it.
- `st.columns` stacks at 640 px or narrower. `st.html` accepts a `pathlib.Path` to a `.css` file and wraps it in style tags; a style-only body takes no space.
- `[theme]` in `config.toml` has `font`, `headingFont`, `codeFont`, `[[theme.fontFaces]]`, `baseRadius`, `buttonRadius`, `borderColor`, `secondaryBackgroundColor`. Own font files: `[server] enableStaticServing = true`, files in `static/` next to the app script, url `app/static/<file>`.
- Inside `st.form`, clicks reach the code only on submit, so no live "0 of 2 answered".

### Stitch access

- The user said (2026-12-23): use the Stitch MCP and skills freely, "you are in control". Told the user: the CLI is enough, so no MCP server added and no skills installed (read them with `gh api repos/google-labs-code/stitch-skills/...` when useful). App code changes still wait for their go.
- CLI: `@google/stitch@0.14.2` (npm, Google's maintainers, Apache-2.0), installed with `--ignore-scripts` in a throwaway folder; reinstall if gone. Set `DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`.
- Project "Agentic EDA Dashboard", ID `5813847476077138565`; screen file `screens/run-results/RunResults.html` (`stitch get file <path> --project <id> --out <file>`).
- Auth: the user's API key, typed by the user (never in chat, never read by us), for example through a small `.ps1` with `Read-Host -AsSecureString` run in a terminal tab. **No key is saved now.** If saved later with `stitch login --api-key`, remove it after (`stitch logout`).
- Do **not** use `stitch login` (OAuth): it asks for the `cloud-platform` scope, the whole Google Cloud account.
- Only the public sample data goes to Google.
- On Windows the CLI can exit non-zero after a good reply: trust `"success": true` in its output, not the exit code. New screens: `stitch create message "<brief>" --project <id> --wait --json`.
- First draft of the prompt for Upload and Approve (done, a longer one was used): "Using the same design system and layout style as the Run Results screen, design two more screens. A, Upload: drag-and-drop CSV, 'Use the sample file', optional question box, preview of the first 10 rows, primary 'Run'. B, Approve: 8-step progress with Approve waiting; 2 proposed fixes each with severity, short reason, rows or cells changed, Yes / No with nothing selected, optional note; one 'Approve fixes' button; make clear nothing changes without a yes."

## Next

1. T22, the trial, on a scratch page outside the repo. Then stop and show the user.
2. T23 to T29, one at a time, each on the user's go. Checkpoint D after T25.
3. Push and PR when the user says so.
4. M7 (below), then M8.

## Open points

- Runs are free for the user: Alibaba free quota with stop-on-exhaust (2026-12-23). The cost meter is dropped. The app still prints "costs money"; left on purpose.
- Proposed, not answered: add to the M7 list that which `Quantity` fix gets proposed varies run to run (3 of 8 real runs). M7 measures it; a likely fix is code deciding which issues are always shown.
- Seen, not fixed: histogram x labels cut off; no thousands commas in claim text.
- Run the app: `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env streamlit run app/main.py`. It listens on localhost only. Do not click its Download buttons in the in-app browser.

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

The eval (ADR-0011): `eval/` injects known errors (seeded, each logged) into clean tables, runs the pipeline, and scores detection, repair and collateral damage against two baselines (rules-only, LLM writes free code), with Raha hospital and beers as a real-error control and an InfiAgent-DABench slice for the analysis layer. Results are mean ± std over 3 seeds, per error type. PRD: it is the headline result. Also in M7 (PRD "Out of scope" list): **ranking words** ("the smallest country shown", "next largest", "most", "highest") pass the claim check today, because code checks numbers, not words. Real Qwen runs use the user's free quota; still say what a run does and report calls and tokens.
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

## M8: what it is

From the PRD and `architecture.md`: the public demo (limits in `app/demo.py`: row cap, call caps, sample data only), the sandbox for Qwen's SQL (known limit 1 must be closed first) and the standalone replay script. The demo must change `[server] address`.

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
