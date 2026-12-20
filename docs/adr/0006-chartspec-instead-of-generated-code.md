---
status: accepted
date: 2026-12-02
updated: 2026-12-15
---

# Charts from a validated ChartSpec, never LLM-written code

> Partly superseded by [ADR-0017](0017-qwen-writes-read-only-sql-and-sees-summaries.md) (2026-12-17): the chat agent may write read-only SQL. Charts stay specs, and Qwen still never writes Python.

The Chart agent fills a `ChartSpec` from a fixed menu (bar, line, histogram; group or time step, measure, optionally times a second number column, sum/count/mean, top 10 at most, one filter, log scale; 2026-12-15). Code validates it against the real column types and trusted Plotly code renders it, with DuckDB doing the aggregation first. Running LLM-written code in-process is not a security boundary: a prompt-injected CSV could make it read the API key, and Community Cloud offers no Docker sandbox. The spec keeps the validate-and-retry loop and makes chart validity easy to measure.

## Considered options

- **Generate and run plotting code in-process:** rejected; secret leakage via prompt injection.
- **Run generated code in a remote sandbox (E2B, Modal):** rejected for the app; adds latency and cost, sends data out, and exposes credits to anonymous visitors.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#in-process-exec-on-a-public-demo-can-leak-the-api-key).
