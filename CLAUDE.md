# agentic-ai-eda

An agentic pipeline that automates exploratory data analysis, built around cleaning that is **approved, verified and measured**.
Python 3.12, uv, LangGraph, Qwen API (OpenAI-compatible), Streamlit.

This file is the short index. The `docs/` folder is the source of truth:

- `docs/prd.md`: what and why, users, scope, success
- `docs/architecture.md`: stages, modules, data flow
- `docs/adr/`: one file per decision
- `docs/GLOSSARY.md`: project terms
- `docs/tasks/`: `plan.md`, `todo.md`, `handoff.md`

## Commands

```
uv sync                      # install
uv run ruff check .          # lint
uv run ruff format .         # format
uv run pytest -q             # tests (replay recorded Qwen replies, free, no key)
uv run pytest -m live        # real Qwen calls, paid: only when the user asks
```

## How to work

1. **Think before coding.** Read the relevant docs and code first. State assumptions. If something is unclear, ask.
2. **Simplest thing that works.** No features, options or abstractions the task did not ask for.
3. **Surgical changes.** Touch only what the task needs. Note other problems, don't fix them.
4. **Goal first, then a check.** Turn each task into a check that proves it is done (a test, a command, a run), then make it pass.

## Rules

- Never edit, loosen or delete a test to make your change pass. If a test looks wrong, stop and ask.
- Three failed attempts on the same check: stop, report what you tried, ask.
- Cheap checks first: ruff, then pytest, then a real run. Run `/verify` before saying "done".
- Update docs in the same step as the code. Stale docs mislead the next session.
- When the user points out a miss, add a one-line rule to **Lessons** below.

## Code rules

- The LLM decides, code computes. The LLM sees summaries, never raw rows.
- Only `src/eda_agent/llm.py` calls Qwen. The model name comes from env vars, never hardcoded.
- `stages/` are plain functions (data in, data out) with no LLM calls and no LangGraph imports. LLM steps live in `agents/`. `graph.py` only wires them.
- Prompts are versioned text files in `src/eda_agent/prompts/`.
- Secrets come from `.env` (see `.env.example`). Never print, log or record the API key (saved replies never hold the key).

## Git

- Work on a branch. Commit small steps on your own.
- Ask before `git push` and before merging to `main`. Merge without squash.
- Never commit `.env`, `data/`, `runs/`, `docs/research/research_notes/`, `private/`.

## Skill path overrides

Some installed skills default to other paths. In this repo:

- Plans and task lists (`planning-and-task-breakdown`, `incremental-implementation`): `docs/tasks/plan.md` and `docs/tasks/todo.md`, not `tasks/`.
- Glossary (`domain-modeling`, `tdd`, `diagnosing-bugs`, `pr`): `docs/GLOSSARY.md`, not the repo root.
- ADRs: `docs/adr/`, format from `.claude/skills/domain-modeling/ADR-FORMAT.md`.
- `handoff`: write to `docs/tasks/handoff.md`, not the OS temp folder.
- `interview-me`: save the confirmed intent by updating `docs/prd.md`, not `docs/intent/`.
- `find-skills`: never install with `-g` or `-y`. Read a skill before installing; install to the project with `--copy`, a pinned version and `DISABLE_TELEMETRY=1`.
- Order before a big feature: `interview-me`, then `grill-with-docs`.

## Agent skills

### Issue tracker

Local markdown in `docs/tasks/`. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `docs/GLOSSARY.md` + `docs/adr/`. See `docs/agents/domain.md`.

## Style

Key points only. Short one-liners, plain words. When something is unclear, give a small bad/good example.

## Lessons

<!-- One line per miss the user pointed out. -->

- No Claude attribution anywhere on GitHub: no `Co-Authored-By: Claude` trailer in commits, no "Generated with Claude Code" line in PRs.
- No `claude` in branch names: use a plain name like `m7-eval`.
- Reviews: one `/code-review low` per task commit, inside the build session; a fresh review session only once per phase, not per task; before a PR one `/code-review medium` on `src/` and `app/` only, no `review-2axis`, no subagents (the M6 final review cost 71% of a 5-hour limit).
- Design talks: show a choice as a picture first, ask only about what the user will see (not how code is wired), and don't move on until the question asked is answered.
- Design feedback: improve the version the user likes and show it beside the old one; don't send rounds of new styles (about a dozen were rejected as junk in M8).
