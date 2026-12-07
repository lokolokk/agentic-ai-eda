# Product requirements

## Problem

Exploratory data analysis (EDA) starts with the same chores every time: load the file, profile it, find the problems, clean them, chart the data and write up what it shows. LLM agents can automate this, but the popular ones either only report on the data or change it with little oversight. When an agent cleans data, nobody checks whether the cleaning was right, and no widely used tool measures how often it is wrong.

## Goal

An agentic EDA pipeline whose cleaning is **gated, verified and measured**:

- **Gated:** every destructive change waits for a human to approve it.
- **Verified:** code re-profiles the data after each change and flags changes that went further than they should.
- **Measured:** an evaluation on datasets with known, injected errors reports how many errors the pipeline finds and fixes, and how many clean cells it damages.

## Users

- **Data analyst:** uploads a table and wants a trustworthy cleaned dataset and an EDA report, without hand-writing the cleaning code.
- **Portfolio reviewer (recruiter, engineer):** wants to see how an LLM is kept safe and how its output is checked. The docs, ADRs and eval results are part of the product.

## What it does

1. Upload a table (CSV, Excel, Parquet or SQL query result).
2. The pipeline profiles it and lists the data-quality issues it found, ranked and explained.
3. It proposes a cleaning plan made of whitelisted operations.
4. Lossless fixes (trim whitespace, parse types and dates) apply on their own. Destructive fixes (drop duplicates, impute, merge categories, cap outliers) wait for the user to approve or reject each one.
5. Code applies the approved operations, re-profiles, and shows what each one changed.
6. The pipeline draws charts and writes insights. Every number in an insight is recomputed, and unsupported claims are dropped.
7. The user downloads an HTML report, the cleaned dataset, the cleaning log, and a standalone script that reproduces the cleaning without the LLM.

## Scope

In scope:

- Tables only. Date and free-text columns are handled as column types.
- Small to medium data: up to about 10M rows locally, about 1 to 2M rows on the public demo.
- A single-page Streamlit app: upload, working, approve, results.
- An `eval/` harness with baselines and published results.

Out of scope:

- Images, documents, nested JSON or other non-tabular data.
- Modelling or prediction.
- Repairing semantic or functional-dependency errors (for example, a wrong city for a zip code). The whitelisted operations cannot express them; the eval reports this limit per error type.
- Running LLM-written code in the app.

## Success

- On the injected-error eval, the LLM pipeline beats a rules-only baseline on detection recall **without** damaging more clean cells.
- It does better than an "LLM writes free pandas code" baseline on collateral damage.
- Results are reported as mean ± std over 3 seeds, per error type, under both an auto-approve and a rule-based reject policy.
- A visitor can run the public demo end to end on a sample dataset and get a report.

## Constraints

- LLM: Qwen API (Singapore region), OpenAI-compatible. Model name comes from config.
- The LLM sees summaries, never raw rows.
- Public demo: Streamlit Community Cloud (about 2.7 GB RAM, sleeps after 12 hours idle). It uses the owner's API key with per-visitor and global daily call caps.

## Milestones

A living plan: 1 setup ✓, 2 skeleton (no LLM), 3 LLM brain (triage, planner, approval), 4 cleaning (apply, re-profile, verify), 5 charts and insights, 6 app (repo goes public), 7 eval, 8 polish and deploy.

### Milestone 2 intent (confirmed 2026-12-07)

- **Outcome:** `uv run eda-agent samples/online_retail_5k.csv` runs ingest → profile → 4 stub agents → report, wired in LangGraph.
- **User:** the developer while building, plus `/verify` and CI.
- **Why now:** build and test the pipeline's wiring first with stub agents. M3 to M5 swap in real agents and add new steps (Approve, Clean, Verify) without rebuilding what works.
- **Success:** a run writes `runs/<date_time>/` with `data.parquet`, `profile.json` and `report.html`. The report has one row per column and a "not built yet" note per agent section. `/verify` passes all 3 steps.
- **Constraint:** profile with DuckDB only (fg-data-profiling comes later, see ADR-0001). No LLM calls. Stub agents return empty lists.
- **Out of scope:** fg-data-profiling, cleaning, charts, real agents, the Streamlit app, and Excel, Parquet or SQL input (CSV only).

Background research: [research report](research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md). Decisions: [docs/adr/](adr/).
