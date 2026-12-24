# M7 decision log (first small run)

The user was away on 2026-12-24 and asked for decisions to be made for them and listed here. To go back to before any code: the local tag `before-eval`. Each task is its own commit, so one task can be undone with `git revert <commit>`. Only the Qwen quota used cannot be given back.

Agreed limits: no push or merge, no change to an existing test, no change to the scoring rules in [plan.md](plan.md), no new package, no download except the weather file, at most 10 Qwen calls. Anything beyond that is skipped and written under "Waiting for you".

## Decisions

| # | Who | Decision | Other option | Why | Commit |
|---|---|---|---|---|---|
| 1 | A | All sessions share this folder and branch, one at a time | A branch per session | Nothing to merge at the end | - |
| 2 | B | Weather file pinned at vega-datasets `8893ca9`, the last commit that changed it | The newest commit of the repo | The file's own history says when it last changed; size and blob hash match the ones we expected | T30 |
| 3 | B | `eval/tables/.gitattributes` keeps the CSV byte for byte | Rely on the repo's `eol=lf` rule | The hash must stay the same on any computer | T30 |

## Commands that matter

| Who | Command | What it did |
|---|---|---|
| B | `curl` of `data/seattle-weather.csv` at commit `8893ca9` | The only download: 48,219 bytes |

## Waiting for you

Nothing yet.
