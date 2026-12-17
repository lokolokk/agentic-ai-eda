---
status: accepted
date: 2026-12-17
---

# Qwen may write read-only SQL over the cleaned table and sees only summaries

The chart form cannot answer every question ("customers who bought in January but not February"), so the chat agent's SQL tool lets Qwen write its own query. This reverses "no LLM-written code in the app" for SQL only; charts stay specs (ADR-0006), and Qwen still never writes Python or shell. SQL is declarative and DuckDB can be locked down, which in-process Python cannot (ADR-0006's reason).

Locks: only the cleaned table is visible and no file can be read, the connection is read-only, one statement only, 10 seconds at most. A blocked or failed query goes back to Qwen with the error for one retry, then the agent answers Can't do.

What comes back to Qwen follows ADR-0009: a number with fewer than 5 rows behind it is hidden. Code trusts only a row count it adds itself to a query that totals by group; for any other query it assumes one row per number and hides it (when in doubt, hide). The user sees the full result. Code adds the row count as the Total, so a claim like "37 customers" is checked like any other total (ADR-0007).

## Considered options

- **Chart form only:** rejected. Questions outside the form would all be Can't do.
- **Qwen writes Python or pandas:** rejected. Not a security boundary in-process (ADR-0006).
- **Trust the query's own counts:** rejected. A query can fake a count column and pass single rows through.
