# Improvement run: A and B (2026-12-26)

Do two changes to our system make it find more mistakes without breaking more good cells?

- **A:** a new fix that empties one wrong cell, so the rest of the row stays (`empty_cells_where`).
- **B:** code always trims edge spaces and empties only-spaces cells, whatever the AI says about them.

Three versions of our system: **old** (neither), **a** (only A), **ab** (both). Every AI answer comes from `deepseek-v4.1-flash-1017`. The tables, the planted mistakes and the four ways of cleaning are explained in the [full run](full-run.md).

## The short version

1. **A works.** On new messy tables the careful manager finds **76.3%** of the mistakes, up from 66.5%. It breaks no more good cells than before (0.06% against 0.07%). Every planted negative number is now emptied; before, 79% of them stayed.
2. **B changed no score.** With A in place the AI fixed every space by itself in all 24 tables. B is a safety net: in the old version the AI left only-spaces cells in 3 of 24 tables.
3. **The project goal of beating simple rules on finding mistakes is still not met:** 76.3% against 77.1%. We break far less (0.06% against 3.24%).
4. **A has a real cost.** In 2 of 6 county tables the AI also emptied real negative numbers (returns): 29 cells. The careful manager let them through.
5. **What is left is extreme numbers.** We find about 1 in 5, the rules almost all. Neither A nor B is about them.

## Scores with the careful manager

Average of the four tables in each round, ± how much it moved over the 3 rounds.

**Rounds 14 to 16: new tables, the final check**

| | Simple rules | old | ab |
|---|---|---|---|
| **All mistakes found** | **77.1 ± 0.1** | 66.5 ± 1.3 | 76.3 ± 0.5 |
| **Good cells broken (%)** | 3.24 ± 0.00 | 0.07 ± 0.02 | **0.06 ± 0.04** |
| Negative numbers found | 75.8 ± 0.8 | 20.6 ± 4.2 | **100** |
| Extreme numbers found | **99.6 ± 0.4** | 28.2 ± 2.0 | 22.5 ± 5.5 |
| Only-spaces cells fixed | 100 | 88.8 ± 12.7 | 100 |
| Extra spaces fixed | 100 | 100 | 100 |
| Misspellings fixed, AI sees every value | 0 | 94.4 ± 6.4 | 94.4 ± 6.4 |
| Misspellings fixed, AI sees 5 values | 0 | 0 | 0 |

**Rounds 11 to 13: the tables of the full run**

| | Simple rules | old | ab | Free code |
|---|---|---|---|---|
| **All mistakes found** | **76.9 ± 0.3** | 67.7 ± 4.1 | 76.5 ± 0.2 | 71.2 ± 1.6 |
| **Good cells broken (%)** | 3.23 ± 0.03 | 0.10 ± 0.07 | **0.06 ± 0.02** | 0.09 ± 0.16 |
| Negative numbers found | 74.4 ± 1.7 | 13.2 ± 11.5 | **100** | **100** |
| Extreme numbers found | **99.6 ± 0.4** | 29.7 ± 12.8 | 20.9 ± 0.6 | 10.0 ± 10.0 |

- **a** scores exactly the same as **ab** in all 24 tables. Both use the same saved AI answers, so this shows only what B's code adds.
- **With yes to all**, A matters more for damage. On the new tables, good cells broken went from 1.74% to 0.21%, and lost rows from 1.63% to none, because the AI no longer deletes rows. Found: 75.3% to 76.5%.
- "Found" means the planted cell was changed or removed, right or wrong. An emptied negative counts as found, not as fixed: the real value stays unknown.

Every number, per table too: [improvement-run-all-numbers.txt](improvement-run-all-numbers.txt).

## The rules we set before seeing a score

| Rule | Result |
|---|---|
| A stays if the AI again wants to delete rows for negative numbers and the manager refuses | Yes, in all 9 tables with planted negatives |
| B stays if any space or only-spaces flag goes unfixed | Yes, in 1 of the first 12 tables (14 cells) |
| The simple rules score the same under every version | Yes, their cleaned files are identical |
| **Better:** ab finds more than old in each new round, and breaks at most 0.1 point more | **Met:** 76.0 against 65.9, 76.9 against 65.6, 76.0 against 68.1 |
| **Project goal 1:** ab finds more than the simple rules and breaks no more | **Not met:** it breaks far less, but finds slightly less in each round. The closest is round 15: 76.90 against 76.98 |
| **Project goal 2:** less damage than free code (rounds 11 to 13 only) | **Not shown:** 0.06% against 0.09% on average, but the free code broke less in 2 of 3 rounds |
| A's risk: count the real negatives it empties in county sales | 0 of 46 in rounds 11 to 13, **29 of 45** in rounds 14 to 16 |

## What went right and wrong

