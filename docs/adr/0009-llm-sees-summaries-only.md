---
status: accepted
date: 2026-12-02
---

# The LLM sees summaries only; data in prompts is delimited

Only profiles and issue summaries go to the LLM, never raw rows. Column names and sample values are delimited, truncated and marked as data in every prompt. This answers privacy objections to uploading data and limits prompt injection through cell values or column names.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#in-process-exec-on-a-public-demo-can-leak-the-api-key).
