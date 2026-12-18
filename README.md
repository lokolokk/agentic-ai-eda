# agentic-ai-eda

An agentic pipeline that automates exploratory data analysis, built around cleaning that is **gated, verified and measured**: an LLM proposes whitelisted cleaning operations, a human approves the risky ones, code compares every cell it changed to check each change, and an evaluation on injected errors measures the result.

> **Status:** work in progress. Milestone 5 of 8: Qwen lists the issues in a CSV and proposes whitelisted fixes, you approve the risky ones, and code applies them to a copy and checks every cell it touched. Then Qwen picks charts and writes insights, code computes every number, and a claim whose numbers do not match is dropped. The app with a chat mode comes next (milestone 6).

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
- `--chat` asks what you want to find out first, and after the report keeps asking `Ask a follow-up:`. Type `quit` to end it. Each answer prints its checked claims and a `Chart:` path under `followups/`.
- No key? Play saved replies instead (free): set `EDA_AGENT_REPLIES=tests/replies/sample` and add `--yes`.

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

The report opens with the answer and the checked findings, then the charts (they load Plotly from the web), the data and cleaning details, and the dropped claims. Code checks the numbers in a claim, not words like "most" or "highest".

The report's Cleaning section shows planned vs actual for each fix. `⚠ more than planned` means an earlier fix left more for it to change (for example blank cells became missing, and then a drop removed them too). A fix in red was undone because it changed something outside its job. Input must be a UTF-8 CSV with a header row. In `cleaned.csv` the values are the same but the text may be written differently: in the sample, a `UnitPrice` of `18` comes out as `18.0`.

## Docs

- [Product requirements](docs/prd.md): what it does and why
- [Architecture](docs/architecture.md): pipeline, modules, data flow
- [Decisions](docs/adr/): one ADR per design choice
- [Research report](docs/research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md): prior art and stack risks behind the decisions

## Stack

Python 3.12 · uv · LangGraph · Qwen API · DuckDB · Plotly · Streamlit
