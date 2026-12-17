---
status: accepted
date: 2026-12-02
updated: 2026-12-17
---

# Insights are structured claims that code recomputes

The Insight agent returns claims shaped `{kind, table, group, value, text, answer}`: a claim cites one row of one table code computed (ADR-0015), and `kind` is `total`, `share` or `top`. Code recomputes each value; unsupported claims are dropped or flagged before the report. No reviewed tool checks its own insights for made-up numbers, and deterministic checking beats an LLM judge, which tends to give the same score to everything.

The agent sees only the profile (ADR-0009), so it cannot know a grouped total such as sales by country. It first asks code for totals from a fixed form (sum, count, mean, grouped and filtered), reads the small table code returns, and then writes its claims from those numbers. Code still recomputes every claim. Dropped claims are shown at the bottom of the report with the number code found, so the check is visible. A claim on a column whose fix was undone is kept, with a ⚠ note.

## Considered options

- **The LLM guesses values from the profile, code checks** (the first reading of this ADR): rejected on 2026-12-15. It cannot see grouped totals, so most claims would be dropped.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#judge-the-pipeline-on-injected-errors-it-must-find-and-fix).
