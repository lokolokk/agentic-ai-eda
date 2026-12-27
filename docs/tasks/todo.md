# Todo: milestone 8, presenting the project

Plan: [plan.md](plan.md). T50b to T55 in one build session (Sonnet), in the folder named in build rule 7, one commit per task, not pushed. No code changes, so no code review. The older lists are kept below.

- [x] The user has read the plan and said yes (2026-12-27)

### T50b: A clean branch (S)

- [x] A new branch `m8-readme-video` from `origin/main` with the present files as one commit; the old planning branches stay on this computer and are never pushed
- Check: the files are the same as before (`git diff` between the two branches is empty); `git log -p origin/main..m8-readme-video` never adds the section about how the user decides
- Files: none

### T51: README and run guide (M)

- [x] `README.md` from [readme-draft.md](readme-draft.md), only the approved text (not the notes), with a marked place for the video under the tool names
- [x] `docs/run.md`: everything the old README says about commands and options, plus the steps of the free replay for Windows, Mac and Linux
- [x] The replay steps for `which customers will leave?` are tried in the app first: the old README says Yes on every card, but the "Keep this fix?" card seems to stop it
- Check: every link opens a file that exists; the two README commands and the replay steps work without a key; nothing from the old README is lost without a reason
- Done (2026-12-27): links checked by script; the app replay needs No on the "Keep this fix?" card (Yes stops with "stale"), and `docs/run.md` says so. Tried on Windows only
- Files: `README.md`, `docs/run.md`

### T52: The other docs up to date (S)

- [x] `docs/architecture.md`: the app and the eval are built; the public demo is on hold
- [x] `docs/prd.md`: milestones 5 to 7 are done; the README and the video replace the live presentation
- Check: no page still says that something built is missing, or that a live demo is planned
- Done (2026-12-27): also marked as not built: the replay script, input other than CSV, the public demo
- Files: `docs/architecture.md`, `docs/prd.md`

### T53: Licence (S)

- [x] `LICENSE`: the MIT text, 2026, `lokolokk`
- Check: the text matches the one on choosealicense.com
- Done (2026-12-27): compared with the text on choosealicense.com
- Files: `LICENSE`

### T54: Opening scene and end card (S)

- [x] The chart "only the spelling fixed" with all five kinds of weather: rain 3.96, snow 3.52, sun 2.91, fog 2.90, drizzle 2.37 (the picture in the script leaves out drizzle)
- [x] The end card with the two results and the repo's address
- Check: the numbers are computed again from `runs/weather-rec/messy_weather.csv` (gone? the command in [handoff.md](handoff.md) makes it again); both are readable at phone size
- Done (2026-12-27): five means computed again, both cards looked at at 390 px width. The end card adds one small line, "Cleaning only. Tested with DeepSeek; the app uses Qwen."
- Files: `docs/video/`

### T55: Film the video (M)

- [x] Six scenes with captions from [video-draft.md](video-draft.md), about 60 seconds, 1080p, H.264, under 10 MB. Filmed in parts and joined with ffmpeg: opening chart, app, end card
- [x] The voice Easton (Phonon) reads the six lines, one file per line; the files and the script are in `runs/voice-test/` (`easton/`, `six.py.txt`). The voice belongs to its scene, also after joining the parts, and is never sped up
- [x] Start from what already works: `runs/video-test/shop-test.json` (Screenplay steps) and `runs/video-test/tools/weather.cjs` (uploads the file and clicks through the whole story)
- Check: still pictures of every scene looked at one by one; captions hide nothing important and stay long enough to read; every number matches the run
- Done (2026-12-27): `runs/video/agentic-eda-demo.mp4`, 48.6 s, 1920x1080, H.264 and AAC, 2.0 MB. Stills from every scene looked at. The sound is not listened to. The user asked for shorter quiet parts, one more line in scene 5, then evidence before the follow-up (a dot chart, one dot per day): longest quiet part 2.96 s
- Files: `docs/video/` (the step files; the video itself stays in `runs/`)
- Depends on: T54

### Checkpoint K (after T55)

- [x] The user has watched and listened to the video and says it is good (2026-12-27, the 49-second version with the dot chart)

### T56: Video into the README (S), needs the user's yes, because it pushes the branch and uploads the file

- [x] Push the branch (the repo is still private), upload the video, put it under the tool names, and look at the page on GitHub, light and dark, wide and phone size
- Check: it plays on the page for the user (signed in). Done with `gh pr create --attach` (version 2.108.0 in a temporary folder; the installed one is too old). Seen in GitHub's own version of the README, light, dark and phone size, but not on github.com itself. Signed out it is a 404 while the repo is private
- Files: `README.md`
- Depends on: T51, Checkpoint K

