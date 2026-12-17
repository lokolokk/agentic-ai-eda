---
status: accepted
date: 2026-12-02
updated: 2026-12-17
---

# The LLM sees summaries only; data in prompts is delimited

Only profiles, issue summaries and the totals tables code computes (ADR-0015) go to the LLM, never raw rows. A table grouped by a near-unique column, such as mean salary by id, has one row per group, so its values would be single rows' values (gap found 2026-12-17). Closed in M6: code counts the rows in every group of a totals table or SQL result, and a group with fewer than 5 rows is hidden from the LLM, never from the user. The same rule covers the chat agent's SQL tool. When the Total minus the shown groups would reveal a single hidden group, code hides more (the subtraction leak). This is small-cell suppression as used in health and government statistics; the LLM analytics products checked on 2026-12-17 (Snowflake, Databricks, Power BI, Salesforce) send schema and samples under zero-retention terms and document no such floor, so this is stricter than usual. Known limit: the rule looks at one result at a time, so two results that differ by one row reveal that row by subtraction. The cost: the LLM cannot answer one-row questions such as "the biggest single order". Column names and sample values are delimited, truncated and marked as data in every prompt. This answers privacy objections to uploading data and limits prompt injection through cell values or column names.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#in-process-exec-on-a-public-demo-can-leak-the-api-key).
