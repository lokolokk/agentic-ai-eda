# Decisions made while the user was away (M7, 2026-12-24)

One line per choice the plan did not settle. Way back to the start: the local tag `before-eval`.

| Task | Decision | Other option | Why | Commit |
|---|---|---|---|---|
| All | A Sonnet sub-agent of the main session builds T30 to T34 | A separate Sonnet session, as agreed | The app refused to start a session while the user is on Remote Control. Same model, same brief, fresh start | (no code) |

## Commands that mattered

Downloads, Qwen runs, anything deleted. The full list is in each session's history.

| Command | What it did |
|---|---|

## Skipped, waiting for the user

- The code review in a fresh session: the app cannot start one while the user is on Remote Control. Until it runs, results are marked "not reviewed yet".
