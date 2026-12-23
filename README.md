# agentic-ai-eda

An agentic pipeline that automates exploratory data analysis, built around cleaning that is **gated, verified and measured**: an LLM proposes whitelisted cleaning operations, a human approves the risky ones, code compares every cell it changed to check each change, and an evaluation on injected errors measures the result.

> **Status:** work in progress. Milestone 6 of 8: Qwen lists the issues in a CSV and proposes whitelisted fixes, you approve the risky ones, and code applies them to a copy and checks every cell it touched. Then Qwen picks charts and writes insights, code computes every number, and a claim whose numbers do not match is dropped. After the report you can chat in the terminal (`--chat`). The Streamlit app and the report restyle come after a UI design talk; the evaluation on injected errors is milestone 7.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and a Qwen API key (copy `.env.example` to `.env` and fill it in).

```
uv sync
uv run --env-file .env eda-agent samples/online_retail_5k.csv --question "which products sell the most?"
```

It asks y/n/note for each fix that needs approval:

```
drop 79 duplicate rows   -> 79 rows (1.58%)   y/n/note:
```

- `--question` is optional. It changes which issues and fixes come first, and it gets an answer at the top of the report.
- `--yes` approves every proposed fix and restores nothing, so it works without a terminal. Without a terminal and without `--yes` it stops before any Qwen call.
- Ctrl+C stops with one line and keeps the files already written.
- `--chat` asks what you want to find out first, and after the report keeps asking `Ask a follow-up:`. Type `quit` to end it. A router picks one tool per message:
  - **Chart**: prints the checked claims (`✓ ...`) and a `Chart:` path under `followups/<n>/`.
  - **SQL** ("how many customers bought twice?"): Qwen writes one read-only query that returns row numbers. Code runs it, counts the rows and checks the claim. Any other result is shown to you only, with the first rows on screen and all of them in `followups/<n>/result.csv` (a text cell that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet does not run it).
  - **Re-clean** ("drop the rows with no customer"): Qwen plans the cleaning again, you see only what changes and answer one `Redo? [y/n]` (only `y` or `yes` is a yes, even with `--yes`). A `y` cleans the input again into `attempt_<n>/` with its own report, and the chat reads that from then on.
  - **Can't do**: one line saying why; the message is saved in `cant_do.jsonl`.
  - `add` puts the answer on screen into the report the chat reads, as a plain Follow-ups section (`followups.json` lists them). One message costs at most 8 Qwen calls.
- No key? Play saved replies instead (free): set `EDA_AGENT_REPLIES=tests/replies/sample` and add `--yes`. For a chat, use `tests/replies/chat_sql` (a SQL answer), `chat_sample` (a chart) or `chat_reclean`.
- A local model: `llm.py` speaks the OpenAI-style chat API, and so does Ollama, so a local model can stand in for Qwen by changing `QWEN_BASE_URL` and `QWEN_MODEL` in `.env`. This is a later option and not tested yet. The small-group rule stays either way: groups under 5 rows are hidden from the model ([PRD](docs/prd.md)).

After your answers it cleans a copy of the data and prints where it went:

```
Cleaned: runs/2026-12-16_113316/cleaned.csv (4,909 rows, 4 applied, 0 undone)
Answer: By units sold (sum of Quantity), WORLD WAR 2 GLIDERS ASSTD DESIGNS is the best-selling product with 2976 units.
Report: runs/2026-12-16_113316/report.html (5 findings, 5 charts, 0 dropped)
```

The new folder under `runs/` holds:

- `data.parquet`: your input, never changed.
- `cleaned.csv` and `cleaned.parquet`: the cleaned data.
- `cleaning_log.json`: each fix, what the prompt said (planned) and what it did (actual).
- `insights.json`: every table behind the charts, and every claim, kept or dropped with what code found.
- `plan.json`, `profile.json`, `profile_clean.json`, `llm_log.jsonl`, `report.html`.

In the chat, a SQL question looks like this (saved replies, `--yes`):

```
Ask a follow-up: how many customers bought twice?
✓ 33 customers bought on two or more invoices.
33 rows (first 10), all in runs/2026-12-20_003752/followups/1/result.csv
InvoiceNo | StockCode | Description | ...
Ask a follow-up: add
Added to the report: runs/2026-12-20_003752/report.html (1 follow-up)
```

The report opens with the answer, then a five-line trail (AI decided, You decided, Code checked), then the charts (they load Plotly from the web) with each chart's checked claims right under it, the data and cleaning details, and the dropped claims that belong to no chart. Code checks the numbers in a claim, not words like "most" or "highest".

The report's Cleaning section shows planned vs actual for each fix. `⚠ more than planned` means an earlier fix left more for it to change (for example blank cells became missing, and then a drop removed them too). A fix in red was undone because it changed something outside its job. Input must be a UTF-8 CSV with a header row. In `cleaned.csv` the values are the same but the text may be written differently: in the sample, a `UnitPrice` of `18` comes out as `18.0`.

## The app

```
uv run --env-file .env streamlit run app/main.py
```

A one-page app: upload a CSV (or use the sample) and see its size and first rows, watch eight numbered steps as the agent runs, answer one card for each risky fix (fixes that lose no data are listed beside them), then read the answer with its three numbers, the trail, the charts with their claims and what cleaning changed (the changed cells with what they were). The column on the right holds the follow-up chat (Chart, SQL, Re-clean, asking about each changed fix before it redoes anything, "Add to report"), a "Chat width" slider, and the downloads of `cleaned.csv` and `report.html`. The page says which mode it is in under the steps.

- **Real Qwen** (the default; the app reads the settings only if you pass `--env-file`): every run costs money, about 5 or 6 calls on the sample.
- **Free demo on a real past run:** play the answers recorded from real Qwen (PowerShell):

  ```
  $env:EDA_AGENT_REPLIES = "tests/replies/recorded/sample_chat"; uv run streamlit run app/main.py
  ```

  Pick the sample file, Run, answer the one fix `Yes`, then ask `which countries buy the most?`, `which customers bought on more than one invoice?` and `which customers will leave?` (on the `Redo?` cards answer `Yes`, then "Yes, redo the cleaning"). Only those three messages are recorded. Afterwards `Remove-Item Env:EDA_AGENT_REPLIES`. The hand-written folders (`tests/replies/sample`, `chat_sample`, ...) are for tests: their numbers are made up and one claim is wrong on purpose.

## Docs

- [Product requirements](docs/prd.md): what it does and why
- [Architecture](docs/architecture.md): pipeline, modules, data flow
- [Decisions](docs/adr/): one ADR per design choice
- [Research report](docs/research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md): prior art and stack risks behind the decisions

## Stack

Python 3.12 · uv · LangGraph · Qwen API · DuckDB · Plotly · Streamlit
