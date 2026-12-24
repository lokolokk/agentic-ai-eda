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
