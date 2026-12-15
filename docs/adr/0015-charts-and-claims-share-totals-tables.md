---
status: accepted
date: 2026-12-15
---

# Charts and claims share the totals tables code computes

The chart agent orders 3 to 6 chart specs from the cleaned profile and the question (one Qwen call). Code checks each spec, then DuckDB computes its totals table on `cleaned.parquet`. The insight agent reads the specs and those tables, may ask for up to 3 more tables (call 1), then writes claims (call 2). Code checks every claim against the table it cites. The graph runs `cleaner → chart → totals → insight → report` (the `totals` node fills the state key `tables`); the agents never see each other, only the tables code made.

A claim then comes with its chart as proof, and an LLM never computes a number. The insight loop is capped (a setting, default 2 calls: N calls are N−1 rounds of asking, then the write) so cost and testing stay predictable; the three real runs show whether 2 is enough.

## Considered options

- **Separate agents, each with its own numbers:** rejected. A claim could have no chart behind it, and the same total would be computed twice.
- **The insight agent reads chart images:** rejected. Needs a vision model, costs more, and a picture cannot be checked exactly; the table holds the same numbers.
- **Free loop until the agent stops:** rejected. Unbounded cost and runs that differ in length are hard to test and to measure in the eval.
