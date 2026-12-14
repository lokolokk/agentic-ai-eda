---
status: accepted
date: 2026-12-02
updated: 2026-12-14
---

# Verify each operation with code, not by asking the LLM

After each approved operation, code runs a cell check: every row carries a hidden row number, and every cell before the operation is compared with the same cell after it. An operation that changes anything outside its scope (cells outside its column, lost rows for a cell operation, edited kept rows for a row operation) is undone, and cleaning goes on. The cleaned data is profiled once at the end, and the report shows the before/after profile and each operation's planned and actual counts, with ⚠ where more was changed than planned (an earlier operation can add rows to a drop). Studies show LLM self-critique and debate make cleaning worse, and that silent state corruption is a common agent failure, so the critic has to be deterministic code.

## Considered options

- **LLM reviews its own plan:** rejected. Self-verification and debate lowered cleaning accuracy in the cited study.
- **Diff the profile after each operation** (the first version of this ADR): replaced on 2026-12-14 by the cell check. Equal summary stats can hide changed cells (two values swapped), and the eval needs an exact count of damaged cells anyway.
- **Flag only, keep the change:** rejected. Undoing it means the cleaned data is never knowingly damaged.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#existing-tools-profile-chat-or-clean-but-none-gates-and-measures).
