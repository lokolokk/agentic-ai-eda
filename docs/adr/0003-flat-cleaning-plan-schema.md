---
status: accepted
date: 2026-12-02
---

# Flat, strict cleaning-plan schema with validate-and-retry

The Planner returns a flat Pydantic model: `op: Literal[...]` from a whitelist plus typed params, requested with strict `json_schema`. Qwen's strict mode rejects or weakly enforces `oneOf`, `uniqueItems` and `patternProperties`, a `max_tokens` cap can truncate the JSON, and `tool_choice="required"` is unsupported, so we avoid all four. No failure rate is published, so every reply is validated against the real schema and retried with the error message.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#qwen-is-cheap-enough-to-ignore-cost-but-quirky-enough-to-break-agents).
