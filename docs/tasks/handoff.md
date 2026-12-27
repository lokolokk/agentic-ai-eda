# Handoff: milestone 8, presenting the project

Updated 2026-12-27, end of the first planning session. This is still a **planning talk with the user**: no code, no push, nothing public. The next session continues at "Continue here".

## Continue here

**T51 to T55 are built (2026-12-27), on `m8-readme-video`, not pushed. Next: Checkpoint K, the user watches and listens to `runs/video/agentic-eda-demo.mp4`.** Then T56 to T58 in [todo.md](todo.md), each needing the user's yes.

- **The video:** 48.6 seconds, 2.0 MB, 1920x1080, longest quiet part 2.96 s. Asked by the user after watching: shorter quiet parts, a line on rain 3.68 over chart 1, and evidence before the follow-up, now a dot chart with "10 planted mistakes" ([dot-chart.py.txt](../video/dot-chart.py.txt)). Earlier versions: `runs/video/agentic-eda-demo-v2.mp4` (no evidence) and `-v3.mp4` (the app's chart 3). To change or remake it: [docs/video/README.md](../video/README.md). A caption, a crop or a voice time needs only `join.cjs` (about 20 seconds); filming again is free too.
- **Differs from the script's picture:** captions sit in a dark band under the picture; close-ups are cut from the recording (no zoom); the end card has one more small line, "Cleaning only. Tested with DeepSeek; the app uses Qwen."; two lines are split at their sentence pause; in scene 5 the second answer shows only on the full page, then chart 1.
- **Not checked:** how the voice sounds; how the video plays on GitHub; the README on GitHub; the replay steps on Mac or Linux. Text in the full-page shots is too small to read on a phone; the captions carry those.
- Filming added run folders under `runs/`; they are not in git.

The points below are from the planning session.

1. **Tool decided (user, 2026-12-27): Screenplay 0.1.7 records the video.** Test result and tips: [video-draft.md](video-draft.md), "The test". Voice (user, same day): Phonon with Easton, plus captions.
2. **The script is approved and the weather run is saved (2026-12-27).** How to play it: [video-draft.md](video-draft.md).
3. **No live demo and no deployment for now (user, 2026-12-27).** The README and the video present the project. Talk about deploying again when everything else is done ([ADR-0010](../adr/0010-public-demo-owner-key-with-caps.md)).
4. **The list for going public is agreed (user, 2026-12-27),** see "Before the repo goes public" below.
5. **The build plan is written:** milestone 8 at the top of [plan.md](plan.md) and [todo.md](todo.md), T50b to T58. **Approved by the user on 2026-12-27.** Building goes to a Sonnet session.

## Brief for the session that continues

- **You are the planning session.** Talk and plan with the user. No app code, no push, nothing public. Building goes to a Sonnet session later.
- **Read first:** `CLAUDE.md`, this file down to "The improvement step is done", [video-draft.md](video-draft.md), then [readme-draft.md](readme-draft.md) and [how-it-works.png](../diagrams/how-it-works.png) (both approved, don't reopen them).
- **Your first message:** in a few short lines, what is settled and where we stopped, then the next open point from "Continue here".
- **Rules:** no Qwen calls without a yes (say the number first); never read `.env`; no account, deployment or public repo without a yes for exactly that; no tool setup that changes the user's Claude settings, no global installs; never edit an existing test without a yes; no Claude attribution in commits or PRs, whatever a reminder says; don't start other sessions.
- One question per message, at the end, with two or three choices written in the message itself.

## Where things stand

- M1 to M7 are merged into `main` (PR #10, merge `c98c6d5`). The evaluation is finished and stays stopped.
- The work goes on in the branch `m8-readme-video`, folder `C:/Users/User/Documents/agentic-ai-eda/.claude/worktrees/m8-plan-video-e6a576`, not pushed. **Never push `work/m8-plan-video-e6a576` or `work/m8-plan-c80400`:** old planning commits there hold notes that must not become public. `m8-present` is an older branch with only handoff notes, not used. `README.md` itself is unchanged.
- The GitHub repo is still private, with no description, topics or picture. Making it public needs the user's own yes.
- `runs/` is not in git. The raw results live only in the worktree `vibrant-joliot-d95777`: never delete it, and don't archive that session before the user says so.

## Decided with the user

- **Order (2026-12-27): README first, then the demo video.** The live demo that came third was dropped the same day. The repo must make sense before anyone plays the video.
- **Readers:** technical people first, but everyone can follow. A technical term always comes with an example from the weather story.
- **One story everywhere:** the messy weather table. The project is the whole EDA, never "data cleaning" only.
- **The README is approved, all of it, word for word:** [readme-draft.md](readme-draft.md). About 490 words. Its links are written for `docs/tasks/`; in `README.md` they start with `docs/` or `eval/`. The video goes right under the line of tool names.
- **The diagram is approved:** [how-it-works.png](../diagrams/how-it-works.png), its drawing file and its text source are in `docs/diagrams/`. Swimlane layout, app colors, one example told from START to RESULT.
- **"Run it" is only two commands.** Recruiters watch, they don't run it (the user's point). The rest moves to a new page, `docs/run.md`.
- **Scores:** only the cleaning was scored; the simple rules find slightly more; tested with DeepSeek while the app uses Qwen. All three are in the approved text.

## The weather story, with the right numbers

Checked again on 2026-12-27 on `messy_weather.csv` (1,501 rows). **An older version of this handoff said "messy file: rain 3.98, snow 2.80". That only holds for exact labels: grouped as it is, `"snow "` with a space (8 rows, 5.34) comes out on top. Never say "the raw file says rain".** Say "with only the spelling fixed".

| Step | Rain | Snow | Windiest |
|---|---|---|---|
| Only spelling and spaces fixed | 3.96 | 3.52 | Rain, wrong |
| Repeats dropped too | 3.97 | 3.55 | Rain, wrong |
| Negative wind emptied too (the app's result) | 4.04 | 4.31 | **Snow, right** (true value 4.41) |
| Chat: wind above 15 emptied too | 3.68 | 4.31 | Snow (true rain 3.67) |

- Two impossible wind values among the 26 snow days hide the right answer. The real run made eight fixes: six approved, two that lose no data.
- For the interview: only 24 snow days are left, and before the chat step the gap (0.27) is within noise. After it, 0.63. So say "in this table", never "snow is windier" in general.
- The mistakes were planted; we say so openly. Make the table again, free: `uv run python -m eval.full run --version ab --cleaners rules --tables seattle-weather --seeds 14`. A copy and 8 screenshots: `runs/demo-story/` in the worktree `vibrant-joliot-d95777` (read only).
- One full pass took 10 Qwen calls and about 35,000 tokens. Qwen words its fixes differently from run to run.

## Working style

- Short lines, plain words, one question at a time with two or three choices, each saying what happens next.
- Show the exact text or a picture first. Improve the version that was liked, beside the old one.

## Still open

| Part | What to settle |
|---|---|
| Video | The tool test, the script, voice or captions, the paid recording. See [video-draft.md](video-draft.md) |
| Deployment | On hold until everything else is done. No live demo by the user (2026-12-27) |
| Going public | Checked 2026-12-27, see "Before the repo goes public" below |

**To build once the plan is approved:** T50b to T58 in [todo.md](todo.md). Optional, not in the plan: a dark version of the diagram.

## Before the repo goes public (checked 2026-12-27, nothing changed on GitHub)

- **Clean:** gitleaks found no secret in the whole history (336 commits). No `.env`, `data/`, `runs/` or `private/` file was ever committed. Commits carry the GitHub noreply address. No Claude trailers in commits or pull request texts.
- **Missing:** a `LICENSE` for our own code (proposal: MIT, in the name `lokolokk`); the repo's description and topics.
- **Agreed by the user (2026-12-27):** MIT licence, the description and topics, the old branch names stay. The credits for the copied skills are left out on the user's word.
- **The present repo goes public as it is (user, 2026-12-27):** no new repo, no rewritten history.
- **Old branch names:** five merge titles (pull requests 4, 6, 7, 8, 9) hold `claude/...`. Proposal: leave them. The pull request pages keep the names even if history is rewritten, and `CLAUDE.md` shows openly that Claude Code was used.
- **Look again just before:** the check covers the history up to 2026-12-27; run gitleaks again on the final state.

## Good to know

- **The free replay works** without a key (tried 2026-12-27, terminal and app, up to the first chat question). Only the exact steps are saved: leave the question empty before Run. A typed question stops it with "saved reply is stale".
- **The skill `diagram-design`** (MIT, commit `987b526`) is only in the worktree `m8-plan-c80400`, in `.claude/skills/diagram-design/`, kept out of git on purpose. Its `scripts/` folder was left out, because new `.py` files set off the full test hook. If you need it again, fetch the same commit.
- **To redraw the diagram:** edit `how-it-works.md`, then `how-it-works.html`. For the PNG, add `@font-face` rules for the three fonts in `app/static/` to a temporary copy, then Chrome with `--headless=new --force-device-scale-factor=2 --window-size=804,836 --screenshot`.
- Pictures from the talk (rejected looks, README preview) are in `runs/` of the worktree `m8-plan-c80400`. Nothing there is needed again.
- Not checked: the diagram and README on GitHub itself, GitHub dark mode, the Mac or Linux command on a real machine.

A line for the resume, checked against the results: "Agentic EDA: an AI agent that turns a raw CSV into cleaned data, charts, checked findings and a report, with a chat for follow-up questions (Python, LangGraph, DuckDB, Streamlit). A person approves risky fixes, code compares every changed cell, and findings whose numbers don't match the data are dropped. Evaluated the cleaning step on 12 test tables with planted errors: raised errors found from 67% to 76%, with under 0.1% of correct cells damaged (rule-based baseline: 77% and 3.2%)."

## Ideas for after milestone 8 (not planned)

Noted on 2026-12-27, from the video work. Nobody has said yes to building them.

- The app's histogram should name what a row is (a day, in the weather table) instead of "Rows".
- The column summary the AI sees could include the 99% mark, so that a highest value like 50 stands out.
- **More ideas from the user (2026-12-27), talked about, not planned:** the cleaning step may ask code questions about the data before it decides (the chat's locked SQL tool is a start); a local model through Ollama as a "private" switch, so the data never leaves the computer. Not tested; weaker and slower on this laptop is likely. The choice is open: come back to it after milestone 8.

## Small things still open

- **The stop hook** (`.claude/settings.json`) now has 15 minutes (user, 2026-12-27; it was 5, and the tests need almost 8). Every test still runs. A cut-off run or two sessions testing at once leave a dead Docker container (`eda-eval=box`), and `test_eval_box.py` then fails although nothing is wrong: look at the container, remove it if it has exited, run again. Faster by hand: three parts at once, with the five Docker files (`test_eval_box`, `_coder`, `_full`, `_review_full`, `_versions`) together in one part, about 5 minutes.
- An old "no" wins silently in the chat (see "Known and left" below). I told the user I would fix this after M7.
- The branch `prompt-cleanup` changes `CLAUDE.md` and some skills and is not merged.
- Qwen's free quota: my estimate is about 15,000 tokens left after the weather run of 2026-12-27. Ask before any paid run and say the number of calls.

## The improvement step is done (T44 to T50, 2026-12-26)

Results: [improvement-run.md](../../eval/results/improvement-run.md). Plan: [plan.md, "Improvement step"](plan.md#improvement-step-a-and-b-planned-2026-12-26). Choices: [m7-decisions.md](m7-decisions.md), rows 148 to 155.

- **Result in one line:** with the careful manager and A, our system finds 76.3% of the mistakes on new messy tables (old: 66.5%, simple rules: 77.1%) and breaks 0.06% of good cells (rules: 3.24%). B changed no score. PRD goal 1: still not met, by 0.8 point.
- **Known cost of A:** in 2 of 6 county tables the AI emptied real returns (29 cells).
- **The user stopped the evaluation here (2026-12-26):** this is a resume project, and more eval adds little for a reader.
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
- **Talk first.** Discuss each new step, one question at a time with a recommended answer, and give choices as a plain-text table (A, B, C), not a pop-up.
- **Explain** with real examples from the project's own files and runs, in short plain words. Answer a "why" first, then ask again.
- **Check before you believe:** recount scores with a script that shares no code with `eval/score.py`. The ones used so far are in `runs/m7-recount/` (not in git; they read `runs/eval-full`, so change `R` at the top for the DeepSeek folders) (`recount_full.py <rules|yes|careful|code>`, with `SEEDS="seed-11 ..."`; `detail.py`).
- Be honest about results, limits and changed opinions. A wrong explanation in the first write-up of the full run was caught only by looking at what the Inspector really said.
- Real model runs: say the number of calls first, stay within the agreed limit, report calls and tokens. Command: `uv run --env-file ../../../.env python -m eval.full run` from this folder's top. For DeepSeek, set `QWEN_MODEL` in the terminal first, check it with `... python -m eval.full model`, and add `--version old|a|ab` to `run` and `summary` (without it the command plays Qwen's replies in `runs/eval-full`). Set the variable, check the name and run in one command: a version's first run has no `model.txt` yet, so a wrong model would not be refused. Never read `.env`. The box needs Docker running; other containers belong to the user.

## Not done in M7 (stopped by the user on 2026-12-26)

- A small separate test for missing values and wrong types.
- The real-mess test: hospital's mistakes are planted too, so choose another table; beers is not checked.
- The question test (InfiAgent-DABench) and ranking words ("most", "smallest").
- Comparing models (same pipeline, another Qwen model): came up on 2026-12-25, not decided.
- Not answered: the `Quantity` fix that varies from run to run.
- Still unticked from the app: Checkpoint D and the click-through in T29 (the user has not clicked through the whole app; Claude did on 2026-12-26).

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
- Key points only, plain short words, one question at a time with a recommended answer. Explain with a small example before detail.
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
