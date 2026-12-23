---
name: verify
description: Check that a change really works before calling it done. Runs cheap checks first (ruff, then pytest), then uses the app like a user (pipeline on the sample CSV, report comes out). Use before saying a task is done, before committing a step, and before opening a PR.
---

# Verify

Run the checks in order. Stop at the first failure, fix it, and start again from step 1.

## 1. Lint and format (seconds)

```
uv run ruff check .
uv run ruff format --check .
```

## 2. Tests (seconds)

```
uv run pytest -q
```

Default tests use hand-written fake replies and saved reply files (`tests/replies/`), so they need no API key and cost nothing.
Do not run `pytest -m live` here: live tests hit the paid API and run only when the user asks.

## 3. Use it like a user (real run)

Run the pipeline on the sample CSV, answering from the hand-written saved replies. It needs no API key and costs nothing. (Not the recorded ones: they go stale when a prompt changes, and re-recording is paid. `tests/test_recorded.py` already replays those.)

```
EDA_AGENT_REPLIES=tests/replies/sample uv run eda-agent samples/online_retail_5k.csv --yes
```

(PowerShell: `$env:EDA_AGENT_REPLIES="tests/replies/sample"; uv run eda-agent samples/online_retail_5k.csv --yes; Remove-Item Env:EDA_AGENT_REPLIES`. Always unset it: left set, it makes real runs play these replies. The command prints "Using saved replies" when it is on.)

It passes only if all of these hold:

- Exit code 0, and it prints `Report: runs/<date_time>/report.html (4 findings, 3 charts, 1 dropped)` as its last line. There is no `Answer:` line without a question.
- Run it again with `--question "which countries buy the most?"`: it prints `Answer: United Kingdom bought the most: 42845 units.` between the `Cleaned:` and `Report:` lines, and the `Report:` line ends `(3 findings, 3 charts, 1 dropped)`. (The saved answer has no `✓` in the line; the report adds it.)
- It prints `Cleaned: runs/<date_time>/cleaned.csv (4,909 rows, 3 applied, 0 undone)` just before the `Report:` line.
- That run folder holds `data.parquet`, `llm_log.jsonl`, `plan.json`, `profile.json`, `cleaned.parquet`, `cleaned.csv`, `cleaned_rows.parquet`, `cleaning_log.json`, `profile_clean.json`, `insights.json` and `report.html`.
- `cleaned.parquet` and `cleaned.csv` are byte for byte the same as before `cleaned_rows.parquet` existed (sha256 of the first starts `7b99d608`, of the csv `3549154c`).
- `profile.json` says `rows` 5000 and `duplicate_rows` 79 (the input is never changed).
- `profile_clean.json` says `rows` 4909 and `duplicate_rows` 0. By hand in DuckDB: 4,921 distinct rows, minus 12 with `UnitPrice` 0. `--yes` on the saved replies approves drop duplicates and that drop (the negative-quantity drop stays dismissed) and trims `Description` on its own.
- `cleaning_log.json` lists 3 operations, all `applied`, none `undone`.
- `insights.json` holds 3 charts (`charts` is 3) and 4 tables; its 5 claims are 4 kept and 1 dropped (Norway: it wrote 75, the table says 73). By hand in DuckDB on the cleaned rows: United Kingdom 42,845 of 45,712 units, 93.73%.
- `report.html` has one table row for each of the 8 columns in the first table (under `Columns`, in a folded `Show the column table`). Its Cleaning section shows `5,000 rows → 4,909 rows`. With `--question`, the page opens with `Your question`, then the answer line (`✓ United Kingdom bought the most...`), then `How this was made`: 5 trail lines with tags in this order: `AI decided` (Found 5 issues and planned 4 fixes), `You decided` (Approved 2 of 3), `Code checked` (3 of 3 fixes applied, as planned (5,000 → 4,909 rows)), `AI decided` (Picked 3 charts), `Code checked` (4 claims ✓, 1 dropped). Then `Charts` has 3 charts, each with its checked claims right under it (`✓ United Kingdom is 93.73% of all 45712 units sold.` under chart 1, the REGENCY CAKESTAND claim under chart 2, `✓ On 2010-12-01 there were 3054 order lines.` under chart 3); there is no `Key findings` heading anywhere. plotly.js is loaded once (`cdn.plot.ly` appears once). Chart 3 (`Order lines per day`) is 2 bars with `Code checked: Only 2 days of data, so this compares the days.` under it. The Columns, Issues, Cleaning plan and Cleaning sections follow, and `Dropped claims` is last with the Norway claim (it cites an extra table, not a chart) and "Code found: value 75 does not match: found 73". A dropped claim that cites a chart shows instead as `✗ Dropped: ...` under that chart. Without `--question` there is no answer line and the trail line says "planned 4 fixes" without "for your question". The sections must not say "Not built yet".