- **The whole gain comes from negative numbers.** Weather, wind `-7.0`: the old version could only delete the row, the manager refused, and `-7.0` stayed. Now the cell is emptied and the row stays.
- **The AI is not steady about real returns.** Same table, same question: in 4 county rounds it wrote "negatives may be real returns" and skipped them. In rounds 15 and 16 it emptied them all. The prompt says "Skip a value that may be real", and that was not enough. In the app a person sees this on a card before it happens; the careful manager only counts cells.
- **A made extreme numbers a little worse.** Found went from 28% to 23% on the new tables. The AI proposed fewer limits, and for temperatures it emptied values above 60 instead.
- **Why only-spaces cells stayed in the old version:** the AI chose a fix for missing values: 4 times "fill with the most common value", once "drop rows where it is missing". A cell of spaces does not count as missing, so nothing happened. B replaces such answers.
- **Before the run I expected about 78%.** That was too high: I assumed extreme numbers would stay as they were.

## Is our harness the limit?

The harness is everything around the model: what it sees, which fixes it may choose, and who approves. To see what limits us, compare the old version on two models, and our system with the free code (rounds 11 to 13, careful manager).

| Mistake | Ours: Qwen → DeepSeek | Free code: Qwen → DeepSeek | Likely limit |
|---|---|---|---|
| Negative numbers found | 54% → 13% | 100% → 100% | **Our harness, and this is shown:** same model, A added, 100% |
| Extra spaces fixed | 89% → 100% | 100% → 100% | The model slips now and then; B takes this away from it |
| Only-spaces cells fixed | 87.5% → 97% | 92% → 100% | The same |
| Extreme numbers found | 52% → 30% | 45% → 10% | Neither gets better: what we show the AI, or the test |
| Misspellings, AI sees every value | 97% → 97% | 97% → 72% | Not our harness: ours did better than the free code |
| Misspellings and capitals, AI sees 5 values | 0% → 0% | 0% → 0% | What we show the AI: it cannot fix a value it never sees |

**Answer: partly.** For negative numbers our harness was the limit, and A removed it. For the two biggest gaps left, extreme numbers and long text columns, both ways of using the AI fail, and both see the same summary. That points to what we show the AI, not to the list of fixes.

This is only a hint: two models, and DeepSeek Flash may not be the stronger one.

## Mistakes followed by hand (round 14)

| Mistake | Real | Messy | Simple rules | old, yes to all | old, careful | ab, careful |
|---|---|---|---|---|---|---|
| Weather, wind | 7.0 | -7.0 | -0.5 | row deleted | -7.0 | empty |
| Gapminder, life expectancy | 61.489 | -61.489 | 13.70 | row deleted | -61.489 | empty |
| Cars, CO2 | 205 | -205 | 72 | row deleted | 113 | empty |
| County, product type | `BEER` | only spaces | empty | only spaces | only spaces | empty |
| County, shop sales | 154.7 | 1547 | 8.9 | 1547 | 1547 | 1547 |
| Weather, lowest temperature | 11.1 | 111.0 | 23.9 | 23.9 | 23.9 | empty |

## Can these numbers be trusted?

- A separate script, sharing no code with the scorer, counted all mistakes and broken cells again for every version. It agrees with the summaries.
- The planting, the scoring, the simple rules and the careful manager did not change between the versions.
- Nobody saw rounds 14 to 16 before the code of ab was finished.
- The saved answers were replayed from the copy in this folder: all 144 cleaned files came out the same.

## Limits

- Three rounds per check are few: ± is only a rough guide.
- The new rounds use the same four clean tables with new planted mistakes, not new tables.
- The AI does not answer the same way twice, even at temperature 0. In rounds 11 to 13 the Inspector was asked the same question for old and a: no answer was word for word the same, and in 3 of 12 tables it listed other problems. So small differences between versions are noise.
- The "all mistakes" line depends on the mix we planted.
- The careful manager is a rule, not a person. A person might have kept the real returns.
- The app runs on `qwen4-max`. A and B were not scored with it.
- The free code was not run on the new rounds.

## Cost

119 calls (111 planned, 8 retries after an invalid answer; the limit was 130) and 342,701 tokens (limit 500,000).

## Run it again, free

The answers are in `improvement-run-replies/`. Copy `old`, `ab` and `calls.jsonl` into `runs/eval-deepseek/`, then, for version ab at commit `f6e1832`:

```powershell
uv run python -m eval.full run --version ab --cleaners rules system --saved-only --seeds 11 12 13 14 15 16
```

```powershell
uv run python -m eval.full summary --version ab --seeds 14 15 16
```

For the old version, use commit `fdf3a23` and `--version old`. For version a, use commit `6242131`, copy the `ab` folder to `a`, and use `--version a`. No key is needed.
