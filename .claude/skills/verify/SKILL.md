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

Default tests replay recorded Qwen replies (cassettes), so they need no API key and cost nothing.
Do not run `pytest -m live` here: live tests hit the paid API and run only when the user asks.

## 3. Use it like a user (real run)

Run the pipeline on the sample CSV and confirm a report comes out.

- Not available until milestone 2 (no pipeline yet). Until then, say "step 3 skipped: no pipeline yet".
- From milestone 2 on, this section holds the exact command and the files a run must produce.

## Rules

- Report each step as passed, failed (with the output) or skipped (with the reason). Never say "done" if a step failed or was skipped without saying so.
- Never edit, loosen or delete a test to make it pass. If the test looks wrong, stop and ask.
- Three failed fix attempts on the same check: stop, report what you tried, and ask.
