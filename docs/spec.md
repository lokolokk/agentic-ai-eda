# Agentic EDA: project spec

Portfolio project. An agentic pipeline that automates exploratory data analysis, built around **cleaning that is approved, verified and measured**.

Research behind these decisions: [research report](research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md).

## Decisions

| Area | Decision |
|---|---|
| Purpose | Portfolio project |
| LLM | Qwen API, OpenAI-compatible |
| Interface | Streamlit |
| Data | Tables only (CSV, Excel, Parquet, SQL). Dates and free text are handled as column types. Small to medium size. |
| Cleaning autonomy | Lossless fixes apply automatically. Destructive fixes need user approval. |

## Pipeline

1. **Ingest:** load the file, detect encoding and delimiter, infer types, save as Parquet.
2. **Profile (no LLM):** fg-data-profiling plus DuckDB stats.
3. **Triage:** rule-based flags, then the LLM ranks and explains them.
4. **Plan:** the LLM proposes cleaning operations from a whitelist, as validated JSON.
5. **Approve:** pause until the user approves or rejects each operation.
6. **Apply and verify:** code applies each operation, re-profiles, and flags any operation that changed more than it should have.
7. **Charts:** the LLM fills a `ChartSpec`. Trusted Plotly code renders it.
8. **Insights:** the LLM writes structured claims. Each number is recomputed, and unsupported claims are dropped.
9. **Output:** HTML report, cleaned dataset, cleaning log, and a standalone script that reproduces the cleaning.

**Core rule:** the LLM decides and code computes. The LLM sees summaries, never raw rows.

## The 12 adopted design changes

1. **Profiling:** use `fg-data-profiling` (`import data_profiling`), not the frozen `ydata-profiling`. Compute core stats in DuckDB.
2. **Model config:**
   - Default `qwen3.7-plus`, `qwen3.8-flash` for evaluation sweeps, `qwen4-max` as the ceiling.
   - `ChatOpenAI` with Chat Completions, `extra_body={"enable_thinking": False}`, `max_retries=3`.
   - Base URL and API key (Singapore region) come from env vars.
   - Never pass `reasoning=` and never use the Responses API.
3. **Cleaning-plan schema:**
   - A flat Pydantic model with `op: Literal[...]` plus typed params.
   - No `oneOf`, `uniqueItems` or `patternProperties`, and no `max_tokens` cap.
   - Validate the output and retry with the error message.
   - Never use `tool_choice="required"`.
4. **Approval wiring:**
   - The plan is generated in its own node. The approval node only calls `interrupt()` and returns the decision.
   - The graph and checkpointer live in `st.cache_resource`, and `thread_id` lives in `session_state`. Call `st.rerun()` after each invoke.
   - Graph state holds the Parquet path, not the DataFrame.
   - Pin the LangGraph version.
5. **Verification:** after each approved operation, re-profile and diff. Flag operations whose diff goes beyond their declared scope. Include the diff in the report.
6. **Charts:** a `ChartSpec` DSL validated against column types and rendered by trusted Plotly, with DuckDB pre-aggregation. No in-process execution of LLM-written code.
7. **Insights:** claims use the shape `{text, metric, columns, value, filter}`. Each is recomputed, and unsupported claims are dropped or flagged.
8. **Reproducibility:**
   - Export the approved plan as a JSON list of operations, plus a standalone pandas/DuckDB script that reproduces the cleaning without the LLM.
   - Log the model ID, prompt version, date, tokens and cost.
9. **Privacy and prompt safety:** only summaries go to the LLM. Column names and sample values are delimited and truncated, and treated as data.
10. **Hosting:**
    - The public demo is capped at about 1 to 2M rows and 200 MB.
    - Users can bring their own key, and calls are capped per session.
    - Document the 12-hour sleep. Full-scale runs happen locally.
11. **Evaluation:** an `eval/` folder containing:
    - a seeded error injector
    - two baselines: rules-only, and the LLM writing unconstrained code
    - the Raha hospital and beers datasets as a real-error control
    - a slice of 50 to 100 questions from InfiAgent-DABench
    - two approval policies: auto-approve, and reject by rule
    - results as mean ± std over 3 seeds
12. **Framing:** pitch it as "gated, verified, measured cleaning", not "multi-agent EDA". Keep stage functions framework-free, so LangGraph is a stated trade-off.

## To verify early

- Whether the Singapore region supports strict `json_schema` (Alibaba's docs contradict each other). Settle it with a single test call.
