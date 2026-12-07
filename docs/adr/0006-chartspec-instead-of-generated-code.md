---
status: accepted
date: 2026-12-02
---

# Charts from a validated ChartSpec, never LLM-written code

The Chart agent fills a `ChartSpec` (chart type, x, y, color, aggregation, bins, log scales, sample size). Code validates it against the real column types and trusted Plotly code renders it, with DuckDB doing the aggregation first. Running LLM-written code in-process is not a security boundary: a prompt-injected CSV could make it read the API key, and Community Cloud offers no Docker sandbox. The spec keeps the validate-and-retry loop and makes chart validity easy to measure.

## Considered options

- **Generate and run plotting code in-process:** rejected; secret leakage via prompt injection.
- **Run generated code in a remote sandbox (E2B, Modal):** rejected for the app; adds latency and cost, sends data out, and exposes credits to anonymous visitors.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#in-process-exec-on-a-public-demo-can-leak-the-api-key).
