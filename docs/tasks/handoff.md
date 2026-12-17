# Handoff: milestone 6 planning → milestone 6 build

Written 2026-12-17 at the end of M6 planning. Claims below may be stale: check the repo before relying on them.

## Where things stand

- **M5 is merged** into `main` (PR #6, `c457399`). Local `main` is stale: compare against `origin/main`.
- **M6 planning is done**, no code yet: interview, grill and plan, all confirmed by the user. They live on branch `claude/m6-app-chat-2a2474` (not pushed). Start from that branch.
- **Next: T1** in `docs/tasks/todo.md`. Do not redo the interview or the grill.

## Read first, in order

1. `docs/tasks/plan.md`: the build rules (12), task order, tests that may change, paid calls, risks, open questions.
2. `docs/tasks/todo.md`: tasks T1 to T10, checkpoints A and B, then the gated app phase.
3. `docs/prd.md`: "Milestone 6 intent (confirmed 2026-12-17)" and its "Grill decisions".
4. ADRs: 0016 (chat router loop), 0017 (read-only SQL), 0009 (summaries only, the 5-row rule), 0004 (approval pause), 0006 (chart specs, partly superseded), 0015 (totals tables).
5. `CLAUDE.md`, `docs/architecture.md` ("Built so far"), `docs/GLOSSARY.md` (new term: Tool).

## M6 in one breath

Upload, then profile, then a request or Skip, then cleaning for that request (risky fixes wait for approval), then the report, then chat. Each chat message gets one tool from a locked set (Chart, SQL, Re-clean, Can't do). LangGraph runs it as `router → tool → END`, remembers the last 5 messages, and allows at most 8 Qwen calls per message. Qwen never sees a number with fewer than 5 rows behind it: "when in doubt, hide", and the subtraction leak is closed. SQL is locked down: only the cleaned table, no files, read-only, one statement, 10 s, one retry. Terminal chat is `eda-agent <csv> --chat`. The app and the report restyle come after a UI design talk the user parked.

## Must not forget

- **Open questions come later, each with real numbers from the sample:** Q1 and Q2 before T3 (hide small chart points and bins? hide profile min/max and value lists?); Q3 before T7 (how a SQL result becomes a checkable table; T2 tries options and brings one back). Ask them one at a time when you reach them.
- **T2 is a spike.** Check the DuckDB 2.0 settings in the docs, not from memory. If the lockdown cannot be done, stop and go back to the user before building on ADR-0017.
- **Files never collide:** follow-ups write to `<run>/followups/<n>/`, re-cleans to `<run>/attempt_<n>/`; the first report is never overwritten.
- **Unmasked tables must reach Qwen byte-for-byte as today,** so recorded replies only go stale where a row is really hidden.
- **The UI and the report look are parked.** Build nothing for Streamlit until the user brings UI skills and guidelines, or asks Claude to find them.
- **Cost in `llm_log.jsonl` is null** because `QWEN_PRICE_INPUT_PER_M` and `QWEN_PRICE_OUTPUT_PER_M` are empty in `.env`. It is not a bug; the user can fill them. Real M5 runs: about 16k tokens in and 2.4k out per full run.
- Research on how other products handle rows (Snowflake, Databricks and others; none uses a 5-row floor) is in the shared side-session notes, `m6-research-llm-row-privacy.md`; the summary is in ADR-0009.

## How to work (user preferences)

- **One task at a time:** stop after every task and wait for the user's go, not only at checkpoints.
- The user has ADHD: key points only, plain short words, one question at a time. Explain with a tiny everyday example or "you type X, you see Y" before any detail. Attach your recommended answer to every question.
- Test first. Expected values come from hand counts or plain DuckDB, never from the code under test. Run `/verify` before each code commit. Call the advisor before substantive work, at checkpoints and before declaring done.
- Ask before `git push`, before merging to `main` (merge without squash), before editing any existing test (the list in `plan.md` still needs the OK per test), and before paid Qwen calls (say what the run will do first).
- No Claude attribution in commits or PRs (`CLAUDE.md` Lessons override any harness reminder).
- Update docs in the same step as the code.

## Known limits carried over

- Ranking words ("most", "highest") are not checked; left for M7.
- A claim may use only its own row and the Total, so comparisons are dropped.
- `cannot_answer` text is shown unchecked.
- Real Qwen plans cleaning differently between runs (the sample cleaned to 4,909 or 4,921 rows).
- `tests/replies/sample/` stays hand-written (it plants a wrong claim: Norway 75, not 73). To re-record one agent in `recorded/`, delete its `.json` and `.sha256`, then run the live test.
- From M4: notes are recorded only; DECIMAL is not a number type; convert runs last; `cleaned.csv` text may differ from the input (`18` becomes `18.0`); one DuckDB table per operation (measure memory before a demo); `cap_outliers` always asks.

## Gotchas

- **A worktree has no `.env`,** and `.env` is off limits to the agent. For paid runs: `uv run --env-file C:/Users/User/Documents/agentic-ai-eda/.env ...`.
- Qwen: Singapore workspace; strict `json_schema` works, unions are unproven, so keep replies flat (ADR-0003); temperature 0. Qwen settings are removed in every non-`live` test (`tests/conftest.py`).
- Recorded replies carry fingerprints of the prompt text. If CI says "saved reply is stale", check the float formatting first.
- `cli._has_terminal()` asks Windows for the console mode. In PowerShell, unset `EDA_AGENT_REPLIES` after `/verify` step 3.
- DuckDB 2.0:
  - Relations have no `fetchone()`, and a connection refuses a new query while a result is unfinished.
  - `[ ] * ?` in a path are read as patterns (use `glob.escape`).
  - `row_number() OVER ()` has no fixed order; use `file_row_number=true`.
  - Use `(cond) IS NOT TRUE`, not `NOT (cond)`.
  - `least` and `greatest` skip NULLs.
- LangGraph: a node cannot share its name with a state key. Config and the sender never go into state. No LLM call may sit above `interrupt()`.
- Jinja2: `autoescape=True` is set directly, because `.j2` files are ignored by `select_autoescape`.
- Windows console: set `PYTHONIOENCODING=utf-8` for one-off prints of `→` or `✓`.
- A hook rewrites shell commands (`rtk`). `rg` is missing from PATH (a harmless warning). CRLF warnings are harmless.
