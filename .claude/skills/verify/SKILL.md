---
name: verify
description: Check that a change really works before calling it done. Runs cheap checks first (ruff, then pytest), then uses the app like a user (pipeline on the sample CSV, report comes out). Use before saying a task is done, before committing a step, and before opening a PR.
---

# Verify

Run the checks in order. Stop at the first failure, fix it, and start again from step 1.

## 1. Lint and format (seconds)

```
uv run ruff check .
uv run ruff format --check .
```

## 2. Tests (seconds)

```
uv run pytest -q
```

Default tests use hand-written fake replies and saved reply files (`tests/replies/`), so they need no API key and cost nothing.
Do not run `pytest -m live` here: live tests hit the paid API and run only when the user asks.

## 3. Use it like a user (real run)

Run the pipeline on the sample CSV, answering from the hand-written saved replies. It needs no API key and costs nothing. (Not the recorded ones: they go stale when a prompt changes, and re-recording is paid. `tests/test_recorded.py` already replays those.)

```
EDA_AGENT_REPLIES=tests/replies/sample uv run eda-agent samples/online_retail_5k.csv --yes
```

(PowerShell: `$env:EDA_AGENT_REPLIES="tests/replies/sample"; uv run eda-agent samples/online_retail_5k.csv --yes; Remove-Item Env:EDA_AGENT_REPLIES`. Always unset it: left set, it makes real runs play these replies. The command prints "Using saved replies" when it is on.)

It passes only if all of these hold:

- Exit code 0, and it prints `Report: runs/<date_time>/report.html`.
- That run folder holds `data.parquet`, `llm_log.jsonl`, `plan.json`, `profile.json` and `report.html`.
- `profile.json` says `rows` 5000 and `duplicate_rows` 79.
- `report.html` has one table row for each of the 8 columns. The Charts and Insights sections say "Not built yet" (milestone 5).

A real run against Qwen is paid: do it only when the user asks (checkpoint C and before the PR).

## Rules

- Report each step as passed, failed (with the output) or skipped (with the reason). Never say "done" if a step failed or was skipped without saying so.
- Never edit, loosen or delete a test to make it pass. If the test looks wrong, stop and ask.
- Three failed fix attempts on the same check: stop, report what you tried, and ask.
