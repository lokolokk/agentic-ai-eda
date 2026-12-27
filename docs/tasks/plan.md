# Plan: milestone 8, presenting the project (planned 2026-12-27)

Source: the talk of 2026-12-27, [handoff.md](handoff.md). Tasks: [todo.md](todo.md), T50b to T58. **Approved by the user on 2026-12-27.** The milestone 7 and older plans are kept below.

## Overview

A recruiter opens the GitHub page, reads the README and plays a video of about 60 seconds. Nothing else is needed from them. No live demo; deployment is a separate talk when all of this is done ([ADR-0010](../adr/0010-public-demo-owner-key-with-caps.md)).

```
T50b a clean branch for everything written so far, then:
T51 README and run guide  ─┐
T52 other docs up to date  ├→ T55 film the video, add the voice → STOP: the user watches and listens
T53 licence                │      → T56 video into the README (the user's yes) → T57 last check → STOP
T54 opening and end scene ─┘      → T58 pull request, merge, go public (the user's yes for each)
```

## Decided (user, 2026-12-27)

| What | Decision |
|---|---|
| README and diagram | Approved word for word: [readme-draft.md](readme-draft.md) |
| Video | Screenplay 0.1.7, six scenes, about 60 seconds (shortened from 90 on 2026-12-27: the voice speaks for only 25 seconds), the lines in [video-draft.md](video-draft.md) |
| Qwen answers for the video | Saved in `tests/replies/recorded/weather_story`; no more paid calls |
| Voice | Phonon 31M with the voice **Easton**, free and on this computer, together with the captions ([video-draft.md](video-draft.md), "The voice") |
| Licence | MIT, in the name `lokolokk` |
| GitHub description | "An AI agent that turns a messy CSV into clean data, charts and a report. The AI suggests, you approve the risky fixes, and code checks the numbers." |
| GitHub topics | `ai-agents`, `data-cleaning`, `eda`, `langgraph`, `duckdb`, `streamlit`, `qwen`, `python` |
| Which repo | The present one goes public as it is, with its history and pull requests. Nothing on GitHub is rewritten |

## Build rules

| # | Rule | Why |
|---|---|---|
| 1 | `src/`, `app/` and `eval/` do not change, and no existing test changes. | This milestone shows the project, it does not change it |
| 2 | No Qwen calls. | Everything plays from saved answers |
| 3 | The approved README text is copied, not rewritten. Only its links change (`../` to `docs/`, `../../eval/` to `eval/`). | The user approved it word for word |
| 4 | Every number in the video comes from the run or from code, and the saved-answers line on the page stays visible. | The video must not claim more than is true |
| 5 | Screenplay, Phonon and their helper files stay in a temporary folder: no global install, never Screenplay's `init`. | `init` changes the user's Claude settings |
| 6 | No personal notes about the user in any tracked file, and none in a commit that is pushed. | The repo goes public. Ten planning commits that were never pushed hold such notes, so T50b replaces them |
| 7 | The build happens in the folder `C:/Users/User/Documents/agentic-ai-eda/.claude/worktrees/m8-plan-video-e6a576`. | `runs/` is not in git: the messy table, the test clip and the working scripts exist only there |

## Risks

| Risk | Chance | Answer |
|---|---|---|
| Screenplay cannot upload a file | Certain | Give the temporary copy one small upload step that runs after the app page has opened (a new page starts a new session and loses the file), and cut the video to start scene 2 with the file chosen. Not tried yet. If it fails: film with Playwright alone, which can upload (tried) |
| The app scrolls back when the fixes appear | Certain | A pause of 1.5 seconds before the first Yes (tried) |
| Twelve Yes clicks make the video long | High | Screenplay speeds up only long waits, not clicks. Film in parts, speed up the clicking part with ffmpeg and join the parts |
| The voice says a word wrong | Medium | Claude cannot hear it, so the user listens to every line. A line is made again in seconds, without filming |
| The file is over GitHub's 10 MB | Medium | Stronger compression; 21 seconds was 4.2 MB |
| Visitors cannot play the video | Medium | Files uploaded to a private repo can be seen only by people with access ([GitHub docs](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files), read 2026-12-27); what happens when the repo goes public is not written there. T58 checks it signed out and uploads the video again if needed. Last fallback: a picture that links to the video |
| The video shows a mistake after it is in the README | Low | The user watches the final file before T56 |

## Not in this plan

Deployment, a dark version of the diagram, and the small open points in [handoff.md](handoff.md).

# Plan: milestone 7, the eval (planned 2026-12-24)

