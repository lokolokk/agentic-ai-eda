# First eval run (2026-12-24)

One clean table (Seattle weather, 1,461 days), 160 mistakes planted (seed 1), cleaned two ways and compared with the answer key. "Our system" is real Qwen (`qwen4-max`, 2 calls, 4,234 tokens in, 1,421 out) with every proposed fix approved. A fresh session reviewed the eval code and found no serious bug; two small fixes moved no number. Two separate scorers, written without the eval's own scoring code, gave the same marks.

## Scores

| | Simple rules | Our system |
|---|---|---|
| Repeated rows fixed | 40 of 40 | 40 of 40 |
| Extra spaces fixed | 40 of 40 | 40 of 40 |
| Capital letters fixed | 10 of 10 | 10 of 10 |
| Misspellings fixed | **0 of 30** | **30 of 30** |
| Extreme numbers fixed | 0 of 40 | 0 of 40 |
| Extreme numbers softened | **40 of 40** | **20 of 40** |
| All mistakes found | 130 of 160 | 140 of 160 |
| Good cells broken | **225** | **0** |
| Rows lost | 0 | 0 |

Softened is our own word: closer to the original, but not equal. Neither cleaner can restore an extreme number exactly, because the original value is gone.

How far off the extreme numbers still are, on average (10 in each column):

| Column | Simple rules | Our system |
|---|---|---|
| Rain (mm) | 8.51 | **138.69** |
| Wind | 3.76 | **28.71** |
| Highest temperature (°C) | 20.69 | 20.69 |
| Lowest temperature (°C) | 12.86 | 12.86 |

## What happened

- **Misspellings:** the AI listed all 8 wrong forms and mapped each one to the right word (`rian` → `rain`). Rules without a word list cannot do that.
- **Temperatures:** the AI called 261 °C "physically impossible" and used the same limits as the rules.
- **Rain and wind:** the AI noticed the extremes in both columns, then chose not to touch them: "Heavy rainfall days are plausible real events". So 20 planted mistakes stayed.
- **The rules did the opposite:** they pulled every rainy day above 7 mm down to 7 mm. That softened the 10 planted ones and broke 198 real ones, plus 27 real wind values.

**Neither got rain right.** The average rain per day, before and after:

| Clean table | Messy | Simple rules | Our system |
|---|---|---|---|
| 3.03 mm | 3.92 mm | 1.69 mm | 3.98 mm |

## Mistakes followed by hand

| Mistake | Clean | Messy | Simple rules | Our system |
|---|---|---|---|---|
| 2012-02-11, weather | `rain` | `rian` | `rian` | `rain` |
| 2012-02-28, weather | `snow` | `snwo` | `snwo` | `snow` |
| 2012-01-19, weather | `snow` | `snow` + a space | `snow` | `snow` |
| 2013-03-07, weather | `rain` | `RAIN` | `rain` | `rain` |
| 2012-03-03, highest temperature | 12.2 | 122.0 | 38.85 | 38.85 |
| 2012-03-05, rain | 6.9 | 69.0 | 7.0 | 69.0 |
| 2012-01-20, wind | 2.3 | 23.0 | 6.95 | 23.0 |
| 2013-09-25 | 1 row | 2 rows | 1 row | 1 row |

## Limits

- One table and one run. Qwen can answer differently next time, so this is an example, not an average.
- Easy for our system: only 8 wrong spellings, few enough that the AI saw every one. It sees only the 5 most common values once a column has more than 20.
- Planted mistakes are easier to spot than real ones, and this is a well-known public table.
- Every fix was approved. A person might have refused some.

## Run it again, free

The two Qwen replies are saved in `first-run-replies/`. In PowerShell, from the top folder:

```powershell
uv run python -m eval.run seattle-weather --cleaner rules
$env:EDA_AGENT_REPLIES="eval/results/first-run-replies"; uv run python -m eval.run seattle-weather --cleaner system; Remove-Item Env:EDA_AGENT_REPLIES
uv run python -m eval.score seattle-weather
```
