---
status: accepted
date: 2026-12-02
---

# Pitch "gated, verified, measured cleaning", keep stages framework-free

"LLM agent that automates EDA with LangGraph" is a crowded pitch, so the project is framed around what is uncommon: a human gate, deterministic verification and published measurements. The pipeline is mostly linear, and a framework is arguably unneeded; stage functions are therefore plain Python and LangGraph only wires them, which makes LangGraph a stated, swappable trade-off (checkpointed pause and resume, a retry edge, tracing).

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#langgraphs-interrupt-re-runs-the-whole-node-on-resume).
