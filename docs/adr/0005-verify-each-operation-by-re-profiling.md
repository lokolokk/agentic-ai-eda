---
status: accepted
date: 2026-12-02
---

# Verify each operation by re-profiling, not by asking the LLM

After each approved operation, code re-profiles the data and diffs it against the previous profile. Operations whose diff goes beyond their declared scope (cells changed outside the target column, more rows lost than expected) are flagged, and the diff goes in the report. Studies show LLM self-critique and debate make cleaning worse and that silent state corruption is a common agent failure, so the critic has to be deterministic code.

## Considered options

- **LLM reviews its own plan:** rejected; self-verification and debate lowered cleaning accuracy in the cited study.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#existing-tools-profile-chat-or-clean-but-none-gates-and-measures).
