# agentic-ai-eda

An agentic pipeline that automates exploratory data analysis, built around cleaning that is **gated, verified and measured**: an LLM proposes whitelisted cleaning operations, a human approves the risky ones, code compares every cell it changed to check each change, and an evaluation on injected errors measures the result.

> **Status:** work in progress. Milestone 4 of 8: Qwen lists the issues in a CSV and proposes whitelisted fixes, you approve the risky ones, and code applies them to a copy, checks every cell it touched and shows what each fix changed. Charts and insights come next (milestone 5).

## Run it

Needs [uv](https://docs.astral.sh/uv/) and a Qwen API key (copy `.env.example` to `.env` and fill it in).

```
uv sync
uv run --env-file .env eda-agent samples/online_retail_5k.csv --question "which countries buy the most?"
```

It asks y/n/note for each fix that needs approval:

```
drop 79 duplicate rows   -> 79 rows (1.58%)   y/n/note:
```

- `--question` is optional. For now it only changes which issues and fixes come first.
- `--yes` approves every proposed fix and restores nothing, so it works without a terminal. Without a terminal and without `--yes` it stops before any Qwen call.
- Ctrl+C stops with one line and keeps the files already written.
- No key? Play saved replies instead (free): set `EDA_AGENT_REPLIES=tests/replies/sample` and add `--yes`.

After your answers it cleans a copy of the data and prints where it went:

```
Cleaned: runs/2026-12-14_172536/cleaned.csv (4,909 rows, 3 applied, 0 undone)
Report: runs/2026-12-14_172536/report.html
```

The new folder under `runs/` holds:

- `data.parquet`: your input, never changed.
- `cleaned.csv` and `cleaned.parquet`: the cleaned data.
- `cleaning_log.json`: each fix, what the prompt said (planned) and what it did (actual).
- `plan.json`, `profile.json`, `profile_clean.json`, `llm_log.jsonl`, `report.html`.

The report's Cleaning section shows planned vs actual for each fix. `⚠ more than planned` means an earlier fix left more for it to change (for example blank cells became missing, and then a drop removed them too). A fix in red was undone because it changed something outside its job. Input must be a UTF-8 CSV with a header row. In `cleaned.csv` the values are the same but the text may be written differently: in the sample, a `UnitPrice` of `18` comes out as `18.0`.

## Docs

- [Product requirements](docs/prd.md): what it does and why
- [Architecture](docs/architecture.md): pipeline, modules, data flow
- [Decisions](docs/adr/): one ADR per design choice
- [Research report](docs/research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md): prior art and stack risks behind the decisions

## Stack

Python 3.12 · uv · LangGraph · Qwen API · DuckDB · Plotly · Streamlit
