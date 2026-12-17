---
status: accepted
date: 2026-12-02
updated: 2026-12-17
---

# The LLM sees summaries only; data in prompts is delimited

Only profiles, issue summaries and the totals tables code computes (ADR-0015) go to the LLM, never raw rows. Known gap (found 2026-12-17, to close before the repo goes public): a table grouped by a near-unique column, such as mean salary by id, has one row per group, so its values are single rows' values. Column names and sample values are delimited, truncated and marked as data in every prompt. This answers privacy objections to uploading data and limits prompt injection through cell values or column names.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#in-process-exec-on-a-public-demo-can-leak-the-api-key).
