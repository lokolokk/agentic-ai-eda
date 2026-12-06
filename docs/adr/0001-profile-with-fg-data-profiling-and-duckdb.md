---
status: accepted
date: 2026-12-02
---

# Profile with fg-data-profiling and DuckDB

`ydata-profiling` was renamed `fg-data-profiling` (`import data_profiling`) and the old package no longer gets fixes, so we depend on the new one. Core stats are computed in DuckDB, which keeps profiling fast at millions of rows, fits the demo's memory cap, and gives the rules-only eval baseline its numbers for free.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#existing-tools-profile-chat-or-clean-but-none-gates-and-measures).