Source: [M7 intent in prd.md](../prd.md#milestone-7-intent-confirmed-2026-12-24), [ADR-0011](../adr/0011-evaluate-on-injected-errors.md). Tasks: [todo.md](todo.md), T30 to T35. **Approved by the user on 2026-12-24.** The milestone 6 and app plans are kept below.

This plan covers only the **first small run**: one table, four mistake types, two cleaners. The full run gets its own talk after the first scores.

## Overview

```
clean table  →  plant mistakes, save the answer key  →  messy.csv
                                                          ├─ simple rules → cleaned → score
                                                          └─ our system   → cleaned → score
```

What you type and see (numbers made up):

```
uv run python -m eval.run seattle-weather --cleaner rules
uv run python -m eval.score

                    Simple rules    Our system
Repeated rows         40 of 40       40 of 40   fixed
Extra spaces          40 of 40       40 of 40   fixed
Capital letters       10 of 10       10 of 10   fixed
Misspellings           0 of 30       25 of 30   fixed
Extreme numbers        0 of 40        0 of 40   fixed (40 and 38 softened)
Good cells broken        60              4
```

## How the score works

The idea of the marks was agreed on 2026-12-24. Rows marked **new** or **reworded** changed while planning and got the user's yes the same day.

| Word | Meaning | Example |
|---|---|---|
| **Fixed** | Exactly the original value again | `rian` → `rain` |
| **Softened** (reworded: was "no longer extreme") | Extreme numbers only: changed and closer to the original, but not equal | `150` → `35`, and also `150` → `120` |
| **Missed** (reworded: a wrong fix counts here) | Still wrong: unchanged, or changed to another wrong value | `rian` stays, or becomes `sun` |
| **Removed** (new) | The mistake is gone only because its whole row was removed, or the cell was emptied. Never counts as fixed | the row with `150` is deleted |
| **Found** (new) | The cleaner changed or removed the planted cell, right or wrong. The same rule for every cleaner. [Raha](https://github.com/BigDaMa/raha/blob/master/raha/dataset.py) counts changed cells the same way; counting removed ones is our addition | `150` → `35` is found, not fixed |
| **How far off** | Extreme numbers only: average distance from the original, per column (°C and mm are never mixed) | 35 against 15 is off by 20 |
| **Good cells broken** (reworded: removed rows count) | Cells with no planted mistake that differ from the clean table. The good cells of a wrongly removed row count too, and rows lost are also shown alone | a real rainy day pulled down to a limit |

- **Repeated rows:** fixed if exactly one copy is left, whichever one. No copy left counts as a lost row.
- **Extra line for our system:** whether the Inspector named the problem. It tells "the AI never noticed" from "it noticed but picked no fix". It is not part of the score.

## Build rules

| # | Rule | Why |
|---|---|---|
| 1 | Planting is seeded: same seed, same messy file, same answer key. | Anyone can repeat the run |
| 2 | 40 mistakes of each type, at most one per row. Repeated rows are exact copies of rows with no other mistake. | A copy with a typo is no longer an exact copy, so no cleaner could remove it |
| 3 | Spelling variants are 8 wrong forms: 2 in capitals (10 cells) and 6 misspellings (30 cells). The two are scored on separate lines. | Lowercasing fixes capitals but not misspellings. One mixed line would only show the mix we picked |
| 4 | An extra space is one space at the end. The messy `weather` column never has more than 20 different values (5 real + 8 wrong + 5 with a space = 18). | Above 20, the AI sees only the 5 most common. This makes the first run easier for our system, and the results say so |
| 5 | Extreme numbers go into all four number columns, 10 each. Each one lies outside that column's real range, and zeros are never picked. | 40 in one column would pull the 1% to 99% limit out to the planted values, and 0 × 10 is still 0 |
| 6 | Rows are matched by number, never by position: `cleaned_rows.parquet` links a cleaned row to its messy row, and planting saves which clean row each messy row came from. The clean table goes through the same `ingest`, and values are compared by type. | `3` against `3.0` is not a broken cell |
| 7 | Simple rules = trim spaces, lowercase text, remove repeated rows, limit extreme numbers (IQR) in every number column. They are fixed before any score is seen. | Tuning a rival after seeing scores is cheating, either way |
| 8 | Simple rules are built as approved operations and run through the same `measure` and `clean` as our system. | Same row map and same limit code, so the only difference is who decides |
| 9 | Our system calls the functions in `steps.py` from ingest to clean, with no question, and stops there. | No chart or insight calls: 2 Qwen calls per table, plus retries |
| 10 | "Yes to all" is the existing `--yes` rule: approve every proposed fix, never restore an issue the AI set aside. | Already built and tested |
| 11 | Neither cleaner gets the answer key. Cleaning and scoring are separate commands, and real Qwen replies are saved. | A scoring bug can be fixed without asking Qwen again |
| 12 | `src/` and `app/` do not change. | We measure the system as it is |

## Files

```
eval/
├── tables/      # seattle-weather.csv + README (source, license, pinned commit, hash)
├── plant.py     # plants mistakes, writes messy.csv and the answer key
├── cleaners.py  # simple rules, our system
├── score.py     # compares with the answer key, prints the table
├── run.py       # plant + one cleaner, into runs/eval/ (not committed)
└── results/     # the score table we keep
```

The clean table is committed (48 KB, public domain) so anyone can repeat the run. It cannot live in a folder called `data/`: git ignores that name at any depth. `pyproject.toml` gets `pythonpath = ["."]` for pytest, so tests can import `eval/`.

## Task order

```
T30 clean table → T31 plant → T32 score → T33 simple rules → STOP: first score table, no AI
                                             → T34 our system (saved replies) → T35 real run → STOP: look together
```

The user is away while this is built (agreed 2026-12-24): T30 to T34 go in one pass with no stops, in a build session (Sonnet). Then one `/code-review medium` on `eval/` and its tests in a fresh session (Sonnet), fixes by the build session, and T35 from the main session with at most 10 Qwen calls. Every choice not settled in this plan goes in [m7-decisions.md](m7-decisions.md), with how to undo it. Commit `before-eval` (a local tag) is the way back.

## Tests that may change

None. Every test here is a new file.

## Paid Qwen calls (free quota)

Only T35: 2 calls, plus a retry if a reply is not valid. It waits for the user's go and reports calls and tokens.

## Downloads

`seattle-weather.csv` from [vega-datasets](https://github.com/vega/vega-datasets), 48,219 bytes, U.S. government data (public domain). The user said yes on 2026-12-23. It happens in T30.

## Risks

| Risk | What we do |
|---|---|
| The table is not as clean as it looks | T30 checks it first. If it fails, stop and pick another table |
| A bug in the scorer gives a wrong but believable score | Test it on a tiny table counted by hand, plus two fake cleaners: a perfect one (all fixed, 0 broken) and one that does nothing (0 fixed, 0 broken) |
| Limiting extreme numbers also changes real rainy or windy days | Expected. It counts as good cells broken, and we report it instead of tuning it away |
| Our system scores worse than hoped | Report it. The run exists to find out |
| One run of one table can be luck | The results say so. Averages come with the full run |

## Full run (approved 2026-12-24)

Tasks: [todo.md](todo.md), T36 to T43. Order agreed with the user: **full run first, then improve**, then the same run again for a before and after.

```
4 clean tables × 3 rounds = 12 messy tables, each cleaned four ways:

  messy table ─┬─ simple rules ────────────────────────────→ score
               ├─ our AI suggests once ─┬─ yes to all ─────→ score
               │                        └─ careful manager → score
               └─ AI writes any code, run in a locked box ─→ score
```

### What was decided (user, 2026-12-24)

| Topic | Decision |
|---|---|
| Tables | Seattle weather, Canada fuel ratings 2025, Gapminder, and Montgomery County [warehouse and retail sales](https://data.montgomerycountymd.gov/d/v76h-r7br) for September 2020 |
| Rounds | 3 per table: new random mistakes each time |
| Mistakes | The four from the first run, plus cells with only spaces and impossible (negative) values |
| Careful manager | Refuses a fix that touches more than 5% of the rows, or deletes rows that are not exact repeats |
| The AI writing any code | Runs in Docker, and sees the same summary our own AI sees |
| Qwen calls | 60 at most, the trial included. At the limit the run stops and asks |
| Sessions | Planning session (Opus) does the runs; the same build session (Sonnet) builds; a new session (Sonnet) does one medium review before the real run |

### New while planning (the user said yes, 2026-12-24)

| # | What | Why |
|---|---|---|
| 1 | **Simple rules no longer lowercase everything.** Words that differ only in capitals become the most common form (`WINE`, `Wine` → `WINE`) | The other tables have real capitals (`Asia`, `Acura`). Lowercasing would break every one of them and make the rules look far worse than they are. On weather the result is the same as before |
| 2 | **Simple rules also turn only-spaces cells into missing.** | A normal rule, and that mistake type is new |
| 3 | **An only-spaces cell counts as fixed when it becomes missing**, or gets its original word back. Left as spaces, it is missed and not found. Planted in text columns only | Missing is the honest answer. In a number column, one such cell would turn the whole column into text: the wrong-type mistake we left out |
| 4 | **"Removed" is shown in two parts: emptied, and whole row deleted.** Neither counts as fixed | The AI writing code may empty a wrong number, which textbooks recommend. Deleting the row also loses good cells |
| 5 | **Misspellings and capitals get two lines each:** columns where our AI sees every value (20 or fewer), and columns where it sees only the 5 most common | One line would hide the weak spot. In the second kind our system can hardly fix any, because it may only rename values it was shown |
| 6 | **A cleaner that gives no usable result after 3 tries** is scored as if it did nothing, and marked "failed" | Leaving it out would make it look better |
| 7 | **Good cells broken is a percentage in the summary**, and the four tables count equally | County sales has 11,500 rows and would drown the other three |
| 8 | **Negative numbers are marked like extreme numbers** (user, 2026-12-25): closer to the original but not equal is softened. How far off they still are is shown on lines of its own | A rain value of -5 pulled to 0 is better than left at -5, and calling both missed hid that |

### Build rules (on top of rules 1 to 12)

| # | Rule | Why |
|---|---|---|
| 13 | Each table has a small recipe: which columns get which mistakes. A column where the AI should see every value holds at most 20 different ones after planting. Every column keeps its clean type after `ingest`. The first run's recipe stays the default. | Its tests and its saved replies keep working |
| 14 | 40 mistakes per type, 16 on the cars table (701 rows). Spelling gets that many in each of its two kinds of column. Still at most one per row. A wrong spelling is never another real value, never as close to two real ones (Niger, Nigeria), and never a one-letter code. | Every type stays under 5% of the rows |
| 15 | Negative numbers are planted only where they can never be real: rain, wind, engine size, fuel use, CO2, life expectancy, population, income. Never a zero, and never in county sales. | County sales has real negatives |
| 16 | Extreme numbers follow rule 5 and stay under 1% of the rows in each column. If too few cells in a column fit, the other number columns take the rest, and the answer key shows it. | In Gapminder only the largest countries' population × 10 leaves the real range |
| 17 | Our AI is asked once per messy table. Both approval policies use that same answer. | A fair comparison, and no extra calls |
| 18 | The manager is only asked about fixes that wait for a person. Lossless ones run by themselves, as in the app. | We measure the system as it is |
| 19 | The locked box: no internet, the messy table read-only, one empty output folder, no other files, no settings or keys passed in, not an admin user, limits on time and memory. Tests try to break each of these. | Nobody has checked the code the AI writes |
| 20 | The AI writes one function, `clean(df)`, and must keep the row labels. The labels are unusual numbers, so a reset is noticed and sent back as an error. | Rows must be matched by number, never by position |
| 21 | It gets the same summary and the same rule flags as our Inspector, the same kinds of problems named in its prompt, the same model and the same 3 tries. After a crash it gets only the error's type and line number. | Only the freedom to write code differs. Error messages can quote cell values our own AI never saw |
| 22 | Rounds use seeds 11, 12 and 13. Limits, seeds and prompts are fixed before the real run. If the trial forces a change, all scores start again from zero. | No tuning after seeing scores |
| 23 | Every reply is saved and calls are counted across restarts. | The run can stop and go on without paying twice |

### What the result will show

For each cleaner: found, fixed, softened, emptied, deleted and missed per mistake type, good cells broken, rows lost and how far off, per table. Then one summary: the average of the four tables in each round, shown as average ± spread over the 3 rounds. The model runs at temperature 0, so the spread comes from different mistakes, not from Qwen changing its mind.

### Task order

```
T36 tables → T37 plant → T38 score → T39 rules + manager → T40 locked box → T41 AI code → T42 full-run command
→ review by a new session → fixes → T43 free parts, trial on 1 table, then the full run → STOP: look together
```

T36 to T42 go in one pass by the build session, one commit per task.

### Downloads (a yes to this plan covers these, nothing else)

| What | Source | License | Size |
|---|---|---|---|
| Canada fuel ratings 2025 | [open.canada.ca](https://open.canada.ca/data/en/dataset/98f1a129-f628-4ce4-b24d-6f16bf24dd64) | Open Government Licence - Canada (credit needed) | about 61 kB |
| Gapminder | [jennybc/gapminder](https://github.com/jennybc/gapminder), `gapminder.tsv` | CC0; Gapminder's own data CC BY 4.0 (credit needed) | 82 kB |
| County sales, September 2020 only | [Montgomery County](https://data.montgomerycountymd.gov/d/v76h-r7br) | Public domain | about 1 MB (my estimate) |
| Docker image `python:3.12-slim-bookworm`, pinned by its digest | [Docker Hub, official image](https://hub.docker.com/_/python) | Python license, plus Debian packages under their own | 45 MB |
| `pandas` 3.1.2, `numpy` 2.5.5 and the small packages they need, only inside that image | [PyPI](https://pypi.org/project/pandas/) | BSD-3 (numpy also bundles MIT, Zlib, 0BSD and CC0 parts) | about 30 MB |

### Tests that may change

None: every new test goes in a new file. Docker tests are skipped where the image is missing, so GitHub's checks do not run them.

### Paid Qwen calls (free quota)

Trial 3, then 36 if nothing is retried. The limit of 60 leaves 21 for retries.

### Risks

| Risk | What we do |
|---|---|
| A new table is not clean | Check it first (T36). Rows we remove are listed in its README. If it needs more than that, stop and ask |
| The AI's code breaks the row labels | Rule 20 notices it and asks again |
| Docker is not running | The full-run command checks first and stops with one clear line |
| The careful manager never refuses anything | A possible result. We report it |
| The county table has odd rows (deposits, supplies) | Kept as they are: real, not mistakes |

### After the full run: the improvement step

- Show some rows to **our own** AI and compare before and after (the user asked to keep this in mind). It answers whether not seeing the rows is what limits it.
- Let it make a wrong number empty.
- Then a small separate test for missing values and wrong types.

## Improvement step: A and B (planned 2026-12-26)

Tasks: [todo.md](todo.md), T44 to T50. **Approved by the user on 2026-12-26**, with the first three lines under "Needs the user's yes" and the session setup below. The first DeepSeek call still needs its own yes.

**Question:** do two changes to our system make it find more mistakes without breaking more good cells?

| | Change | Example from the full run |
|---|---|---|
| **A** | A new fix that empties one wrong cell, so the rest of the row stays | Weather wind `-4.5`: the AI could only delete the row, the manager refused, `-4.5` stayed |
| **B** | Code always trims edge spaces and empties only-spaces cells, whatever the AI says about them | Gapminder round 11: 20 country names had a space, and the AI set the flag aside |

### Versions and steps

| Version | A | B | Code |
|---|---|---|---|
| **old** | no | no | tag `before-ab` |
| **a** | yes | no | tag `after-a` |
| **ab** (the new version) | yes | yes | tag `after-ab` |

| Step | What | Calls | Tokens (from the Qwen run) |
|---|---|---|---|
| 0 | Trial: 3 calls on county sales with the spare seed 99 | 3 | about 10,000 |
| 1 | **old** and the free code on the 12 messy tables (rounds 11 to 13) | 36 | about 123,000 |
| 2 | Build A, then **a** on the same 12 tables | 24 | about 93,000 |
| 3 | Build B, then **ab** on the same 12 tables, with the replies saved in step 2 | 0 | 0 |
| 4 | Final check: **old** and **ab** on 12 new messy tables (rounds 14 to 16, never used). **a** is scored too, free, from the replies of **ab** | 48 | about 186,000 |
| | **Total** | **111** | **about 412,000** |

The new messy tables are the same four clean tables with newly planted mistakes.

### The model

- Every AI answer in the eval comes from `deepseek-v4.1-flash-1017` (user, 2026-12-26). The free quota of `qwen4-max` is nearly used up; this model has 1,000,000 free tokens with stop-on-exhaust on, **until 2027-01-17**. All runs finish before that day: a second model halfway would spoil the comparison.
- Limit: **130 calls and 500,000 tokens**, over all steps. At either limit the run stops and asks. After steps 0 to 4, 19 calls are left for retries, which is less than one more run of 12 tables: a second try at A's prompt needs a new yes.
- The app keeps `qwen4-max`. Only the eval changes, through `QWEN_MODEL`.
- Alibaba's docs list strict `json_schema` for this model, but one page names only the Beijing region and our key is for Singapore. The trial settles it. If it fails, stop and ask: a looser answer format would be another harness.

### Only one thing changes per comparison

| Compare | Stays the same | Shows |
|---|---|---|
| old on Qwen (done) and old on DeepSeek | Harness | The model |
| old, a and ab, all on DeepSeek | Model | The harness (A, then B) |
| Our system and the free code, both on DeepSeek | Model | Our harness against almost none |

Never compared: old on Qwen with ab on DeepSeek. Every result names its model and its version. The baseline is old on DeepSeek, not the 71.8% from Qwen.

### Decided before any score is seen

| When | Rule |
|---|---|
| After step 1 | **A stays** if the AI again proposes to delete rows for negative numbers and the manager refuses it. **B stays** if any flag for spaces or only-spaces cells goes unfixed. If not, stop and ask the user |
| Steps 2 and 3 | The simple rules' scores are the same in old, a and ab. If not, the harness moved: stop |
| Final check: did it get better? | With the careful manager, ab finds more than old in **each** of the 3 rounds, and good cells broken is at most 0.1 point higher than old |
| Final check: PRD goal 1 | With the careful manager, ab finds more than the simple rules and breaks no more good cells than they do |
| A's risk | Count the real negatives in county sales (returns) that ab emptied. Reported whatever it is |

PRD goal 2 (less damage than free code) is judged on rounds 11 to 13 only: the free code does not run on the new rounds.

### Build rules (on top of rules 1 to 23)

| # | Rule | Why |
|---|---|---|
| 24 | Each version has its own folder: `runs/eval-deepseek/old`, `a` and `ab`. It holds the model's name, and a run with another model is refused. One call count for all three | A saved reply does not say which model gave it. In `runs/eval-full` a DeepSeek run would silently play Qwen's replies |
| 25 | `runs/eval-full` and its limit of 60 stay as they are | It is the Qwen "before", and its tests pin 60 |
| 26 | Each version is asked anew, also the Inspector, although A does not change its question | The full size the user asked for. It also shows how much the AI's answers move by themselves |
| 27 | The careful manager, the scoring, the planting and the simple rules do not change | The same ruler for every version |
| 28 | The new prompt text names no table, column or number from the eval, and is final before step 2 | No tuning on the test |
| 29 | Nobody makes or looks at rounds 14 to 16 before step 4, except a free check that planting works | They must be new to everyone who builds |

### A: how it is built

A ninth operation, `empty_cells_where`: column, operator (`==`, `!=`, `<`, `<=`, `>`, `>=`) and value. The cells where it holds become missing.

- It waits for a yes like any other fix ("Would empty 20 cells (1.33%)"). The careful manager's 5% rule covers it with no change.
- It runs after `drop_rows_where` and before `cap_outliers`. The other way round, the limit turns `-4.5` into another number first, and the condition no longer matches.
- `planner_v2.txt` is `planner_v1.txt` with two changes (v1 stays as it is):
  - in the list: "empty_cells_where: make the cells of one column missing where a condition holds; the rest of each row stays. Needs column, operator (==, !=, <, <=, >, >=) and value. < <= > >= need a number or date column."
  - in the rules: "When a value cannot be right and nothing shows the true one, empty the cell with empty_cells_where. Use drop_rows_where only when the whole row is wrong, or for rows the question cannot use (next rule). Skip a value that may be real."
- Expected side effect: the AI may also empty extreme numbers it used to pull in. "Softened" goes down and "emptied" goes up; "found" stays the same.

### B: how it is built

A plain function that runs right after the Planner, inside `planner_step`, so the app, the re-clean and the eval all get it.

- For every column the rules flagged for edge spaces or only-spaces cells, the plan ends with one trim or one empty-the-blanks fix. Code adds what is missing, under ids of its own (`C1`, `C2`), and those run by themselves.
- A trim the AI kept stays as it is: it already runs by itself. An only-spaces fix from the AI becomes code's. A right fix on a flag the AI set aside is taken over by code, so nobody is asked twice.
- It must not change a prompt or a reply schema. Then the replies saved in step 2 still fit, and step 3 costs nothing. (Doing it before the profile would change what the AI and the free code see.)
- `is_lossless` and the rule for other dismissed flags stay as they are.
- **What the user sees:** only-spaces cells are emptied without a Yes/No card, and shown under "Runs by itself". ADR-0013 changes for these two kinds of flag.

### Task order

```
T44 eval folders, model check, limits → tag before-ab
→ T45 trial, then old + free code (39 calls)            → STOP: are A and B still right?
→ T46 build A, record replies → medium review → tag after-a → T47 run a (24 calls)
→ T48 build B → tag after-ab → score ab (0 calls)       → STOP: look together
→ T49 final check (48 calls) → T50 write-up             → STOP: look together
```

### Sessions

Here A, B and C are sessions, not the improvements with the same letters.

| Session | Model | Job |
|---|---|---|
| **A**, planning | Opus | Talks with the user, does every paid run and the write-up. No code |
| **B**, one new build session for T44, T46 and T48 | Sonnet | Builds, tests, commits, runs its own `/code-review low` on T44 and T48, and fixes what a review finds |
| **C**, one fresh review session, once | Sonnet | One `/code-review medium` when T44 and T46 are done. Only reads, then reports to A |

```
B builds T44, own low review, fixes             → A: T45
B builds T46 → C medium on T44 and T46 → B fixes → A: T47
B builds T48, own low review, fixes             → A: scores ab, then T49 and T50
```

- A fresh review session comes once per phase, not once per task (user, 2026-12-26). It comes before T47, because a bug in A found later would waste 24 calls. It covers the changes in `src/` and `eval/` since commit `79bfaea`. T46 gets no low review, because the medium one follows at once.
- The medium review before the PR covers only what changed in `src/` and `app/` after the tag `after-a`.
- A starts B and C and keeps them linked, because it needs their results. Not the old build session of T30 to T42: it is linked to an old planning session and could wake that one.
- All work in this folder on `m7-eval`, one at a time: `runs/` is not in git and exists only here. B and C are idle while A runs anything, above all during T49, when A switches to an older tag.

### Needs the user's yes (1 to 3: yes, 2026-12-26)

| # | What | Why | Recommended |
|---|---|---|---|
| 1 | `tests/test_planner.py:392`: `planner_v1` becomes `planner_v2` | The test names the prompt file in use | Yes |
| 2 | Record the Planner's saved test replies again (`tests/replies/recorded/`), with `qwen4-max`: 3 calls if the plans come out the same, at most 20 calls and 80,000 tokens | A new operation changes the reply schema, so the saved replies are stale. These tests cover the app, which runs on Qwen; about 164,000 free tokens are left. Not counted in the 130 | Yes |
| 3 | `tests/test_live_chat.py` keeps saved replies that still fit, as `tests/test_live.py` does | Today it asks all 9 again. It is the recorder, not a check | Yes |
| 4 | Any number pinned in `test_recorded.py` or `test_recorded_chat.py` that moves after recording | A new real answer may differ | Shown line by line when it happens |

Any other existing test that turns red: stop and ask.

### The write-up

`eval/results/improvement-run.md`: old, a and ab side by side, Qwen against DeepSeek for the old version, mistakes followed by hand, limits, and a section **"Is our harness the limit?"** (user, 2026-12-26), per type of mistake:

| With another model | Likely limit |
|---|---|
| Free code gets better, ours does not | Our harness |
| Neither gets better | What we show the AI (both see the same summary), or the test itself |
| Both get better | The model |

Only a hint: two models, and DeepSeek Flash may not be the stronger one.

### Risks

| Risk | What we do |
|---|---|
| The model ignores "thinking off" and uses far more tokens | The trial compares its output tokens with Qwen's. Far more: stop and ask |
| A empties real negatives (returns) | Counted in every run. The prompt says to skip a value that may be real |
| DeepSeek makes other mistakes than Qwen | The rule after step 1 |
| Three rounds are few | The "each of the 3 rounds" rule, and the results say so |
| The free quota ends on 2027-01-17 | Runs go before other M7 work |

### Not in this plan

Showing our AI some rows (C), a stronger model such as Opus 5.6, and ab on Qwen. Each is decided after the results.

## Later, not in this plan

Each gets its own talk:

- **Real mess:** the hospital table's mistakes turned out to be planted too, so choose again; beers is not checked yet.
- **Question test** (InfiAgent-DABench) and **ranking words** ("most", "smallest").
- **Not answered yet:** measuring that the proposed `Quantity` fix varies from run to run. The full run does not cover it: each messy table is asked about once.

---

# Plan: milestone 6, chat and the app

Source: [M6 intent and grill decisions in prd.md](../prd.md#milestone-6-intent-confirmed-2026-12-17), [ADR-0009](../adr/0009-llm-sees-summaries-only.md), [ADR-0016](../adr/0016-chat-is-a-router-loop-over-a-fixed-tool-set.md), [ADR-0017](../adr/0017-qwen-writes-read-only-sql-and-sees-summaries.md). Tasks: [todo.md](todo.md). Milestone 5 is merged (PR #6, `c457399`); its plan is in git history.

## Overview

```
uv run eda-agent samples/online_retail_5k.csv --chat
What do you want to find out? (Enter to skip) which countries buy the most?
→ the M5 pipeline (approve with y/n/note) → Report: runs/<time>/report.html
Ask a follow-up: now just France, by month
✓ ... (checked findings)   Chart: runs/<time>/followups/1/chart.html
Ask a follow-up: add
Added to the report.
Ask a follow-up: which customers will leave?
This needs different cleaning: drop 1,454 rows with no CustomerID. Redo? [y/n]
```

The app (Streamlit) and the report restyle come last, after the UI design talk (parked by the user, 2026-12-17). Everything before that is built and checked through the terminal chat.

## Build rules

Settled in the interview and grill (2026-12-17). Rules that follow from them:

| # | Rule | Why |
|---|---|---|
| 1 | Step bodies leave `build_graph`: plain functions in `steps.py` (state in, dict out, config and sender passed in). `graph.py` only wires them; only `approve` (the `interrupt()`) stays in `graph.py`. | Handoff; first M6 check |
| 2 | Files never collide: a follow-up writes to `<run>/followups/<n>/`; a re-clean writes a new attempt folder `<run>/attempt_<n>/` that reuses the input `data.parquet`. The first report is never overwritten by the chat itself; only `add` re-renders the report the chat reads, by the user's choice (T10, 2026-12-19). | Advisor; handoff |
| 3 | Every totals row carries `n`, the rows behind it, computed by code. Qwen gets a masked copy: rows with `n` < 5 are hidden, and code hides more when the Total minus the shown rows would reveal one hidden row. The user, `insights.json` and the report keep the full table. Claims are checked against the masked copy, so a claim on a hidden row is dropped even if the number is right. | ADR-0009 |
| 4 | A table with nothing hidden is written to Qwen the same as before. (Every cleaned profile loses its min and max, so the chart and insight recordings went stale anyway: 6 paid calls in T3.) | Keeps paid re-recording small |
| 5 | The router reply is flat (ADR-0003): `tool` (`chart`, `sql`, `reclean`, `cant_do`) plus every field, `''` when unused. Its `<data>`: cleaned profile, cleaning summary, the last 5 messages (what was typed, the tool and its settings). Never rows, never a table Qwen was not already sent masked. | ADR-0016 |
| 6 | One chat message = one graph invoke: `router → tool → END`. Memory lives in the checkpointer under the chat's `thread_id`. | ADR-0016 |
| 7 | A counting wrapper around the sender stops a message at 8 Qwen calls: "This took too many steps. Try a simpler question." | Grill Q11 |
| 8 | Can't do saves what was typed and the reason to `<run>/cant_do.jsonl`. | Grill Q3 |
| 9 | Re-clean: inspector and planner run again with the new question; code compares the new plan with the decisions already made. Same operation (kind, column, settings, and the number code computes for a fill or a cap) keeps its decision; new or changed destructive ones go to the approval pause; dropped ones are listed. Then clean from the input into a new attempt folder, chart, totals, insight, report. The terminal asks one `Redo? [y/n]` that lists the changes; only `y` or `yes` is a yes, and `y` approves what was proposed and restores nothing (T9, user, 2026-12-19). The app asks card by card instead (user, 2026-12-23): each new fix gets Yes / No, and each fix that ran before but the new plan left out gets "Keep this fix?" (with the first run's count, under a new id `K<n>`; not offered when the new plan replaces it on the same column). Answers that change nothing redo nothing and spend no Qwen call. | Grill Q1 |
| 10 | SQL locks per ADR-0017: only the cleaned table, no file access, read-only, one statement, 10 seconds (most queries: see ADR-0017, "Known limit"). Settings are checked against the DuckDB 2.0 docs, never taken from memory. Threat tests use a temp file, never `.env`. | ADR-0017 |
| 11 | Terminal chat is a flag, `eda-agent <csv> --chat`, not a subcommand: a subcommand would break `eda-agent sample.csv`. (Changes the PRD's `eda-agent chat <csv>`.) Inside: `add`, `quit`, y/n approvals; charts are saved as HTML files and their path printed. | Grill Q7; `test_cli` |
| 12 | Default `pytest` stays free: hand-written saved replies for the router; the `/verify` skill gets a scripted terminal-chat step. | CLAUDE.md |

## Task order

```
T1 steps without the graph ─► T2 SQL lockdown spike ─► T3 rows behind every number (leak fix)
   ─► T4 router agent ─► T5 chat graph: Chart + Can't do + cap ─► T6 terminal chat (--chat)
   ─► Checkpoint A ─► T7 SQL tool ─► T8 plan diff ─► T9 re-clean tool ─► T10 add to report
   ─► Checkpoint B (paid run, with OK) ─► UI design talk ─► T11+ app and report restyle ─► docs, PR
```

T2 comes second because it is the biggest unknown: if DuckDB cannot be locked down, ADR-0017 changes before anything builds on it.

## Tests that may change (needs your OK)

| Test | Why |
|---|---|
| `test_graph.py` | T1 moves the step bodies; expected results stay the same |
| `test_tables.py`, `test_check.py`, `test_insight.py` | T3 adds `n` to every row and the masked copy |
| `test_recorded.py` | T3 may make a recorded reply stale where a row is now hidden (re-record is paid) |
| `test_cli.py` | T6 adds `--chat` and the opening question |
| `test_report.py` | T10 adds a Follow-ups section |

## Paid Qwen calls (needs your OK when we get there)

- After T3: re-record the recorded replies that went stale (only if a row is hidden in them).
- Checkpoint B (done 2026-12-19, 9 calls): one scripted chat on the sample (a chart follow-up, a SQL follow-up, a re-clean) to record router replies and check the shape.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| DuckDB 2.0 cannot block file reads or switch settings back on | High | T2 spike first; if it fails, back to the user before ADR-0017 is built on |
| No native query timeout | Med | interrupt the connection from a timer; tested in T2 |
| Qwen picks the wrong tool or writes broken SQL | Med | checked reply, one retry, then Can't do; Checkpoint B shows how often |
| Hiding small groups empties daily lines or histograms on small data | Med | open question 1 |
| Re-clean costs about a full run | Low | 8-call cap; only when the router flags it |

## Open questions (answer before the task that needs it)

1. **Answered 2026-12-17/18:** hide them, and hide whole histograms from Qwen for now ([ADR-0009](../adr/0009-llm-sees-summaries-only.md)). Was: are histogram bins and line time steps with fewer than 5 rows hidden too? A daily line on the sample could lose many points.
2. **Answered 2026-12-18:** hide after cleaning only; the Inspector and Planner keep the full profile. Was: the profile already sends min, max and, for columns with 20 values or fewer, every value with its count. A max salary is one person's value. Same 5-row rule there?
3. **Answered 2026-12-17** (Qwen picks the rows, code counts: [ADR-0017](../adr/0017-qwen-writes-read-only-sql-and-sees-summaries.md)). Was: how an SQL result becomes a table code can check and count. A query can return any number of columns, and "code adds its own count" means code must know the query's grouping. T2 tries designs (for example, code wraps Qwen's query and does the grouping itself); the pick comes back to you.

## Phase 4: the app and the report restyle (planned 2026-12-21)

Source: [PRD, App UI intent](../prd.md#app-ui-intent-confirmed-2026-12-21), [ADR-0018](../adr/0018-worth-showing-is-a-code-rule-at-draw-time.md), [architecture, App](../architecture.md#app). Tasks: [todo.md](todo.md) T11 to T21. Nothing is built until the user says go, one task at a time.

```
uv run streamlit run app/main.py
→ upload samples/online_retail_5k.csv, type "which countries buy the most?"
→ CSV preview; station map: Upload ✓ ─ Issues ✓ ─ Plan ✓ ─ [Approve: waiting for you]
→ one form: a y/n per fix, "Approve fixes"
→ ✓ United Kingdom bought the most: 42,845 units
  AI decided   Planned 3 fixes for your question
  You decided  Approved 3
  Code checked 79 rows removed, as planned
  AI decided   Picked 3 charts
  Code checked 3 claims ✓, 1 dropped
→ charts with their claims under them; before and after data; chat box; downloads
```

### Build rules

| # | Rule | Why |
|---|---|---|
| 13 | Nothing new reaches Qwen. Plain axis names, worth-showing notes and the trail are made at draw or report time. `ChartSpec`, its title, `measure_name` and every prompt's `<data>` stay the same. Each task that touches charts checks that `pytest tests/test_recorded.py tests/test_recorded_chat.py` still passes (no stale reply). | No paid re-record; ADR-0018 |
| 14 | The worth-showing check reads the full totals table, not Qwen's masked copy. Total and Others never count as groups; (missing) does, because it is drawn. | A 2-row country hidden from Qwen is still a real group |
| 15 | The app and `report.html` share pieces: template parts for the text, one figure function for the charts. `app/` holds no pipeline logic and no second copy of the report's look. | The download matches the screen |
| 16 | Streamlit and LangGraph features (showing HTML, `st.plotly_chart`, `AppTest`, the graph's stream mode) are checked against the current docs before use, with the URL in a code comment. | `source-driven-development` |
| 17 | Look: calm lab report, light, one accent color, no gradients, glow, emoji icons or identical card grids. `frontend-design` writes the plan before code; `unslop` audits after; `dataviz` checks every chart and runs its palette validator. | User, 2026-12-21 |
| 18 | One chat graph per chat; SQL rows come from `result.csv`, never from the chat state. | Handoff known limit 5 |
| 19 | Reviews stay cheap. After each task: `/code-review low` on that task's commit, in the same session. Once before the PR: one fresh session runs one `/code-review medium` on `src/` and `app/` only, with a short brief and no doc tour. No `review-2axis`, no subagents, no manual pass before it, no `high` or `max` unless the user asks; the "matches the plan?" check is done against `todo.md` by the building session. | The M6 final review took the user's 5-hour limit from 2% to 73%: three passes over one diff, two review subagents (about 128k and 147k tokens) |

### Task order

```
T11 skills in ─► T12 design plan ─► T13 spike: shared pieces in Streamlit (C or A)
   ─► T14 figure + chart fixes ─► T15 worth-showing check ─► T16 report pieces, trail, restyle
   ─► T17 cleaner keeps input row numbers ─► T18 chat ready for the app
   ─► T19 app: upload, preview, station map, approval ─► T20 app: results, before/after, downloads
   ─► T21 app: chat ─► Checkpoint C (audit, /verify, review with the user) ─► docs, PR
```

T13 comes early because it is the biggest unknown: if Streamlit cannot show the report's pieces without a box, T16 and T20 use the framed report instead.

### Tests that may change (needs your OK, task by task)

Shop-door sign: when the shop opens, its "not open yet" sign has to go. A test that pinned the old look is that sign. I ask before touching each one; a new behaviour gets a new test file.

| Test | Why |
|---|---|
| `test_draw.py` | T14: the y-axis title is a plain display name, not `sum of Quantity`; bars start at 0 and carry values |
| `test_report.py` | T16: the restyle and claims under their chart change the page's structure |
| `test_report_followups.py` | T16: the Follow-ups section is restyled |
| `test_chat_sql.py` | T18: SQL rows move from the chat state's `reply` to `result.csv` |
| `test_cli.py`, `test_chat_cli_add.py` | T16: they read `report.html` and may pin old headings or order |
| `.claude/skills/verify/SKILL.md` step 3 | T16: it checks report sections by name and order ("Dropped claims is last"); claims under their chart change that |

### Paid Qwen calls

None needed. Optional at Checkpoint C, with the user's OK: one real run of the app on the sample.

### Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Streamlit strips scripts from shown HTML, so shared pieces fail | Med | T13 spike first; fallback is the framed report (A) |
| A chart change reaches a prompt and recordings go stale | Med | Rule 13; recorded tests in every chart task's check |
| The approval pause and `st.rerun()` lose state between reruns | Med | One form, one resume (the pause already takes the whole list); `AppTest` covers it |
| The sample has only 2 days, so the line rule is never seen on it | Low | T15 adds a small generated file with more days in `tests/fixtures/` |

## Phase 6: the new look (planned 2026-12-23)

Source: the user's pick of the Stitch designs, [`docs/design-stitch/`](../design-stitch/) (`upload.html`, `approve.html`, `run-results.html`, `design-system.md`). Tasks: [todo.md](todo.md) T22 to T29. Nothing is built until the user says go, one task at a time.

Only the look changes. How the app cleans, checks and answers stays the same, and nothing new reaches Qwen (rule 13).

### Build rules

| # | Rule | Why |
|---|---|---|
| 20 | The Stitch files are the target for look, not for words. Text and numbers come from the app. | Stitch made some text up |
| 21 | Rule 17's "calm lab report" look and `design.md` are replaced by the Stitch look: cards, tinted tags, slate teal, mono for numbers. ADR-0020 records it and amends ADR-0019. Light only stays. | The user's choice, 2026-12-23 |
| 22 | Two style files. Shared parts stay in `style.html.j2`, every rule under `.lab` (a test checks it). Styles for Streamlit's own widgets go in an app-only file, each rule under a container key (`.st-key-...`). | `report.html` must not carry app styles; ADR-0019 |
| 23 | `report.html` gets the same new look in one column. It must read well offline, so it falls back to system fonts. | App and download share parts (rule 15) |
| 24 | Keep Streamlit's real widgets and restyle them. Yes / No stays `st.radio` with nothing picked, made to look like two buttons. Qwen's words stay in `st.text`. | Existing tests and safety: Qwen's text is never HTML or markdown |
| 25 | Keep headings, `class="answer"`, `class="claim"`, the station classes and the download labels. | Fewer existing tests to touch |
| 26 | `AppTest` cannot see styles. Every task is checked by pytest and by a screenshot on saved replies next to the Stitch picture. | A green test can hide a broken page |
| 27 | Code is written on Sonnet: in a Sonnet session directly, or by a Sonnet subagent if the main session runs Opus. | User, 2026-12-23 |

### Design check before coding (2026-12-23)

`frontend-design` and `unslop` criteria on the three pictures; the user took all 5 changes, and they are in the saved designs:

1. Approve: the picked Yes or No gets a dark fill and a `✓`.
2. Approve: severity reads "Medium issue" on a grey tag; amber only means "You decided" or "waiting for you".
3. Approve: impact in the future, "Would remove 79 rows (1.58%)", "Will trim 962 cells". The 962 is counted before duplicates are removed; Results says 948, after.
4. Results: the three numbers are "Rows 5,000 → 4,921", "Cells trimmed 948", "Claims 1 checked, 1 dropped".
5. Upload: under the heading, "AI suggests fixes. You approve the risky ones. Code checks the numbers."

Stitch's words in "How this was made", the dropped claim and the chat are partly wrong: use the app's own lines (rule 20). A SQL table keeps the app's note that code checked how many rows it lists, not each value. `unslop` runs again on the real app in T29; Impeccable stays out (`THIRD_PARTY.md`).

### What will differ from the pictures

| Picture | App | Why |
|---|---|---|
| "0 of 2 answered" counts live; the button is grey until all are answered | The button always works; pressing it early says "Answer every fix first." | Inside a Streamlit form, clicks reach the code only on submit. Without the form, every click reruns the page |
| Chat stays put while you scroll | Works (T22): it stays put and has its own scroll; the question box sits at its bottom edge. Under 640 px it scrolls with the page | Our own CSS |
| Icons from Google | Plain `✓` and numbers | Works offline, no download |
| The chat column has one width | A "Chat width" slider, starting at 3:2 (the picture's 2:1 cut a chart title at 1024 px) | The user's choice, 2026-12-23: a normal Streamlit control, not a drag line |
| Three separate screens | One page: the upload card folds to a "New file" row after Run | The card is hidden by CSS, not removed: a widget that is not drawn loses its value |

### T22 trial results (2026-12-23)

Scratch copy of `app/main.py` outside the repo, Streamlit 1.68.0, saved replies, 1440 and 1024 px wide.

| Question | Answer | What the build does |
|---|---|---|
| Chat column stays put | Yes. `div:has(> .st-key-side)` gets `position: sticky` and a max height. Sticky on `.st-key-side` itself would do nothing: its wrapper is only as tall as it is | T27. If the selector breaks, the chat should just scroll with the page (expected, not tried) |
| `st.chat_input` in a column | Drawn inline after the last answer, so below the fold once there is one. Sticky `bottom: 0` on its wrapper (uses `data-testid="stChatInput"`) keeps it in view | T27 |
| Chart and table width | At 2:1 with Streamlit's side margins the column is 259 px at 1024: a chat chart's title is cut off. At 3:2 with 2rem margins: 354 px (1024, the same chart title fits), 520 px (1440) | The user picked a width slider, starting at 3:2. Longer titles may still be cut: T27 checks |
| 8-column, 10-row SQL table | Readable if cells do not wrap (363 px tall, scrolls sideways in its own box). Wrapped, it is 1023 px tall | T27: no wrap in the chat column |
| Yes / No as two buttons | Yes: dark fill and `✓` before submit, nothing picked at first, Tab / Space / arrows work, focus ring, answers reach `plan.json` | T25. Uses `data-testid="stRadioOption"` |
| Fold after Run, file kept | Yes: hidden by CSS during the run, the uploader keeps its file. No "New file" while a run or a re-clean is working (with real Qwen maybe a minute); it comes back when it pauses or ends. So a click cannot cut a paid run short. A chat answer hides it too (T27), with the width slider and "Add to report". The button sits at the right of the top bar, as in the picture. "New file" resets and gives the uploader a new key; a second file then ran with nothing carried over | T24 |
| Own fonts | Yes: `static/` next to `app/main.py`, `enableStaticServing`, `[[theme.fontFaces]]`, tried with a Windows `.ttf` | T23. `.lab` sets its own `font-family`, so `style.html.j2` must name the fonts too; `headingFont` does not reach the app's current headings, which are `.lab` HTML |

Selectors that depend on Streamlit's page structure (pinned 1.68.0): `div:has(> .st-key-side)`, the `stChatInput` wrapper, `stRadioOption` and the rule that hides its dot, `.stMainBlockContainer`. The last is not under a container key, which rule 22 asks for: write it as `.stMainBlockContainer:has(.st-key-...)` (tried, works).

Docs read: <https://docs.streamlit.io/develop/api-reference/chat/st.chat_input>, <https://docs.streamlit.io/develop/concepts/configuration/serving-static-files> (other file types than the ones it knows are sent as plain bytes; a `.ttf` still loaded), <https://docs.streamlit.io/develop/concepts/architecture/widget-behavior>. The site shows 1.69.0; the repo pins 1.68.0.

### Task order

```
T22 trial (thrown away) ─► T23 colors, fonts, top bar, steps ─► T24 Upload ─► T25 Approve
   ─► Checkpoint D (user looks) ─► T26 Results ─► T27 chat and downloads column
   ─► T28 the states with no picture ─► T29 final check ─► PR when the user says so
```

### Tests that may change (needs your OK, task by task)

| Test | Why |
|---|---|
| `test_app.py`, `test_app_chat.py`, `test_app_clarity.py`, `test_app_reclean.py`, `test_app_redo_heading.py`, `test_app_review.py`, `test_chart_toolbar.py`, `test_counts_table.py`, and `/verify`'s own steps | T25: the button they press is renamed from "Approve fixes" to "Send answers" |
| `test_draw_look.py` | T26: it holds the old chart colors |

### Downloads (needs your OK in T23)

Three free fonts, Space Grotesk, Geist and Geist Mono, saved in the repo so the app needs no internet. Source, license and size are shown before downloading.

### Paid Qwen calls

None. Everything is built and checked on saved replies.

### Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Our CSS depends on Streamlit's inner page structure, which can change | Med | Streamlit is pinned to 1.68.0; use `.st-key-...` and theme settings first; few inner selectors |
| Folding the upload card loses the file or the second run | Med | T22 tries it; existing second-run test in `test_app.py` |
| The right column is too narrow for a chart or SQL table | Med | T22 tries both; tables scroll sideways |
| New colors fail for color-blind readers | Med | T23 re-runs the `dataviz` validator; a tag always has words |