### 3b. The terminal chat (scripted)

The saved replies in `tests/replies/chat_sample` (the sample's replies plus a router reply and a second insight reply), with the typed lines piped in: an empty first line skips the opening question, then one follow-up, then `quit`. Piped, the prompts print without a line break, so the first line of output starts after the prompt text.

```
printf '\nunits per day in the UK\nquit\n' | EDA_AGENT_REPLIES=tests/replies/chat_sample uv run eda-agent samples/online_retail_5k.csv --yes --chat
```

(PowerShell: `$env:EDA_AGENT_REPLIES="tests/replies/chat_sample"; "`nunits per day in the UK`nquit" | uv run eda-agent samples/online_retail_5k.csv --yes --chat; Remove-Item Env:EDA_AGENT_REPLIES`.)

It passes only if all of these hold:

- Exit code 0, and the usual `Cleaned:` and `Report:` lines come first (`4 findings, 3 charts, 1 dropped`).
- After the `Ask a follow-up:` prompt it prints exactly these lines, then asks again and ends on `quit`:
  - `✓ On 2010-12-01 the United Kingdom had 2895 order lines.`
  - `✓ 2010-12-01 was the busiest day for the United Kingdom: 2895 order lines.`
  - `1 claim dropped: the numbers could not be confirmed` (the saved reply says 1900 for 2010-12-02; the cleaned rows have 1851)
  - `Chart: runs/<date_time>/followups/1/chart.html`
- `followups/1/` holds `chart.html`, `insights.json` and `llm_log.jsonl`. The run's own `insights.json` is byte for byte the one from step 3, and its `report.html` differs only in plotly's random chart ids.
- By hand in DuckDB on the cleaned rows: the United Kingdom has 2,895 order lines on 2010-12-01 and 1,851 on 2010-12-02.

### 3c. The terminal chat, a SQL follow-up (scripted)

Same as 3b with `tests/replies/chat_sql` (its router reply picks `sql`).

```
printf '\nwhich customers bought on more than one invoice?\nquit\n' | EDA_AGENT_REPLIES=tests/replies/chat_sql uv run eda-agent samples/online_retail_5k.csv --yes --chat
```

It passes only if, after the `Ask a follow-up:` prompt, it prints `✓ 33 customers bought on two or more invoices.`, then `33 rows (first 10), all in runs/<date_time>/followups/1/result.csv`, a header line and 10 rows, and no `Chart:` line. `followups/1/` holds `insights.json`, `llm_log.jsonl` and `result.csv` (34 lines). By hand in DuckDB on the cleaned rows: 33 customers with a CustomerID have 2 or more distinct invoices.

The other SQL path (a result that is not a list of rows): `printf '\norder lines per country\nquit\n' | EDA_AGENT_REPLIES=tests/replies/chat_sql_full uv run eda-agent samples/online_retail_5k.csv --yes --chat` prints `The AI did not see this result: code cannot count the rows behind it.`, `7 rows, all in .../followups/1/result.csv`, then `Country | order_lines`, `United Kingdom | 4746`, `Norway | 73` and so on; no `Can't answer`, no `Chart:`.

### 3d. The terminal chat, a re-clean (scripted)

The saved replies in `tests/replies/chat_reclean` on the tiny file (6 rows, so the real hiding rule hides most of it). The typed lines: no opening question, the follow-up, `y` to `Redo?`, `quit`.

```
printf '\nwhich customers will leave?\ny\nquit\n' | EDA_AGENT_REPLIES=tests/replies/chat_reclean uv run eda-agent tests/fixtures/tiny.csv --yes --chat
```

It passes only if, after the first run's lines, it prints `This needs different cleaning:`, `  new: drop rows where CustomerID is missing -> 2 rows (33.33%)` (and no "no longer planned" line: the first run's Quantity < 0 step never ran), then after `Redo? [y/n]` the lines `Cleaned: runs/<date_time>/attempt_1/cleaned.csv (3 rows, 2 applied, 0 undone)`, `Answer: no checked answer` (HOLDER has 1 row, so the AI never saw it) and `Report: runs/<date_time>/attempt_1/report.html (0 findings, 3 charts, 1 dropped)`. With `n` it prints `Nothing was redone. Your cleaning and report stay as they were.` and no `attempt_1` folder exists. The first run's `report.html` is unchanged either way. By hand in DuckDB: 3 rows are left (MUG 6, no name 4, HOLDER 12) and the units add up to 22.