### T57: Last check (S)

- [ ] `/verify`, gitleaks on the whole history, and a read through every page a visitor sees first
- Check: all tests pass, no secret, no personal notes in the present files
- Depends on: T51 to T56

### T58: Going public (S), each step needs the user's own yes

- [x] Open the pull request: [pull request 11](https://github.com/lokolokk/agentic-ai-eda/pull/11) (2026-12-27; the video needed a place, so it came before T57)
- [ ] Merge into `main`, without squash
- [ ] Description and topics
- [ ] Make the repo public
- Check: the page opened **without being signed in**: README, diagram, every link, and the video plays. If it does not play, upload it again now that the repo is public
- Depends on: T57

### After T58

- [ ] Talk about deployment

# Todo: milestone 7, the eval

Plan: [plan.md](plan.md). First small run only. T30 to T34 in one pass, no stops (see the plan). Each task: tests first, then `/verify`, a commit (not pushed). One review at the end instead of one per task. The milestone 6 and app lists are kept below.

- [x] The user has read the plan and said yes (2026-12-24)

### T30: The clean table (S)

- [x] Download `seattle-weather.csv` at a pinned commit into `eval/tables/`, with a README: source, license, commit, hash
- [x] A test proves it is clean: no missing values, no repeated rows, one row per date, no extra spaces, only the 5 weather words, sensible ranges
- Check: the test passes; the counts match plain DuckDB. If the table is not clean, stop and pick another
- Files: `eval/tables/`, `pyproject.toml`, `tests/test_eval_table.py`

### T31: Plant the mistakes (M)

- [x] 40 of each type, at most one per row, and an answer key with row, column, type, original and planted value (for a repeated row: which row it copies)
- [x] A map from every messy row to its clean row, so T32 can compare
- [x] Same seed gives the same file; another seed gives a different one
- Check: on the real table, the messy file differs from the clean one only where the key says; `weather` has 20 or fewer different values; every extreme is outside the clean range; spaces and repeated rows are still there after `ingest`
- Files: `eval/plant.py`, `tests/test_eval_plant.py`
- Depends on: T30

### T32: Score a result (M)

- [x] Fixed, softened, missed, removed, found, how far off, good cells broken and rows lost, per mistake type
- Check: a tiny table counted by hand covers every mark; the perfect cleaner gets all fixed and 0 broken; the do-nothing cleaner gets 0 fixed and 0 broken
- Files: `eval/score.py`, `tests/test_eval_score.py`
- Depends on: T31

### T33: Simple rules, start to finish (M)

- [x] The four rules run through `measure` and `clean`; the run and score commands print the table
- Check: tests on a tiny table (`RAIN` is fixed, `rian` is not); a real run on the weather table with no AI calls; two mistakes of each type followed by hand
- Files: `eval/cleaners.py`, `eval/run.py`, `eval/score.py`, `tests/test_eval_rules.py`
- Depends on: T32

### Checkpoint E (after T33)

- [x] The user sees the first score table (simple rules only) and says go on, change, or stop

### T34: Our system in the eval (M)

- [x] `steps.py` functions from ingest to clean, no question, yes to all; Qwen replies saved with the run
- [x] An extra line says which planted problems the Inspector named
- Check: a test with hand-written saved replies gives the score counted by hand; exactly 2 Qwen calls; nothing is approved that the AI set aside
- Files: `eval/cleaners.py`, `eval/run.py`, `tests/test_eval_system.py`, `tests/replies/eval_tiny/`
- Depends on: T33

### T35: The first real run (S), only on the user's go

- [x] Our system on the messy weather table with real Qwen; report calls and tokens
- [x] `eval/results/first-run.md`: the score table, what was missed and why, and the limits (one table, one round, 8 wrong spellings); `architecture.md` updated
- Check: scoring the saved run again gives the same table; two mistakes of each type followed by hand
- Files: `eval/results/first-run.md`, `docs/architecture.md`
- Depends on: T34

### Checkpoint F (after T35)

- [x] The user looks at both columns; then the talk about the full run

## Full run (planned 2026-12-24)

Plan: [plan.md, "Full run"](plan.md#full-run-approved-2026-12-24). T36 to T42 in one pass by the build session, one commit per task: tests first, then `/verify`.

- [x] The user has read the full-run plan and said yes (2026-12-24)

### T36: Three more clean tables (M)

- [x] Canada cars, Gapminder and county sales (September 2020) in `eval/tables/`, as CSV, with source, license, credit line, hash and every row we removed (the 11 county rows with no supplier)
- [x] County sales: the site sends 1,000 rows unless asked for more, so set the limit and confirm 11,578 rows before removing any; save the query and the date
- [x] A test proves each is clean: no missing values, no repeated rows, no spaces at the edges, no two spellings of one word, sensible ranges; `ingest` reads codes such as item codes as text, not numbers
- Check: counts match plain DuckDB. If a table needs more than the listed removals, stop and ask
- Files: `eval/tables/`, `tests/test_eval_tables_full.py`

### T37: Plant for any table (M)

- [x] One recipe per table (rules 13 to 16); two new types, only spaces and negative
- Check: the old planting tests pass unchanged; for each table and seed the messy file differs from the clean one only where the key says; every type is under 5% of the rows; each column has the same type as in the clean table after `ingest`; the "AI sees all" columns hold at most 20 values; no wrong spelling breaks rule 14
- Files: `eval/plant.py`, `eval/recipes.py`, `tests/test_eval_plant_full.py`
- Depends on: T36

### T38: Score the new cases (M)

- [x] Marks for the two new types, emptied and deleted apart, two lines each for misspellings and capitals
- [x] The summary: % of good cells broken, tables counted equally in each round, then average ± spread over rounds
- Check: a tiny table counted by hand; the perfect and do-nothing cleaners on every table (doing nothing finds 0, only-spaces cells included); the first-run table does not move
- Files: `eval/score.py`, `eval/summary.py`, `tests/test_eval_score_full.py`
- Depends on: T37

### T39: Simple rules and the careful manager (M)

- [x] Simple rules with the two changes in the plan; the first run's rules still give the first run's score
- [x] One AI answer, two policies: yes to all and the careful manager
- Check: a fix on exactly 5% of the rows passes and one row more is refused (count ÷ rows, not the rounded percentage); an issue the AI set aside is never restored; deleting rows by a condition is refused at any size; still 2 Qwen calls for both policies
- Files: `eval/cleaners.py`, `eval/manager.py`, `tests/test_eval_manager.py`
- Depends on: T38

### T40: The locked box (M)

- [x] A pinned Docker image and one function that runs given code on a messy table
- Check: tests with hostile code: it cannot get online, read a file from this computer, see a setting, change the messy table, or write outside its folder; an endless loop, a memory hog, thousands of processes and a huge output are stopped. No box is left running. `return df` on all four tables finds 0 and breaks 0
- Files: `eval/box/Dockerfile`, `eval/box.py`, `tests/test_eval_box.py`
- Depends on: T36

### T41: The AI that writes any code (M)

- [x] Prompt, one reply field with the code, the row-label rule, and an error sent back on a crash (rules 20 and 21). Through the existing `ask()`, with the box run as its `check`; `Prompt` is built in `eval/`, because `load_prompt` reads only `src/`
- Check: with saved replies: good code is scored right; a crash is retried; reset or repeated row labels, new rows and missing columns are refused; no cell value is in the error sent back; three bad tries give "failed"
- Files: `eval/coder.py`, `eval/prompts/coder_v1.txt`, `tests/test_eval_coder.py`, `tests/replies/eval_coder/`
- Depends on: T38, T40

### T42: The full-run command (M)

- [x] One command for all tables, rounds and cleaners; it goes on where it stopped, and never passes 60 Qwen calls over all restarts
- [x] One command that prints the summary and writes it for the results file
- [x] A sender that plays saved replies first and then calls Qwen: today's replay stops at a missing reply, and a restarted recording overwrites reply 1
- Check: a full pass on saved or fake replies; a stop at the limit in the middle, then going on with no call made twice
- Files: `eval/full.py`, `tests/test_eval_full.py`
- Depends on: T39, T41

### Review (after T42)

- [x] One `/code-review medium` on the new `eval/` code in a new Sonnet session (needs the user's click); the build session fixes what holds up

### T43: Trial, then the full run (S), by the planning session

- [x] Everything free first: planting and simple rules on all 12 tables
- [x] Trial: all cleaners on county sales (weather already worked with real Qwen) with a seed not used in the full run. It checks that the parts work together, not the scores
- [x] The full run; report calls and tokens
- [x] `eval/results/full-run.md`: summary, one table per dataset, what went wrong and why, mistakes followed by hand, limits
- Check: a separate script counts the scores again; scoring the saved run again gives the same summary
- Files: `eval/results/`, `docs/architecture.md` (the README waits until the user has seen the results)
- Depends on: the review

### Checkpoint G (after T43)

- [x] The user looks at the results; then the talk about the improvement step

## Improvement step: A and B (planned 2026-12-26)

Plan: [plan.md, "Improvement step"](plan.md#improvement-step-a-and-b-planned-2026-12-26). Each build task: tests first, then `/verify`, one commit, not pushed (who builds and who reviews: "Sessions" in the plan).

- [x] The user said yes to this plan and to lines 1 to 3 under "Needs the user's yes" (2026-12-26). Line 4 is asked when it happens

### T44: Eval folders, model check and limits (M)

- [x] `eval.full` takes a folder for one version. That folder keeps the model's name and refuses another model. Without the option everything works as today (`runs/eval-full`, 60 calls)
- [x] For the version folders: one call count next to them, a limit of 130 calls and 500,000 tokens (added up from the saved replies of all versions), checked before each call
- [x] A command that prints the model's name and nothing else from the settings
- Check: `test_eval_full.py` passes unchanged; new tests: another model is refused, the count goes on over two folders, both limits stop the run before the call is sent; no change in `src/`
- Files: `eval/full.py`, `tests/test_eval_versions.py`
- Review: one `/code-review low` in the build session. Then, after its fixes: local tag `before-ab` (done 2026-12-26, on `fdf3a23`)
- For the runs of `a` and `ab`: add `--cleaners rules system`, otherwise the free code runs too (12 extra calls per 12 tables). When replies are copied between versions, copy only the `replies/` folders and `model.txt`, never `messy.sha256`: with it the run skips that cleaner

### T45: Trial, then the old version (S), paid, by the planning session

- [x] Ask the user before the first call. Print the model's name first: it must be `deepseek-v4.1-flash-1017`
- [x] Trial (2026-12-26: passed, 3 calls, 8,021 tokens, 1,855 of them output): 3 calls, county sales, seed 99. Strict JSON works, thinking is off (output tokens close to Qwen's 2,467 for these 3 calls), a second run asks nothing
- [x] Old version, simple rules and free code on rounds 11 to 13: 36 calls (39 with 3 retries; 42 calls and 113,295 tokens in total with the trial)
- [x] Note in ADR-0011: the improvement step runs on DeepSeek, and why
- Check: the simple rules' scores equal the full run's; a separate script counts the scores again; calls and tokens reported
- Depends on: T44

### Checkpoint H (after T45)

- [x] The rule "after step 1" in the plan, checked on DeepSeek's real answers; the user says go on, change, or stop

### T46: A, empty one wrong cell (M)

One task, because the new operation makes the recorded replies stale until they are recorded again.

- [x] `empty_cells_where` from the schema to the cleaned file: schema and its checks, the Planner's checks, count, words for the card, cleaning order, and the re-clean rule that lets one column have two of them (`steps.py`, `_left_out`)
- [x] `planner_v2.txt` with the two changes in the plan
- [x] Recorded test replies made again (2026-12-26: 13 calls, 40,923 tokens) by the planning session, with `qwen4-max` (the user's yes covers at most 20 calls and 80,000 tokens)
- [x] ADR-0014 (order), `prd.md` (nine operations), `architecture.md`, glossary
- Check: on a tiny table, `wind < 0` empties exactly those cells and removes no row; a missing value stays as it is; with a limit on the same column the cell ends empty; `is_missing` and an empty value are refused; text with `<` is refused; the cell check passes it, and undoes a faulty one; the careful manager allows 5% and refuses one row more; recorded tests pass
- Files: `schemas.py`, `agents/planner.py`, `prompts/planner_v2.txt`, `stages/impact.py`, `stages/clean.py`, `approval.py`, `steps.py`, `tests/test_empty_cells.py`
- Depends on: Checkpoint H

### T47: Run version a (S), paid, by the planning session

- [x] Before the run: one `/code-review medium` in a fresh Sonnet session, on the changes in `src/` and `eval/` since commit `79bfaea` (T44 and T46), and its fixes. T46 gets no other review. Then the local tag `after-a`
- [x] Rounds 11 to 13: 24 calls (2026-12-26, no retry; 66 of 130 in total). Careful manager: found 67.7% → 76.5%, good cells broken 0.10% → 0.06%, all planted negatives emptied, all 46 real county negatives kept. Simple rules 76.9%
- Check: the simple rules' scores are the same as in old; how many Inspector answers differ from old; real county negatives emptied; the scores counted again
- Depends on: T46

### T48: B, code always fixes spaces (M)

- [x] The function after the Planner, and `C1`, `C2` running by themselves
- [x] The report, the trail and the app show these fixes as done by code, and the report does not list such a flag as set aside
- [x] ADR-0013, `architecture.md`, glossary
- Check: the real failures as tests: flag set aside and no fix (county 12), set aside with the right fix (Gapminder 11), set aside with the wrong fix (Gapminder 13), kept but skipped (county 13); never two of one kind on one column; a clean table gets nothing; a dismissed negative flag still waits for a person; recorded tests pass unchanged
- Files: `stages/always.py`, `steps.py`, `approval.py`, `stages/report.py`, `tests/test_always.py`
- Review: one `/code-review low` in the build session. Then, after its fixes: local tag `after-ab`
- [x] Score ab free (2026-12-26: 0 calls; every score the same as a, because the AI had already fixed every space in these 12 tables): copy the saved replies of `a` into `ab`, run with `--saved-only`
- Check: 0 calls, and no "no longer fits"; extra spaces and only-spaces cells are 100% fixed
- Depends on: T47

### Checkpoint I (after T48)

- [x] The user sees old, a and ab side by side and says go on, change, or stop

### T49: Final check (S), paid, by the planning session

- [x] Free first: planting and simple rules on rounds 14 to 16
- [x] Old version from the tag `before-ab` (`git switch --detach before-ab`, then back with `git switch m7-eval`; `runs/` is not in git and stays): 26 calls (2 retries)
- [x] Version ab: 27 calls (3 retries). Version a from the tag `after-a` with the replies of ab: 0 calls
- Check: the simple rules' scores are the same under all versions; the scores counted again; calls and tokens reported
- Depends on: Checkpoint I

### T50: Write-up (S), by the planning session

- [x] `eval/results/improvement-run.md` as described in the plan, with the rules decided beforehand and whether each was met; the saved replies in `eval/results/`
- [x] `architecture.md`, `handoff.md`. The README waits until the user has seen the results
- Check: every number comes from a saved summary; six mistakes followed by hand
- Depends on: T49

### Checkpoint J (after T50)

- [x] The user looked at the results and stopped the evaluation here (2026-12-26). Not done, on purpose: C, a stronger model, the extreme-number flag, and the smaller tests
- [ ] Results in the README: decided with the user after M7, together with the demo and how to present the project. A draft is in commit `99e7c03`
- [x] `/code-review medium` on improvement B (`after-a..HEAD`, `src/` and `app/`), and its fixes (`1e9fc88`)
- [x] The user's yes to push and open the pull request

---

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
- [x] UI design talk (2026-12-21): the user brought `impeccable`, `unslop` and `frontend-design`; decisions in the [PRD, App UI intent](../prd.md#app-ui-intent-confirmed-2026-12-21), [ADR-0018](../adr/0018-worth-showing-is-a-code-rule-at-draw-time.md) and the glossary (Station map, Trail, Who-did-it tag, Worth-showing note)
- [x] Tasks for the Streamlit app and the report restyle: T11 to T21 below; rules 13 to 18 and the tests that may change in [plan.md](plan.md#phase-4-the-app-and-the-report-restyle-planned-2026-12-21)

Each task waits for the user's go. Test first, `/verify`, commit, `/code-review low` on that commit, stop. Reviews follow plan rule 19.

### T11: UI skills in the project (S)

- [x] Copy `frontend-design` (anthropics/skills) and `unslop` (heydamir/unslop, `skills/unslop/`) into `.claude/skills/` at a pinned commit; no installer, no hooks, nothing global; `impeccable` is not added
- [x] Keep `frontend-design`'s `LICENSE.txt` (Apache 2.0) beside it; credit and link `unslop` (CC BY 4.0) in a short `.claude/skills/THIRD_PARTY.md` with both commit SHAs
- [x] Read each copied file before committing (nothing runs code)
- Check: both `SKILL.md` files load (frontmatter `name` matches the folder); `THIRD_PARTY.md` lists both SHAs; `git diff --stat` shows only `.claude/skills/`
- Files: `.claude/skills/frontend-design/`, `.claude/skills/unslop/`, `.claude/skills/THIRD_PARTY.md`

### T12: Design plan (S)

- [x] Run `frontend-design` for the calm lab report: `docs/design.md` with 4 to 6 named colors (page, text, muted text, one accent, the three tag colors, ✓ and dropped), type roles, spacing, and an ASCII layout of the page with the 7 musts in order
- [x] Run `dataviz`'s `validate_palette.js` on the tag and chart colors against the light page color; fix any FAIL
- Check: validator output has no FAIL; the user OKs `docs/design.md`
- Files: `docs/design.md`

### T13: Spike: shared pieces in Streamlit (S)

- [x] Add `streamlit` (pinned) to the project; check against the current Streamlit docs how to show our own HTML without a box and whether it keeps or strips scripts, and `st.plotly_chart` for a `go.Figure`
- [x] A throwaway page (in the scratchpad, not committed) shows one template piece and one figure; screenshot it
- [x] Record the pick in `architecture.md` (C: shared pieces, or A: the framed report) with the doc URLs; an ADR only if C holds
- Check: the screenshot shows the piece with no box and a drawn chart, or the reason C fails; `uv run pytest -q` still passes
- Files: `pyproject.toml`, `uv.lock`, `docs/architecture.md`

### T14: Chart figure and the chart fixes (M)

- [x] `stages/draw.py` gets `figure(spec, table) -> go.Figure`; `draw()` turns it into the report's HTML, so the app and the report draw the same figure
- [x] Every value axis starts at 0; values on the bars; on a long line only the first, last and highest point; plain display axis names (time step "Day", a name from the chart title for the measure), never changing `measure_name` or the spec; a fixed, taller height
- [x] New tests in `tests/test_draw_look.py`: zero baseline, bar labels, axis names, height
- [x] Ask first: `test_draw.py` pins the old y-axis title
- Check: new tests pass; `pytest tests/test_recorded.py tests/test_recorded_chat.py` passes (no stale reply); `dataviz` anti-patterns pass on the sample's charts (screenshot)
- Files: `src/eda_agent/stages/draw.py`, `tests/test_draw_look.py`

### T15: Worth-showing check (M)

- [x] `stages/worth.py`: `worth(spec, table) -> (form, note)` on the full table (rule 14): a line over time with under 5 points is drawn as bars with "Only N days of data, so this compares the days. It can't show a trend." (the time step's word); a bar chart with one real group becomes one line ("Only one Country in the data: United Kingdom, 42,845 units."); otherwise unchanged
- [x] Used before drawing in the report and the chat's chart; the note is shown under the chart with the Code checked tag; nothing goes to Qwen
- [x] A small generated CSV with 10 days in `tests/fixtures/` for the line case
- Check: hand-made tables: 2 days → bars and the note; 5 and 10 days → line; 1 group → one line; 1 group plus (missing) → a chart; 1 group shown plus 1 group hidden from Qwen → a chart; a "from chart N" claim link still lands when chart N became one line; recorded tests pass
- Files: `src/eda_agent/stages/worth.py`, `src/eda_agent/stages/report.py`, `src/eda_agent/steps.py`, `tests/test_worth.py`, `tests/fixtures/`

### T16: Report pieces, trail and restyle (M)

- [x] `stages/trail.py`: the 5 trail lines with their tags, built by code from `plan.json`, `cleaning_log.json` and `insights.json` (Issues and Plan as one line, Approve, Cell check, Charts, Claims check)
- [x] Split `report.html.j2` into parts (answer, trail, chart with its claims and worth-showing note, dropped claims, data details folded) and restyle per `docs/design.md`; each chart's ✓ claims sit under it; the Follow-ups section uses the same parts
- [x] Ask first: `test_report.py`, `test_report_followups.py`, `test_cli.py`, `test_chat_cli_add.py` where they pin the old structure; update `/verify` step 3's report checks in the same commit
- Check: `tests/test_trail.py` with hand counts on `tests/replies/tiny`; report tests pass; `unslop` audit of the sample report lists no slop sign left; screenshot
- Files: `src/eda_agent/stages/trail.py`, `src/eda_agent/stages/report.py`, `src/eda_agent/templates/`, `tests/test_trail.py`

### T17: Cleaner keeps input row numbers (S)

- `cleaned.parquet` keeps no input row number today, so changed cells cannot be shown next to the input.
- [x] The cleaner also writes `cleaned_rows.parquet` (input row number per cleaned row); `before_after(run_dir, n)` returns the first n rows with changed cells marked and the removed rows listed
- Check: hand-count test on a tiny CSV (a trimmed cell marked, a dropped duplicate listed); `cleaned.csv` and `cleaned.parquet` are byte for byte what they were
- Files: `src/eda_agent/stages/clean.py`, `src/eda_agent/stages/before_after.py`, `tests/test_before_after.py`

### T18: Chat ready for the app (S)

- [x] One chat graph per chat, so two browser sessions never share the 8-call count
- [x] SQL rows are read from `followups/<n>/result.csv`; the chat state keeps none (ask first: `test_chat_sql.py`)
- Check: a test with two chats, each stopping at its own 8 calls; a SQL answer's state holds no row; the terminal chat prints the same
- Files: `src/eda_agent/graph.py`, `src/eda_agent/steps.py`, `src/eda_agent/cli.py`, `tests/test_chat_two.py`

### T19: App: upload, preview, station map, approval (M)

- [x] `app/main.py`: upload and the question box, the CSV preview (first rows), the station map lit from the graph's progress (stream mode checked in the LangGraph docs), one approval form with a y/n and an optional note per operation (a dismissed issue reads "restore and apply?", as in the terminal) and "Approve fixes", resumed once
- Check: a Streamlit `AppTest` on saved replies (`tests/replies/sample`) reaches the form, answers one restore and one note, submits, and reaches the results; `plan.json` holds those answers with source `you`; `/verify` gets an app step
- Files: `app/main.py`, `tests/test_app.py`, `.claude/skills/verify/SKILL.md`

### T20: App: results, before and after, downloads (M)

- [x] The answer, the trail, the charts with their claims and notes, the dropped claims (the T13 pick), the before and after data (T17), downloads of `cleaned.csv` and `report.html`
- Dropped (user, 2026-12-23): a cost meter. The user runs on Alibaba's free quota with stop-on-exhaust, so runs cost nothing.
- Check: `AppTest` finds the ✓ answer, the 3 tags and both download buttons; screenshot
- Files: `app/main.py`, `tests/test_app.py`

### T21: App: chat (M)

- [x] The chat box under the results; each answer shows its short station map, tagged lines and chart with claims; "Add to report"; `Redo?` as one y/n
- Check: `AppTest` with `chat_sample`, `chat_sql` and `chat_reclean`: a chart answer, a SQL count with ✓, a re-clean after yes; `add` puts the answer in the report
- Files: `app/main.py`, `tests/test_app_chat.py`

### Checkpoint C (after T21)

- [x] (audit done 2026-12-22: 3 chart fixes made; left as they are: no thousands commas in Qwen's claim text, the `⚠` glyph in banners, no table twin behind each chart) `unslop` audit and `dataviz` check on the app; ruff, pytest, `/verify` pass; screenshots; the 5-minute walkthrough on the sample on saved replies; review with the user (optional paid run with OK)
- [x] **Reminder for the user (asked 2026-12-22): test the app by hand.** Free, saved replies: `$env:EDA_AGENT_REPLIES = "tests/replies/sample"; uv run streamlit run app/main.py`, then `Remove-Item Env:EDA_AGENT_REPLIES`. The user's own manual test will use real Qwen on purpose (paid, about 5 or 6 calls on the sample; the user knows and accepts this): no replies variable set, and pass the settings file: `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env streamlit run app/main.py` from the worktree (the app does not read `.env` by itself). The page now says which mode it is in (done 2026-12-22); the free demo on real recorded answers is in the README ("The app"). (done 2026-12-22, real Qwen)
- [x] Final review (plan rule 19): one fresh session, one `/code-review medium` on `src/` and `app/` only; no `review-2axis`, no subagents; the plan check against this file is done here (done 2026-12-22: 5 findings, all fixed)

## Phase 5: wrap up

- [x] `architecture.md` "Built so far" (milestone 6), README (the chat tools, a saved-reply example, the local-model note), glossary (one Tool entry; Router, Turn, Follow-up, Picked rows, Re-clean attempt, Redo)
- [x] `handoff.md` (M6 → M7)
- [x] Review the branch: `no-mistakes` not installed (see the handoff); a fresh read-only session ran `/code-review` and `review-2axis` (17 findings). Fixed with new tests: a crash in one chat message, terminal escape codes, formula cells in `result.csv`, typing `y/n` at the approval prompt, the "10 seconds" wording. The rest is listed in the handoff
- [x] PR without Claude attribution; CI green; the user merges (done: PR #7 for M6, PR #8 for the app)

## Before M7: improvements from the user's play-testing

- [x] (2026-12-23) **Pressing Run scrolls to the station map**, so a first-time user sees that it is working.

- [x] (2026-12-23: `show_` columns beside `file_row_number`, `router_v2.txt`) **"Which ... more than once?" answers should show the thing asked about and its count** (for example customer and number of receipts), not one example row per group. Universal, not tied to the sample CSV. Keep the checked `✓` claim: today code can only check a claim on rows taken from the file (ADR-0017), so this needs a short design step first.
- [x] (2026-12-23: the top of the page and the downloads switch to the newest cleaning) **A re-clean shows its results on the page.** Today it prints three lines of file paths; the page above still shows the old results, and the Download buttons give the first run's files. Show the new answer, charts and claims, and give the new `cleaned.csv` and `report.html`.

# Phase 6: the new look

Plan and build rules 20 to 27: [plan.md](plan.md#phase-6-the-new-look-planned-2026-12-23). Same routine: test first, `/verify`, one commit, stop for the user's go. Every task also needs a screenshot on saved replies (rule 26).

### T22: Trial, thrown away (S)

- [x] A scratch Streamlit page (outside the repo) tries the unknowns: a chat column that stays put, a chart and a SQL table at that width, `st.radio` drawn as two buttons, the upload card folding after Run with the file kept, fonts served by the app
- [x] The answers go into the plan ("What will differ"); the user sees one picture and picks where there is a choice
- Check: screenshots at 1440 and 1024 px wide; no change in `app/` or `src/`
- Depends on: nothing

### T23: Colors, fonts, top bar and steps (M)

- [x] ADR-0020 and a rewritten `design.md` (new palette, type, cards, tinted tags); the `dataviz` validator re-run on the new colors
- [x] Theme settings, fonts (ask before downloading), wide page, top bar with the file name, the 8 steps with numbers, `✓` and "Waiting for you"
- [x] The app-only style file exists and every rule in it sits under a container key (new test)
- Check: existing station and scoped-CSS tests pass unchanged; `report.html` opens offline and reads well; screenshot
- Files: `.streamlit/config.toml`, `app/main.py`, app style file, `templates/parts/style.html.j2`, `templates/parts/stations.html.j2`, `docs/design.md`, `docs/adr/0020-...md`
- Depends on: T22

### T24: Upload screen (M)

- [x] The "Choose a CSV" card with its one-line intro, the chosen file with its rows and columns ("5,000 rows, 8 columns", counted by DuckDB), question, Run, and "First 10 rows" with numbers on the right
- [x] After Run the card folds to a "New file" row; a second run still starts clean
- [x] After Run the preview folds too, so the form or results sit right under the steps (since T23 the steps are above both)
- [x] The scroll after Run keeps the top bar visible (`test_app_scroll.py` needs `.stations` in the script, so `scroll-margin-top` is one way)
- Check: new test for the row and column count on `tiny.csv` (hand count); second-run test passes unchanged; at 1024×768 the first fix is visible after Run without scrolling; screenshot
- Files: `app/main.py`, `stages/preview.py`, `templates/parts/preview.html.j2`, new test file
- Depends on: T23

### T25: Approve screen (M)

- [x] One card per fix: "Medium issue", action, "Would remove 79 rows (1.58%)", "AI suggests" and the reason, Yes / No with nothing picked and the picked one dark with a `✓`, note; "Send answers"
- [x] A "Restore and apply?" card for an issue the AI set aside (no picture exists; same card)
- [x] The "Runs by itself" side card lists the fixes that need no answer, from the paused run's own plan and counts, computed by code. If the paused state does not hold them, stop and ask
- Check: new test that the side card names the automatic fix and its count; renamed button in the listed tests (ask first); evil-text test passes unchanged; screenshot
- Files: `app/main.py`, `approval.py`, app style file, new test file, the 8 listed tests, `verify/SKILL.md`
- Depends on: T23

### Checkpoint D (after T25)

- [ ] ruff, pytest and `/verify` pass; the user clicks through Upload and Approve and says go on, change, or stop

### T26: Results, left side (M)

- [x] Answer card with its three numbers (rows before and after, cells changed, claims checked and dropped; from the saved results), chart cards with claims, "How this was made", before and after, dropped claims
- [x] Chart colors follow the new palette, in the app and the report (ask first: `test_draw_look.py`)
- Check: new test for the three numbers on the sample (5,000 → 4,909 rows, 948 cells, claims counted by hand from the saved replies); report tests pass unchanged; the report opened offline; screenshot
- Files: `app/main.py`, `templates/parts/*`, `templates/report.html.j2`, `stages/draw.py`, new test file
- Depends on: T25

### T27: Chat and downloads, right side (M)

- [x] Chat and the two downloads in the right column, staying put only if T22 showed it works; answers with a chart, a SQL table and "Add to report" fit the column
- [x] After a re-clean the page jumps to the top, where the new results are (user, 2026-12-23)
- [x] A "Chat width" slider sets how wide the right column is; it starts at the wider 3:2 (user, 2026-12-23; not tried in T22)
- Check: all `test_app_chat.py` and `test_app_reclean.py` checks pass with no change beyond T25's button name; screenshots of a chart answer and a SQL answer
- Files: `app/main.py`, app style file, chat parts in `templates/parts/`
- Depends on: T26

### T28: The states with no picture (M)

- [x] Working, error, no question asked, several charts, Redo and re-clean, a dropped claim, the saved-replies or real-Qwen line, and a narrow window (one column)
- Check: one screenshot of each; existing tests pass unchanged
- Files: `app/main.py`, app style file, `templates/parts/*`
- Depends on: T27

### T29: Final check (S)

- [x] `unslop` audit, `dataviz` check, `/verify` steps 1 to 3e, README and `architecture.md` screens and words up to date, one `/code-review medium` on `src/` and `app/`
- [ ] The user clicks through the whole app; push and PR only when they say so
- Depends on: T28
