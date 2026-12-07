---
status: accepted
date: 2026-12-02
---

# Export a replayable cleaning plan and script

Each run exports the approved plan as a JSON list of operations plus a standalone pandas/DuckDB script that reproduces the cleaned file without the LLM. Runs log model ID, prompt version, date, tokens and cost. LLM pipelines are hard to reproduce and model prices drift, so the cleaning itself must not depend on calling the model again.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#conclusion-design-changes-the-evidence-demands).
