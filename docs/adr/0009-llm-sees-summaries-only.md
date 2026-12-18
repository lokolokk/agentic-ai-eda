---
status: accepted
date: 2026-12-02
updated: 2026-12-17
---

# The LLM sees summaries only; data in prompts is delimited

Only profiles, issue summaries and the totals tables code computes (ADR-0015) go to the LLM, never raw rows. A table grouped by a near-unique column, such as mean salary by id, has one row per group, so its values would be single rows' values (gap found 2026-12-17). Closed in M6: code counts the rows in every group of a totals table or SQL result, and a group with fewer than 5 rows is hidden from the LLM, never from the user. The same rule covers the chat agent's SQL tool. When the Total minus the shown groups would reveal a single hidden group, code hides more (the subtraction leak). This is small-cell suppression as used in health and government statistics; the LLM analytics products checked on 2026-12-17 (Snowflake, Databricks, Power BI, Salesforce) send schema and samples under zero-retention terms and document no such floor, so this is stricter than usual. Known limit: the rule looks at one result at a time, so two results that differ by one row reveal that row by subtraction. The cost: the LLM cannot answer one-row questions such as "the biggest single order". Column names and sample values are delimited, truncated and marked as data in every prompt. This answers privacy objections to uploading data and limits prompt injection through cell values or column names.

How it is built (M6 T3, `stages/mask.py`; user decisions 2026-12-17/18):

- **Every totals row carries `n`**, the rows behind its number, counted by code. A sum or mean counts the rows that have a number, so 6 rows with 1 salary are one row. A row with no `n` is hidden.
- **Subtraction:** the Total minus the shown rows is what the hidden rows add up to. If that is 1 to 4 rows, code hides more: the Others row first, else the shown group with the fewest rows, until the rest is 0 or 5 or more rows. (Sample, sales by country: Netherlands has 2 rows, so Australia's 14 go too.)
- **Histograms are hidden from Qwen whole** (user, 2026-12-18, kept after the paid run: Qwen picked 2 of 6 histogram charts on the sample and wrote no claim about one, in 4 runs). With 20 equal bars, any shown bar gives the column's smallest and largest value away. A safe version with rounded bars and no edges is possible later.
- **Profiles go through the same rule after cleaning** (chart and insight agents, later the router): the smallest and largest value, shortest and longest text, and the mean when fewer than 5 rows have a number are hidden, and so are values and shapes with fewer than 5 rows. The Inspector and Planner still get the full profile, because they have to find the rare typos. So Qwen does see rare values once, while cleaning.
- **Claims** about a hidden row are dropped ("hidden from the AI: fewer than 5 rows behind it"). A kept claim is checked against the full table too, so a hidden group cannot be bigger than the one called top.
- Known limits: the column meanings in the cleaning notes are Qwen's own words from the cleaning step, when it saw the full profile, and are passed on as they are (the "applied" lines are code's); the profile's counts under 5 (nulls, negatives, zeros, blanks) still reach Qwen after cleaning; two results that differ by one row still reveal that row by subtraction.
- A dropped `top` claim's `found` text names the hidden group that beat it and its value. That is for the user's report only: the chat tools (T4, T5) must never send `found` back to Qwen.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#in-process-exec-on-a-public-demo-can-leak-the-api-key).
