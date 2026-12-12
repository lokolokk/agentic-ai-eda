# Architecture

**Core rule:** the LLM decides, code computes. The LLM sees summaries, never raw rows, and every LLM output is validated before code acts on it.

## Built so far (milestone 2)

- **Runs:** `uv run eda-agent <file.csv>` (or `python -m eda_agent`) writes `runs/<date_time>/` with `data.parquet`, `profile.json` and `report.html`.
- **Real:** ingest (DuckDB, UTF-8 CSV only), profile (DuckDB stats only; fg-data-profiling comes later), report (Jinja2, auto-escaped, in `templates/`).
- **Stubs:** the 4 agents return empty answers and make no LLM call.
- **Not built:** Approve, Clean, Verify, `llm.py`, `config.py`, `prompts/`, `app/`, `eval/`.
- **Graph:** a straight line with no checkpointer. The profile step's node is `profiler`, because a node cannot share its name with a state key.

The rest of this document describes the finished design.

## Pipeline

```mermaid
flowchart TD
    A[Ingest] --> B[Profile]
    B --> C[Inspector agent]
    C --> D[Planner agent]
    D --> E{{Approve: human}}
    E --> F[Clean]
    F --> G[Verify]
    G --> H[Chart agent]
    H --> I[Insight agent]
    I --> J[Report]
```

| Step | Kind | File | In → out |
|---|---|---|---|
| Ingest | stage | `stages/ingest.py` | uploaded file → Parquet + column types (encoding, delimiter and types detected) |
| Profile | stage | `stages/profile.py` | Parquet → `Profile` (fg-data-profiling + DuckDB stats) |
| Inspector | agent | `agents/inspector.py` | `Profile` + rule-based flags → ranked, explained `Issue` list |
| Plan | agent | `agents/planner.py` | issues → `CleaningPlan` of whitelisted operations (validated JSON) |
| Approve | graph node | `graph.py` | plan → user decision per operation (`interrupt()`) |
| Clean | stage | `stages/clean.py` | Parquet + approved operations → cleaned Parquet |
| Verify | stage | `stages/verify.py` | before/after profiles → per-operation diff, out-of-scope changes flagged |
| Charts | agent | `agents/chart.py` | profile → `ChartSpec` list, rendered by trusted Plotly code |
| Insights | agent | `agents/insight.py` | profile → `Claim` list; each value recomputed, unsupported claims dropped |
| Report | stage | `stages/report.py` | everything → HTML report, cleaned data, cleaning log, reproduction script |

- **Agents** (4) call the LLM. Each has its own name, prompt file and role. Their tests replay recorded LLM replies.
- **Stages** (5) are plain code: data in, data out. No LLM calls, no LangGraph imports, so each is testable alone.
- There is no "coder" agent. Code that runs on the data is always ours; the "LLM writes free code" style exists only as an eval baseline.

## Modules

```
src/eda_agent/
├── config.py       # settings from env vars (API key, base URL, model)
├── llm.py          # the ONLY place that calls Qwen; validate + retry; logs model, prompt version, tokens, cost
├── schemas.py      # Pydantic: Profile, Issue, CleaningPlan, ChartSpec, Claim
├── prompts/        # prompt text files, versioned
├── agents/         # inspector, planner, chart, insight (LLM)
├── stages/         # ingest, profile, clean, verify, report (plain code)
├── templates/      # report HTML template
├── cli.py          # the eda-agent command (__main__.py runs it too)
└── graph.py        # LangGraph wiring only
app/                # Streamlit app: no pipeline logic
eval/               # injected-error evaluation (real Qwen, run manually)
tests/              # pytest; tests/replies/ holds saved Qwen replies
```

## Data flow

- Data lives on disk as Parquet, keyed by run. Graph state holds the **path** and small summaries, never a DataFrame (checkpointers serialize state at every step).
- The LLM receives profiles and issue summaries. Column names and sample values are delimited, truncated and marked as data.
- Every LLM reply is parsed into a Pydantic model. A failed parse is retried with the error message.
- The approved plan is exported as a JSON list of operations plus a standalone pandas/DuckDB script.

## App

Single wizard page (`app/main.py`): upload → working → approve → results. The compiled graph and checkpointer live in `st.cache_resource`; the run's `thread_id` lives in `st.session_state`; the app calls `st.rerun()` after each graph step. `app/demo.py` holds the public-demo limits (row cap, call caps, sample dataset).

## Evaluation

`eval/` injects known errors (seeded, each logged) into clean tables, runs the pipeline and scores detection, repair and collateral damage against two baselines (rules-only, LLM-writes-free-code). Raha hospital and beers act as a real-error control. See [ADR-0011](adr/0011-evaluate-on-injected-errors.md).

## Testing

- Default `pytest`: fast, free, no API key. Agent tests replay saved Qwen reply texts (one JSON file per call, no URLs or headers) and hand-written fake replies for odd cases.
- `pytest -m live`: real Qwen calls, run by hand.
- CI on every PR: ruff, pytest, gitleaks.

Decisions behind this design: [docs/adr/](adr/).
