---
status: accepted
date: 2026-12-10
---

# Code rules flag issues; the LLM adds and soft-dismisses

The Inspector starts from flags raised by code rules on the profile. The LLM ranks and labels them, explains them, adds issues the rules cannot see (a price of 0, an ID stored as a number), and may dismiss a flag as a false alarm with a reason. Code drops any LLM issue whose column or kind is unknown. A dismissed issue is shown to the user with its reason and can be restored; it is never deleted silently, so the rules stay a guaranteed floor. `--yes` approves proposed operations but restores nothing, so the eval's auto-approve policy measures the LLM's judgement as given.

## Considered options

- **Rules find, LLM only ranks and explains:** rejected. Detection would equal the rules-only baseline, so the eval could at best tie it (PRD success line).
- **LLM finds everything, no rules:** rejected. It can miss obvious issues such as duplicate rows and gives different lists from run to run.
- **LLM may delete flags outright:** rejected. A wrong dismissal would vanish without anyone seeing it.

## Changed 2026-12-26: code fixes spaces itself

For the two flags about spaces (edge spaces, only-spaces cells) the LLM no longer has a say. After the Planner, code makes sure each flagged column has one trim or one empty-the-blanks fix (`stages/always.py`). Its own fixes are numbered C1, C2, ... and run by themselves.

- **Why:** in the full run the AI left many of them in: it set the flag aside, skipped the issue, or picked a fix that does nothing for spaces. A cell of spaces holds no data, so there is nothing for a person or a model to judge.
- A trim on an issue the Inspector kept stays as the Planner wrote it (it already ran by itself). A merge under a kept issue also stays if it does more than trim (some old and new value still differ once trimmed), so a spelling fix is not lost; it waits for a yes, as every merge does, and its pairs for only-spaces values are removed. Under a flag the AI set aside, the merge is dropped too.
- Every other answer to these two flags is replaced, also a wrong one such as filling only-spaces cells with the most common value: it would run on top of code's fix. So a `parse_type` or a row drop that the Planner attached to such a flag is lost too.
- An issue about something else (a missing value, say) that was answered with code's own fix is listed under "No fix proposed" with a short reason.
- The counts on the card of a fill, or of dropping rows with a missing value, include the only-spaces cells that code empties first.
- Such a flag is no longer listed as set aside, and its cells are emptied without a yes/no card. They are shown under "Runs by itself".
- All other flags, and which operations are lossless, stay as they were. No prompt or reply schema changed.
