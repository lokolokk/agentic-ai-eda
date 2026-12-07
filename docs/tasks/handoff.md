# Handoff: milestone 1 → milestone 2

Written 2026-12-07 at the end of milestone 1. Claims below may be stale: check the repo before relying on them.

## Where things stand

- **Milestone 1 (setup) is done.** PR #1 is merged into `main` (merge commit `d8dc6f6`), and CI (ruff, pytest, gitleaks) is green.
- **Branch for milestone 2:** `m2-skeleton`, cut from `main`. It holds only this file so far.
- **Code:** placeholders only. `src/eda_agent/agents/` and `src/eda_agent/stages/` hold docstring-only modules, and `tests/test_import.py` checks that they import. `pyproject.toml` has no runtime dependencies yet.

Read these first instead of re-deriving them: `CLAUDE.md`, `docs/prd.md`, `docs/architecture.md`, `docs/adr/`, `samples/README.md`.

## Milestone 2 goal (confirmed by the user)

One command runs `samples/online_retail_5k.csv` through **ingest → profile → a plain HTML report**, wired in LangGraph, with the 4 agents (Triage, Planner, Chart, Insight) as stubs that make **no LLM calls**. When it works, `/verify` step 3 (the real run) is filled in with the exact command and expected files.

The milestone map is a living plan, so confirm it with the user before planning: 1 setup ✓, 2 skeleton (no LLM), 3 LLM brain (triage, planner, approval), 4 cleaning (apply, re-profile, verify), 5 charts and insights, 6 app (repo goes public), 7 eval, 8 polish and deploy.

## Open questions for the M2 plan

These are not decided. Put them to the user.

- Runtime dependencies to add and pin: pandas, pyarrow, duckdb, `fg-data-profiling`, langgraph (pinned, see ADR-0004), an HTML templating choice.
- How the user runs it: a CLI entry point or `python -m eda_agent`? What it is called?
- Where run outputs go (probably `runs/<run_id>/`, which is gitignored).
- What each stub agent returns, and what `schemas.py` holds at this stage.
- `fg-data-profiling` may be heavy. Should M2 use DuckDB stats only and add it later?

## How to work (user preferences)

- One step at a time. Ask the user to approve each step before doing it.
- Key points only: short lines, plain words, a small bad/good example when something is unclear.
- Commit small steps on the branch yourself. Ask before every push and every merge. Merge without squash.
- No Claude attribution anywhere on GitHub: no co-author trailer, no "Generated with" line (see `CLAUDE.md` Lessons).

## Gotchas learned in milestone 1

- **`.env` is off limits to the agent.** Reading it is denied, and a shell edit of it was blocked too. Ask the user to edit it. It already holds the key, the workspace base URL and `QWEN_MODEL=qwen4-max`.
- **Qwen:** the key is a Singapore workspace key (`sk-ws-...`). It needs the workspace URL, not the legacy `dashscope-intl` one. Strict `json_schema` works on `qwen3.7-plus` and `qwen4-max` (ADR-0003). Run scripts that need the key with `uv run --env-file .env ...`.
- **Sample data:** the rows cover only 2010-12-01 to 2010-12-02, so date charts will be thin. The UCI server is very slow (about 8 KB/s). Don't plan on downloading from it again.
- **Shell output:** the `rtk` wrapper sometimes rewrites `git log` output. Use `git rev-parse` to confirm commit IDs.
- **Commits** run the gitleaks pre-commit hook. `.gitattributes` forces LF, and the installed skill files must stay byte-identical to `skills-lock.json`.
- **Stop hook:** `.claude/hooks/run_tests.py` runs pytest after a turn only if `.py` files changed. After 3 failures in a row it stops blocking.
- **Cleanup the user may want:** the `m1-setup` branch still exists locally and on GitHub.

## Suggested skills

1. `interview-me`, then `grill-with-docs` on the M2 goal and the open questions above.
2. `planning-and-task-breakdown`: write `docs/tasks/plan.md` and `docs/tasks/todo.md`, not `tasks/`.
3. `incremental-implementation` with `tdd` for each task.
4. `verify` before saying a task is done. Fill in its step 3 once the pipeline runs.
5. `pr` for the PR body. `review-2axis` to review the branch before the PR.
