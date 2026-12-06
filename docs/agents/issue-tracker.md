# Issue tracker: local markdown

Work for this repo is tracked as markdown files in `docs/tasks/`. GitHub Issues are not used (yet).

## Conventions

- `docs/tasks/plan.md`: the plan for the current milestone (design decisions, risks, open questions).
- `docs/tasks/todo.md`: the ordered task checklist for the current milestone. One task is about one commit.
- `docs/tasks/handoff.md`: the latest handoff note between sessions.
- Bigger features may get their own folder: `docs/tasks/<feature-slug>/spec.md` plus `docs/tasks/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01`.
- Each issue file has a `Status:` line near the top. Comments go at the bottom under `## Comments`.

## When a skill says "publish to the issue tracker"

Add the task to `docs/tasks/todo.md`, or create a file under `docs/tasks/<feature-slug>/issues/` for a bigger feature.

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the task number.
