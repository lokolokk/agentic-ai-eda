---
status: accepted
date: 2026-12-17
---

# Chat is a LangGraph router loop over a fixed tool set

After the first report, each chat message goes to a router agent that picks one tool from a fixed set: Chart (the chart form), SQL (read-only, only when the chart form cannot answer), Re-clean (flags that the question needs different cleaning; the planner then proposes, and the user approves the changes), or Can't do (a one-line reason, saved so real use shows which tool to build next). The agent cannot add tools; developers can. The loop is a second LangGraph graph (agent → tool → agent), so it reuses the `interrupt()` approval pause and the checkpointer for chat memory (the last 5 messages, summaries only). The pipeline graph stays as the no-question run and what the eval runs.

Built in M6 T5. Known limit: the 8-call cap per message is counted in the compiled graph, not per thread, so a graph shared by several users (the app, ADR-0004) must be one per chat or count by thread.

## Considered options

- **Free answers with no tool:** rejected. A number could appear that code never computed (ADR-0007).
- **Re-plan on every follow-up:** rejected. Plans vary between runs, so the user would get "Redo?" prompts for no real change, and it costs 2 calls per message.
- **Plain Python loop:** rejected. The approval pause and memory would be rebuilt by hand, and the graph is part of what the demo shows.
