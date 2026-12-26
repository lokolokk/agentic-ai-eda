# Handoff: milestone 7, the improvement step

Updated 2026-12-26, after planning A and B. Everything below "What M6 left" is older: check it against the repo.

## Where things stand

- M1 to M6, the app and the new look are merged (PR #9, `7ca6591`).
- M7 is on the local branch `m7-eval`, **not pushed, no PR**. Way back: tags `before-eval` and `before-full-run`.
- Two eval runs are done and reviewed: [first run](../../eval/results/first-run.md), [full run](../../eval/results/full-run.md). Choices made on the way: [m7-decisions.md](m7-decisions.md).
- Full-run result in one line: the approval step prevents most damage (good cells broken 1.91% → 0.22%), but our system does **not yet** beat simple rules on finding mistakes (71.8% with the careful manager, 77.6% with yes to all, rules 76.9%), nor free code on damage. Both PRD goals: not met.
- Qwen calls: 39 of the agreed 60 are used, counted in `runs/eval-full/calls.jsonl`. `runs/` is not in git and lives only in this worktree: never delete it.

## The improvement step is done (T44 to T50, 2026-12-26)

Results: [improvement-run.md](../../eval/results/improvement-run.md). Plan: [plan.md, "Improvement step"](plan.md#improvement-step-a-and-b-planned-2026-12-26). Choices: [m7-decisions.md](m7-decisions.md), rows 148 to 155.

- **Result in one line:** with the careful manager and A, our system finds 76.3% of the mistakes on new messy tables (old: 66.5%, simple rules: 77.1%) and breaks 0.06% of good cells (rules: 3.24%). B changed no score. PRD goal 1: still not met, by 0.8 point.
- **Known cost of A:** in 2 of 6 county tables the AI emptied real returns (29 cells).
- **The user stopped the evaluation here (2026-12-26):** this is a resume project, and more eval adds little for a reader. Next: finish M7 (review of B, README, pull request), then M8, the public demo.
- **Idea kept for later, not planned:** code flags values more than twice a column's 99% mark, the AI judges, a person approves. Free test on rounds 11 to 13: 92% of the planted extremes caught, about 300 real cells flagged, almost all in county sales. It misses wrong values that are not far out, too-low values, and columns with more than 1% wrong. A real test needs a new table and mistakes other than times 10.
- Commits: old = `fdf3a23` (tag `before-ab`), a = `6242131` (`after-a`), ab = `f6e1832` (`after-ab`). The tags are local.
- DeepSeek: 119 of 130 calls and 342,701 of 500,000 tokens used, in `runs/eval-deepseek/`. More calls need a new yes.
- The user's permission in advance (2026-12-26) covered T47 to T50 only. A push, another existing test, or new calls need a yes.
- **App check by eye (2026-12-26, real Qwen, 12 calls, messy weather table round 14):** upload, cards, results, chat and report work, and A and B show as intended. Good demo story: as uploaded, rain looks windiest (3.98, snow 2.80); after cleaning the app says snow (4.31), as in the clean table (4.41). Two problems when cleaning again from the chat were found and fixed (`e52d201`), then checked again in the app: the same request now gives 1 card instead of 8, and the first question keeps its answer. After it, the averages almost match the clean table (rain 3.68, really 3.67).
- **Known and left, all in the re-clean:** if the user said no to a fix and then asks for exactly that fix in the chat, the old no wins silently ("nothing was redone"); a request that starts like a question ("can you empty ...") still replaces the main question; the re-cleaned report does not show what the user typed, only the chat does.
- Session B (build) is `local_7bc1bf0b-f3ad-4c96-b7e2-12851c0891c0`, session C (review) `local_88c625fa-0d6d-4027-9460-bfb8a460814d`; both idle, nothing left to do.
- Two test runs at the same time make the Docker box tests fail falsely (the stop hook runs `pytest -x` too): look for a running `pytest` first.

Agreed with the user in chat on 2026-12-26:

- **A** (the AI can empty one wrong cell) and **B** (code always fixes spaces and only-spaces cells). **C** (show our AI some rows) waits for the results.
- Every AI answer in the eval comes from `deepseek-v4.1-flash-1017`, at full size. The user turned down a smaller version. The free quota of `qwen4-max` had about 164,000 tokens left; the DeepSeek one has 1,000,000 and **ends on 2027-01-17**.
- Never change the model and the harness in one comparison. The write-up gets a section "Is our harness the limit?".
- The user chose a new planning session because the old chat had grown to 366,000 tokens, and every wake by a build or review session reads the whole chat again.
- 111 calls planned (the user saw 108; a trial of 3 was added while planning), limit 130 calls and 500,000 tokens. Ask before the first call.

## How we work in M7 (agreed with the user)

- **Sessions:** the table is in the plan, ["Sessions"](plan.md#sessions). Session A (planning, Opus) starts session B (one new build session, Sonnet), which runs its own `/code-review low`, and later one fresh session C (Sonnet) for the single medium review before T47. Both stay linked. All share this worktree, one writer at a time. Do not message the old build session (`local_103b0d54-...`): it is linked to an old planning session.
- **Why so:** the planning chat stays free of code, usage limits matter to the user, and each linked session wakes the one that started it, which then reads its whole chat again. So give session B a complete brief, let it finish a task in one turn, and start nothing that A does not need back. The full "link or detach" rule is in `CLAUDE.md` on the branch `prompt-cleanup`, not yet here.
- Put in every brief for B: the task in `todo.md` and its plan section, never edit an existing test without the user's yes, no Claude attribution in commits, no push, no model calls, never delete `runs/`.
- Starting a session from an automated turn is refused: put up a card and ask the user for one click.
- When you message B, pass `notify_when_idle: true`, then read its result with `list_events`. Check the commit yourself before you tell the user it is done.
- **Talk first.** Discuss each new step, one question at a time with a recommended answer, and give choices as a plain-text table (A, B, C), not a pop-up: the user often reads on another device and rejected the pop-up.
- **Explain** with real examples from the project's own files and runs, in short plain words. The user is a data science major with ADHD and asks "why" before agreeing; answer that, then ask again.
- **Check before you believe:** recount scores with a script that shares no code with `eval/score.py`. The ones used so far are in `runs/m7-recount/` (not in git; they read `runs/eval-full`, so change `R` at the top for the DeepSeek folders) (`recount_full.py <rules|yes|careful|code>`, with `SEEDS="seed-11 ..."`; `detail.py`).
- Be honest about results, limits and changed opinions. A wrong explanation in the first write-up of the full run was caught only by looking at what the Inspector really said.
- Real model runs: say the number of calls first, stay within the agreed limit, report calls and tokens. Command: `uv run --env-file ../../../.env python -m eval.full run` from this folder's top. For DeepSeek, set `QWEN_MODEL` in the terminal first, check it with `... python -m eval.full model`, and add `--version old|a|ab` to `run` and `summary` (without it the command plays Qwen's replies in `runs/eval-full`). Set the variable, check the name and run in one command: a version's first run has no `model.txt` yet, so a wrong model would not be refused. Never read `.env`. The box needs Docker running; other containers belong to the user.

## Not done in M7 (stopped by the user on 2026-12-26)

- A small separate test for missing values and wrong types.
- The real-mess test: hospital's mistakes are planted too, so choose another table; beers is not checked.
- The question test (InfiAgent-DABench) and ranking words ("most", "smallest").
- Comparing models (same pipeline, another Qwen model): came up on 2026-12-25, not decided.
- Not answered: the `Quantity` fix that varies from run to run.
- Before the PR: `/code-review medium` on what changed after the tag `after-a` (improvement B), then the user's yes to push. Still unticked from the app: Checkpoint D and the click-through in T29.

## The app: notes

Look and behavior: `design.md`, ADR-0020, `plan.md` Phase 6. Streamlit selectors that depend on 1.68's page structure are listed in `plan.md`, T22 trial results.

### Stitch access

- The user said (2026-12-23): use the Stitch MCP and skills freely, "you are in control". Told the user: the CLI is enough, so no MCP server added and no skills installed (read them with `gh api repos/google-labs-code/stitch-skills/...` when useful). App code changes still wait for their go.
- CLI: `@google/stitch@0.14.2` (npm, Google's maintainers, Apache-2.0), installed with `--ignore-scripts` in a throwaway folder; reinstall if gone. Set `DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`.
- Project "Agentic EDA Dashboard", ID `5813847476077138565`; screen file `screens/run-results/RunResults.html` (`stitch get file <path> --project <id> --out <file>`).
- Auth: the user's API key, typed by the user (never in chat, never read by us), for example through a small `.ps1` with `Read-Host -AsSecureString` run in a terminal tab. **No key is saved now.** If saved later with `stitch login --api-key`, remove it after (`stitch logout`).
- Do **not** use `stitch login` (OAuth): it asks for the `cloud-platform` scope, the whole Google Cloud account.
- Only the public sample data goes to Google.
- On Windows the CLI can exit non-zero after a good reply: trust `"success": true` in its output, not the exit code. New screens: `stitch create message "<brief>" --project <id> --wait --json`.
- First draft of the prompt for Upload and Approve (done, a longer one was used): "Using the same design system and layout style as the Run Results screen, design two more screens. A, Upload: drag-and-drop CSV, 'Use the sample file', optional question box, preview of the first 10 rows, primary 'Run'. B, Approve: 8-step progress with Approve waiting; 2 proposed fixes each with severity, short reason, rows or cells changed, Yes / No with nothing selected, optional note; one 'Approve fixes' button; make clear nothing changes without a yes."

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
