# agentic-ai-eda

An agentic pipeline that automates exploratory data analysis, built around cleaning that is **gated, verified and measured**: an LLM proposes whitelisted cleaning operations, a human approves the risky ones, code re-profiles the data to check each change, and an evaluation on injected errors measures the result.

> **Status:** work in progress. Milestone 2 of 8: a CSV goes in and a profile report comes out. No LLM calls yet, so the report has no issues, cleaning, charts or insights.

## Run it

Needs [uv](https://docs.astral.sh/uv/). No API key.

```
uv sync
uv run eda-agent samples/online_retail_5k.csv
```

It prints the path of the report, in a new folder under `runs/`. Input must be a UTF-8 CSV with a header row.

## Docs

- [Product requirements](docs/prd.md): what it does and why
- [Architecture](docs/architecture.md): pipeline, modules, data flow
- [Decisions](docs/adr/): one ADR per design choice
- [Research report](docs/research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md): prior art and stack risks behind the decisions

## Stack

Python 3.12 · uv · LangGraph · Qwen API · DuckDB · Plotly · Streamlit
