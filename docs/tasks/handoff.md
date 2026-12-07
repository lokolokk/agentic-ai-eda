# Handoff: milestone 2 → milestone 3

Written 2026-12-07 at the end of milestone 2. Claims below may be stale: check the repo before relying on them.

## Where things stand

- **Milestone 2 (skeleton) is built** on `m2-skeleton`, with a PR into `main`. Check that it is merged before starting M3.
- `uv run eda-agent <file.csv>` runs ingest → profile → 4 stub agents → report. No LLM calls yet.
- What is real and what is a stub: "Built so far" in `docs/architecture.md`.
- Settled M2 decisions: `docs/tasks/plan.md`. Terms: `docs/GLOSSARY.md`.

## Milestone 3: LLM brain

Triage agent, Planner agent and the approval gate (see the milestone map in `docs/prd.md`). Start with `interview-me`, then `/grill-with-docs` (only the user can run that one), then `planning-and-task-breakdown`. `plan.md` and `todo.md` still hold M2: every M2 task is done, so they can be replaced once the PR is merged.

## Things M3 has to handle

- **New pieces:** `config.py`, `llm.py`, `prompts/`, the Approve node, and a checkpointer (ADR-0004: the approval node only interrupts).
- **State and checkpointer:** the state holds `Path` and Pydantic objects. Check they serialise cleanly once a checkpointer exists.
- **Schemas are shells:** `Issue` has no fields, and `CleaningPlan.operations` is `list[dict]`. ADR-0003 requires a typed, whitelisted `op`.
- **Report:** it takes the agent outputs but renders nothing for them yet, only "Not built yet".
- **Stubs:** `tests/test_stub_agents.py` and two checks in `tests/test_graph.py` expect empty answers. Changing them needs the user's OK (project rule).

## Known limits carried over

- A badly formed CSV can load wrongly with no error (see Risks in `plan.md`). Guard planned for M6.
- The profile does not record `inf` or `nan` in a column, so Triage cannot flag them.
- Number columns that are really IDs (`CustomerID`) get a min, max and mean.
- Only `IngestError` becomes a one-line message. A crash in a later step shows a traceback.
- Input is UTF-8 CSV only. fg-data-profiling is not added yet (ADR-0001).

## How to work (user preferences)

- One step at a time; the user approves each step and every push and merge.
- Key points only, plain words. Explain with what they type and what they see, on real project data.
- No Claude attribution in commits or PRs (see `CLAUDE.md` Lessons).
- In M2 the user ran Sonnet with `/advisor opus` for implementation.

## Gotchas

- **`.env` is off limits to the agent.** Run scripts that need the key with `uv run --env-file .env ...`.
- **Qwen:** Singapore workspace key and workspace URL. Strict `json_schema` works (ADR-0003).
- **DuckDB 2.0:** relations have no `fetchone()`. A connection refuses a new query while a result is unfinished. Paths with `[ ] * ?` are read as patterns.
- **LangGraph:** a node cannot share its name with a state key.
- **Jinja2:** `select_autoescape` ignores `.j2` files, so `autoescape=True` is set directly.
- **Cleanup the user may want:** old branches (`m1-setup`, and `m2-skeleton` after merge) and old folders in `runs/`.
