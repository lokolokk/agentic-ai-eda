# Full eval run (2026-12-25)

Four clean tables, three rounds each: 12 messy tables with 2,616 planted mistakes. Each was cleaned four ways and compared with its answer key. Qwen is `qwen4-max`: 36 calls, no retries, 89,178 tokens in and 34,052 out (plus a trial of 3 calls).

- **Simple rules:** trim spaces, empty the only-spaces cells, one form for capitals, remove repeated rows, limit extreme numbers. No AI.
- **Yes to all:** our system, every proposed fix approved.
- **Careful manager:** the same AI answers, but a fix that touches more than 5% of the rows, or deletes rows that are not exact repeats, is refused.
- **Any code:** the AI sees the same summary and writes its own pandas code, run in a locked box.

## The short version

1. **The approval step works.** The careful manager cut the damage from 1.91% to 0.22% of good cells, and the lost rows from 1.82% to none. The price: about 46% of the negative numbers stay in the table.
2. **With the careful manager, our system breaks far less good data than simple rules** (0.22% against 3.23%). With yes to all the gap is smaller (1.91%), and on cars it broke more than the rules. Either way it fixes misspellings that rules cannot (97% against 0%).
3. **It does not find more mistakes than simple rules overall.** With yes to all it ties (77.6% against 76.9%); with the careful manager it finds fewer (71.8%). The project goal of beating the rules on finding mistakes is **not met**.
4. **It is not shown to be safer than AI writing any code**, so the second project goal is **not met** either. Both break about 0.2% of good cells. Ours was steadier (± 0.03 against ± 0.28). The free code found the most mistakes (79.9%).

## Scores

Average of the four tables in each round, ± how much that moved over the 3 rounds. Percent of the planted mistakes, unless it says otherwise.

| | Simple rules | Yes to all | Careful manager | Any code |
|---|---|---|---|---|
| **All mistakes found** | 76.9 ± 0.3 | 77.6 ± 2.1 | 71.8 ± 1.6 | **79.9 ± 1.2** |
| **Good cells broken (% of good cells)** | 3.23 ± 0.03 | 1.91 ± 0.13 | 0.22 ± 0.03 | **0.18 ± 0.28** |
| **Rows lost (% of rows)** | 0 | 1.82 ± 0.04 | 0 | 0.20 ± 0.34 |
| Repeated rows fixed | 100 | 100 | 100 | 100 |
| Extra spaces fixed | **100** | 89.0 ± 2.5 | 89.0 ± 2.5 | **100** |
| Only-spaces cells fixed | **100** | 87.5 ± 12.5 | 87.5 ± 12.5 | 91.7 ± 14.4 |
| Capitals fixed, AI sees every value | 100 | 100 | 100 | 100 |
| Capitals fixed, AI sees 5 values | **100** | 0 | 0 | 0 |
| Misspellings fixed, AI sees every value | 0 | **97.2 ± 2.4** | **97.2 ± 2.4** | **97.2 ± 2.4** |
| Misspellings fixed, AI sees 5 values | 0 | 0 | 0 | 0 |
| Extreme numbers softened | **99.1 ± 1.1** | 52.9 ± 0.8 | 51.9 ± 1.1 | 0.2 ± 0.4 |
| Extreme numbers emptied | 0 | 0 | 0 | 39.5 ± 4.1 |
| Extreme numbers missed | 0.4 ± 0.4 | 46.0 ± 0.4 | 47.6 ± 1.9 | 55.5 ± 8.1 |
| Negative numbers softened | 74.4 ± 1.7 | 1.4 ± 2.4 | 53.8 ± 3.6 | 0 |
| Negative numbers emptied | 0 | 0 | 0 | **100** |
| Negative numbers: whole row deleted | 0 | 98.6 ± 2.4 | 0 | 0 |

"Found" means the cleaner changed or removed the planted cell, right or wrong. The "all mistakes" line depends on the mix we planted, so the lines per type say more. Every number, per table too: [full-run-all-numbers.txt](full-run-all-numbers.txt).

## Good cells broken, per table (3 rounds together)

| | Simple rules | Yes to all | Careful manager | Any code |
|---|---|---|---|---|
| County sales | 15,942 | 0 | 0 | 46 |
| Canada cars | 535 | 992 | 232 | 0 |
| Gapminder | 1,002 | 635 | 38 | 200 |
| Seattle weather | 708 | 600 | 0 | 5 |

