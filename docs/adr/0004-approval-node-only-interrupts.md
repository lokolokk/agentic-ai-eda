---
status: accepted
date: 2026-12-02
---

# Approval node only interrupts; state holds a Parquet path

LangGraph re-runs a whole node from its first line on resume, so an LLM call placed before `interrupt()` would run, and bill, twice. The plan is therefore generated in its own node and the approval node only calls `interrupt()` and returns the decision. The graph and checkpointer live in `st.cache_resource`, `thread_id` in `st.session_state`, and the app calls `st.rerun()` after each invoke. Graph state holds the Parquet path, not the DataFrame, and the LangGraph version is pinned because the interrupt return shape changed between versions.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#langgraphs-interrupt-re-runs-the-whole-node-on-resume).
