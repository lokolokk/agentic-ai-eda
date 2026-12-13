# agentic-ai-eda

An agentic pipeline that automates exploratory data analysis, built around cleaning that is **gated, verified and measured**: an LLM proposes whitelisted cleaning operations, a human approves the risky ones, code re-profiles the data to check each change, and an evaluation on injected errors measures the result.

> **Status:** work in progress. Milestone 3 of 8: Qwen lists the issues in a CSV and proposes whitelisted fixes, you approve the risky ones, and the report shows the plan. The data is not changed yet (milestone 4).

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

It prints the path of the report, in a new folder under `runs/`. `plan.json` in that folder holds the operations, their size and your decisions. Input must be a UTF-8 CSV with a header row.

## Docs

- [Product requirements](docs/prd.md): what it does and why
- [Architecture](docs/architecture.md): pipeline, modules, data flow
- [Decisions](docs/adr/): one ADR per design choice
- [Research report](docs/research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md): prior art and stack risks behind the decisions

## Stack

Python 3.12 · uv · LangGraph · Qwen API · DuckDB · Plotly · Streamlit