## What went wrong, and why

- **Our AI deletes rows with a negative number.** It has no way to empty one cell, so it proposed "drop rows where wind < 0". The manager refused all 32 of these. The free code simply emptied the cell, which costs nothing else.
- **Spaces were missed for a silly reason.** In 3 of the 12 tables the AI set a real "extra spaces" flag aside, or answered it with the wrong fix; in 2 it did that with only-spaces cells. Example: "harmless since padded values are only blanks", while 20 country names had a space. Trimming loses nothing, so code could always do it.
- **Nobody fixes a typo the AI cannot see.** In long columns (142 countries, about 270 suppliers) the AI sees 5 values. The free code could have searched for near-identical names, but did not.
- **Limits for extreme numbers also hit real ones.** On Canada cars our system pulled in large engines, cylinder counts and fuel use that were real: 232 cells even with the manager.
- **Extreme sales, rain and wind were never noticed.** Our AI did not list them as a problem in any of the 6 tables. In the first run it did notice extreme rain and wind, and left them as plausible. It did notice extreme income in Gapminder in 2 of 3 rounds, and left that. The rules changed almost all of them, and broke 15,942 real county cells doing it.
- **The free code is a gamble.** In one Gapminder round it worked out that values were 10 times too big and divided them: 23 of 40 extremes exactly right. In another it deleted 40 rows whose country or continent was missing. On county sales it emptied real returns as "impossible".
- **Both AIs made the same wrong guess** on weather: `sn` and `snu` (really `sun`) became `snow`. A person might guess the same, so part of that miss is our test being unfair.

## Mistakes followed by hand (round 11)

| Mistake | Real | Messy | Simple rules | Yes to all | Careful manager | Any code |
|---|---|---|---|---|---|---|
| County, product type | `WINE` | `WIINE` | `WIINE` | `WINE` | `WINE` | `WINE` |
| County, shop sales | 154.7 | 1547 | 8.92 | 1547 | 1547 | 1547 |
| Cars, make | `Alfa Romeo` | `Alfa Roemo` | `Alfa Roemo` | `Alfa Roemo` | `Alfa Roemo` | `Alfa Roemo` |
| Cars, combined mpg | 20 | -20 | 7 | row deleted | 7 | empty |
| Gapminder, life expectancy | 61.37 | 613.68 | 105.47 | 81.73 | 81.73 | 61.37 |
| Weather, wind | 4.5 | -4.5 | -0.5 | row deleted | -4.5 | empty |

## Can these numbers be trusted?

- A fresh session reviewed the code before the run and found no wrong score. The fixes made after that review were tested, but not reviewed again.
- A separate script, sharing no code with the scorer, counted every mark and every broken cell again: no difference in 16 table and cleaner pairs.
- A free replay of the saved replies, in a separate copy with no key, gave the same summary.

## Limits

- Three rounds are few: ± is only a rough guide.
- Qwen was asked once per messy table, at temperature 0. The spread comes from different mistakes, not from Qwen changing its mind.
- Planted mistakes are easier than real ones. Two of the tables are well known, and Qwen may remember them.
- The careful manager is a rule, not a person. Its 5% was set before any score was seen.
- Missing values and wrong types were not tested.
- Our Inspector's prompt gives "negative quantities that are really returns" as an example of a false alarm. The free code's prompt only says a flag may be a false alarm. So the 46 county returns it emptied may come from our missing hint, not from free code as such.
- Only one model was tested, so these scores cannot say how much comes from Qwen and how much from the pipeline around it.

## Run it again, free

Use the code at commit `b4d304d`: a later change to the Planner makes the saved replies no longer fit.

Copy the table folders in `full-run-replies/` into `runs/eval-full/`, build the box once with `uv run python -m eval.box build` (needs Docker), then:

```powershell
uv run python -m eval.full run
uv run python -m eval.full summary
```

The three Qwen settings must be set, but no real key is needed, because every answer is already saved. Tested with `DASHSCOPE_API_KEY=none`, `QWEN_BASE_URL=http://127.0.0.1:9` and `QWEN_MODEL=qwen4-max`.