### 3e. The terminal chat, add to report (scripted)

Same replies as 3b, then `add`.

```
printf '\nunits per day in the UK\nadd\nquit\n' | EDA_AGENT_REPLIES=tests/replies/chat_sample uv run eda-agent samples/online_retail_5k.csv --yes --chat
```

It passes only if, after the chart lines of 3b, it prints `Added to the report: runs/<date_time>/report.html (1 follow-up)`. That folder then holds `followups.json` (`{"folders": ["followups/1"]}`), and `report.html` has a `Follow-ups` section with `units per day in the UK`, the two `✓` lines and a fourth chart (4 `plotly-graph-div`). Typing `add` twice prints `Already in the report.` the second time; typing it first prints `Nothing to add yet: ask a question first.`

### 3f. The app (scripted, then by eye)

```
uv run pytest tests/test_app.py -q
```

It runs the app's script with Streamlit's AppTest on the saved `tests/replies/sample` replies, free. It passes only if: the first screen has a disabled `Run`; "Use the sample file" enables it; a run stops at one form with 3 questions (two `Apply this fix?`, one `Restore and apply?`) with nothing chosen; submitting with one unanswered shows `Answer every fix first.` and writes no `plan.json`; answering all, with a note on the restore, makes `plan.json` hold those answers with `source: "you"` and a `report.html`; and the station map is one row (`Approve` waiting at the pause). After a finished run (the two fixes yes, the restore no, a question typed) the page holds the `✓ United Kingdom bought the most: 42845 units.` answer, `How this was made` with the three tags, the 3 charts with their claims, `Code checked: Only 2 days of data...` under chart 3, `Before and after` (`5,000 rows → 4,909 rows. 948 cells changed in 948 rows; 91 rows removed.`), `Dropped claims` with the Norway claim, and the two download buttons; no `st.html` body holds a `plotly-graph-div`. `uv run pytest tests/test_app_chat.py -q` covers the chat the same way on `chat_sample` (a chart answer with `✓ On 2010-12-01 ... 2895 order lines.` twice and `1 claim dropped`, `Add to report` putting a Follow-ups section and a 4th chart in `report.html`), `chat_sql` (`✓ 33 customers...`, `33 rows (first 10)`, 10 table rows) and `chat_reclean` on `tiny.csv` (`Redo?` as a card per changed fix, then `Send answers` and `Cancel`; `3 rows, 2 applied, 0 undone` after yes, `Nothing was redone.` after no). `uv run pytest tests/test_app_reclean.py -q`: after Run the page scrolls to the station map (`tests/test_app_scroll.py`); after yes the top of the page and both downloads are the `attempt_1` ones, after no they stay the first run's. By eye, ask `units per day in the UK` on the `chat_sample` replies: a short map `Router, Chart, Claims check`, two `✓` lines, `Code checked: Only 2 days of data...`, 2 bars and two tagged lines. Do not click the download buttons while testing: they start a real download.

Under the steps, the page says `Saved replies from <folder>: no Qwen calls, free.` (or `Real Qwen: every run costs money.` without the variable). Free demo on real recorded answers: `EDA_AGENT_REPLIES=tests/replies/recorded/sample_chat` (the README, "The app", lists its 3 messages). By eye, from the repo root (the config is read from `.streamlit/` there): `EDA_AGENT_REPLIES=tests/replies/sample uv run streamlit run app/main.py --server.headless true --server.port 8599`, open http://localhost:8599, click `Use the sample file` (a row says `5,000 rows, 8 columns`, then `First 10 rows`) then `Run`: the upload card and preview fold, `New file` appears at the top right once it pauses, the stations light one by one and stop on `Approve` (amber), there are 3 cards (duplicates, `UnitPrice == 0`, and `Quantity < 0` marked `AI set this aside`) and a `Runs by itself` card, answering `Yes` to the first two and `No` to the restore, then `Send answers`, ends with 8 `✓` stations, the chat and both downloads in a right column with a `Chat width` slider, `Done. The report is runs/<name>/report.html` and the results; the download buttons start a download and do not reset the page. Stop the server and unset `EDA_AGENT_REPLIES` afterwards.

A real run against Qwen is paid: do it only when the user asks (checkpoint C and before the PR).

## Rules

- Report each step as passed, failed (with the output) or skipped (with the reason). Never say "done" if a step failed or was skipped without saying so.
- Never edit, loosen or delete a test to make it pass. If the test looks wrong, stop and ask.
- Three failed fix attempts on the same check: stop, report what you tried, and ask.
