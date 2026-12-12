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
