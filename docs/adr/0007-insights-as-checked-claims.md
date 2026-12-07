---
status: accepted
date: 2026-12-02
---

# Insights are structured claims that code recomputes

The Insight agent returns claims shaped `{text, metric, columns, value, filter}`. Code recomputes each value; unsupported claims are dropped or flagged before the report. No reviewed tool checks its own insights for made-up numbers, and deterministic checking beats an LLM judge, which tends to give the same score to everything.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#judge-the-pipeline-on-injected-errors-it-must-find-and-fix).
