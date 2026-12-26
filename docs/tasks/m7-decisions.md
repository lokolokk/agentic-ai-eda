# M7 decision log (first small run)

The user was away on 2026-12-24 and asked for decisions to be made for them and listed here. To go back to before any code: the local tag `before-eval`. Each task is its own commit, so one task can be undone with `git revert <commit>`. Only the Qwen quota used cannot be given back.

Agreed limits: no push or merge, no change to an existing test, no change to the scoring rules in [plan.md](plan.md), no new package, no download except the weather file, at most 10 Qwen calls. Anything beyond that is skipped and written under "Waiting for you".

## Decisions

| # | Who | Decision | Other option | Why | Commit |
|---|---|---|---|---|---|
| 1 | A | All sessions share this folder and branch, one at a time | A branch per session | Nothing to merge at the end | - |
| 2 | B | Weather file pinned at vega-datasets `8893ca9`, the last commit that changed it | The newest commit of the repo | The file's own history says when it last changed; size and blob hash match the ones we expected | d4c0e18 (T30) |
| 3 | B | `eval/tables/.gitattributes` keeps the CSV byte for byte | Rely on the repo's `eol=lf` rule | The hash must stay the same on any computer | d4c0e18 (T30) |
| 4 | B | An extreme number is the real value x 10 | A fixed huge number, or x 100 | Looks like a slipped decimal point; the plan's zero rule points to x 10 | a963a8f (T31) |
| 5 | B | Wrong spellings: `RAIN`, `Sun`; `rian`, `rainn`, `sunn`, `fgo`, `snwo`, `drizle`; 5 cells each | Other forms | An even split, so no one wrong form dominates a line of the score | a963a8f (T31) |
| 6 | B | Extra spaces: 8 on each of the 5 weather words | Random rows | All 5 padded words show up, in equal numbers | a963a8f (T31) |
| 7 | B | Each added copy lands at a random place in the file, so it can come before its original | Append copies at the end | Copies at the end would be too easy a pattern | a963a8f (T31) |
| 8 | B | Seed 1 for the first run | Any other | Fixed before any score was seen | a963a8f (T31) |
| 9 | B | A repeated row with no copy left is marked **removed**, its row counts as lost and its 6 cells as broken | Mark it missed | The plan: removed never counts as fixed; the mistake is gone only because rows went | 3d29b3d (T32) |
| 10 | B | Repeated row found = fewer than 2 copies left | Also count a changed cell on a copy | The planted thing is the extra row | 3d29b3d (T32) |
| 11 | B | When both copies survive and are changed, each clean cell counts once as broken | Count both rows | The clean table has that cell once | 3d29b3d (T32) |
| 12 | B | How far off averages every planted extreme that still has a value (fixed ones as 0), and shows how many | Only the unfixed ones | One number per column that any cleaner can be compared on | 3d29b3d (T32) |
| 13 | B | Inspector named an extreme number: an `outlier` issue on the column, or an `impossible_value` it added itself | Count any issue on the column | The rules already flag zeros and negatives, which say nothing about the planted values | 3d29b3d (T32) |
| 14 | B | Simple rules lowercase with a `merge_categories` mapping (only values that have a capital); trim is a separate step | One new "lowercase" operation | `src/` must not change | 010be9a (T33) |
| 15 | B | `eval.run` clears the simple rules' old folder before each run; `eval.score` refuses a result made from another messy file | Trust the folder | A stale result could be scored against a new key | 010be9a (T33) |
| 16 | B | The system run saves Qwen's replies in `seed-1/system/replies/` and refuses to overwrite them; with `EDA_AGENT_REPLIES` set to that folder it runs again free | Overwrite | Paid replies must not be lost by running twice | 978ab27 (T34) |
| 17 | B | The system run prints Qwen calls (retries count) and tokens | Read `llm_log.jsonl` by hand | T35 must report them | 978ab27 (T34) |
| 18 | B | "Named" counts only issues in Qwen's own reply | Count every issue after the Inspector's code | That code adds forgotten rule flags back, which would say Qwen noticed what it never mentioned | e0b5db0 (T34) |
| 19 | A | The real run went ahead before the code review | Wait for the user | The app starts no new session while the user is away. A scoring bug can be fixed and scored again free; the results say "not reviewed yet" | 54f98c8 (T35) |
| 20 | A | The scores were counted again by a separate script that uses nothing from `eval/` | Trust the scorer until the review | Both cleaners match on every number | 54f98c8 (T35) |
| 21 | A | The two real Qwen replies are saved in `eval/results/first-run-replies/` | Keep them only in `runs/`, which is not committed | Anyone can repeat the run free. They hold only words about the public weather table | 54f98c8 (T35) |
| 22 | B | `eval.score` scores only folders that hold `messy.sha256` | Also score a folder with cleaned files | `eval.run` writes the hash last, so a run that stopped with an error has none | 3ebe553 (review) |
| 23 | B | A planted word emptied to `''` or only spaces is **removed** | Mark it missed | The plan: an emptied cell is removed. No score of the first run changed | 3ebe553 (review) |

## Commands that matter

| Who | Command | What it did |
|---|---|---|
| B | `curl` of `data/seattle-weather.csv` at commit `8893ca9` | The only download: 48,219 bytes |
| B | `uv run python -m eval.run seattle-weather --cleaner rules` then `uv run python -m eval.score seattle-weather` | First score table, simple rules only, no AI |
| A | `uv run --env-file ../../../.env python -m eval.run seattle-weather --cleaner system` then `uv run python -m eval.score seattle-weather` | T35, the real run: 2 calls, 4,234 tokens in, 1,421 out, no retry. `.env` is in the main folder, three levels up. Run from this folder's top. If it fails after the Inspector call, `seed-1/system/replies/` holds only part: move that folder away before asking again |
| A | `$env:EDA_AGENT_REPLIES="runs/eval/seattle-weather/seed-1/system/replies"; uv run python -m eval.run seattle-weather --cleaner system; Remove-Item Env:EDA_AGENT_REPLIES` | Ran the saved real replies again, free (from the committed copy): same cleaned file, same score table |

## Known limits

- The "Did the Inspector name it?" line can miss a problem: for extreme numbers, an `impossible_value` flag from the rules that Qwen kept does not count, even if Qwen meant the planted value (row 13). Found in the code review, left as it is: the line is not part of the score.

## Full run: decisions

Way back to before this code: the local tag `before-full-run`. Limits: the same as above, except the downloads listed in the plan and at most 60 Qwen calls.

| # | Who | Decision | Other option | Why | Commit |
|---|---|---|---|---|---|
| 101 | B | County sales is pinned by its file hash; the query is `calendar_year=2020 AND cal_month_num=9` in a fixed `$order`, `$limit=20000`, asked 2026-12-24 | Ask without an order | The same query must give the same file | f0af913 (T36) |
| 102 | B | Weather gets its own full-run recipe (with the two new types); planting without a recipe is the first run, byte for byte (a test pins the three hashes) | Change the first run's recipe | Its saved replies are fingerprinted on that exact input | dab7723 (T37) |
| 103 | B | Spelling is a quarter capitals and the rest misspelled, in each kind of column (10 and 30; cars 4 and 12) | 40 of each | Same mix as the first run; keeps each type under 5% | dab7723 (T37) |
| 104 | B | Where the AI sees all values: a few wrong forms with several cells each. Where it sees 5: each cell its own wrong form | Same forms everywhere | Real typos scatter in a long column | dab7723 (T37) |
| 105 | B | Wrong spellings are made by code (swap two letters, drop one, double one; other capitals), new in each round | A hand list per table | One rule for all tables, checked by a test | dab7723 (T37) |
| 106 | B | For each wrong form, some rows of the right word are kept clean, so the right form is always the more common one | Plant freely | Otherwise nobody could know the right answer | dab7723 (T37) |
| 107 | B | Year and month columns get no extreme or negative numbers (`year`, `Model year`, `calendar_year`, `cal_month_num`) | Treat every number column alike | They are labels with few values; a planted one would be obvious and means nothing | dab7723 (T37) |
| 108 | B | Extreme numbers: under 1% of rows per column; negatives are split evenly over their columns | All in one column | Rule 16 | dab7723 (T37) |
| 109 | B | Text mistakes: spaces and only-spaces cells are split over the descriptive text columns; codes (`Transmission`, `Fuel type`, `item_code`) get none | Put all in one column | Trimming a code tests nothing, and a new value would push `Transmission` over 20 | dab7723 (T37) |
| 110 | B | First-run answer keys keep the old table, byte for byte; full-run keys get the new lines | One layout for both | The first run's table must not move | 390e826 (T38) |
| 111 | B | A decimal that differs only past the 12th digit counts as equal | Exact compare | Multiplying by 10 and back can lose the last digit; the first run's table is unchanged | 390e826 (T38) |
| 112 | B | Whole-number columns are compared as decimals | Cast to whole numbers | The cast would round 7.4999 to 7 and call it fixed | 390e826 (T38) |
| 113 | B | A cell made `''` in an only-spaces case counts as missing, so fixed | Missed | It is as empty as a missing value | 390e826 (T38) |
| 114 | B | Good cells broken as a share of the cells with no planted mistake | Of all cells | The planted ones cannot be "good" | 390e826 (T38) |
| 115 | B | Summary: per mistake type, a table counts only where it has that mistake; spread is the sample standard deviation over the 3 rounds | Count as 0 | County sales has no negatives, weather no "sees 5" column | 390e826 (T38) |
| 116 | B | Per table, the 3 rounds are added together; how far off is not in the summary | Average how far off over tables | Its units differ by column | 390e826 (T38) |
| 117 | B | Negative numbers count as named if Qwen kept the flag about negative values, or named an outlier or an impossible value itself; the run saves the flags for this | Count any impossible-value issue | A kept flag about zeros says nothing about negatives | 390e826 (T38) |
| 118 | B | Simple rules add the blank step only for a column that has only-spaces cells; capital forms are counted without edge spaces, ties go to lowercase | Always add it | A step with nothing to do would only add noise | 761f715 (T39) |
| 119 | B | The careful manager's "no" is saved as a decision from `you` | A new source name | `src/` must not change, and it stands in for a person | 761f715 (T39) |
| 120 | B | Box limits: 120 s, 1 GB memory with no swap, 128 processes, 2 CPUs, 50 MB of output, a 64 MB scratch folder | Looser or tighter | Far above what an 11,567-row table needs, small for this computer | 6bfd6c7 (T40) |
| 121 | B | The code and row labels go in on stdin and the result comes out on stdout; only the copy of the table is mounted | Mount a writable folder | A Windows mount has no size limit, so the box writes nothing to this computer | 6bfd6c7 (T40) |
| 122 | B | `/out` is a folder in memory the code may write to; nothing is read back from it | Read results from it | Rule 19 asks for one empty output folder | 6bfd6c7 (T40) |
| 123 | B | In the box, whole numbers load as `int64`, decimals as `float64`, everything else (dates too) as text | Parse dates | What a plain `read_csv` gives anyone | 6bfd6c7 (T40) |
| 124 | B | The image's name holds a hash of its files, and code runs only in that image | A fixed name | A changed box is never mistaken for the old one | 6bfd6c7 (T40) |
| 125 | B | The coder is sent exactly the text our Inspector is sent (same function), and nothing from the Inspector's answer | A summary of its own | Rule 21 | 84085e6 (T41) |
| 126 | B | Only known error names are sent back (Python's own, a few pandas and numpy ones, the box's limits); any other becomes "an error"; missing columns are named, new ones are not | Pass the name through | Code can make up a name that holds a cell | 84085e6 (T41) |
| 127 | B | Rows may come back removed or reordered, columns reordered; new or repeated labels, missing or new columns are refused | Exact order | The labels say which row is which | 84085e6 (T41) |
| 128 | B | Only three bad answers make a cleaner "failed"; a failed call, the call limit or a broken box stops the run | Count every error as failed | Those are not the cleaner's fault | 84085e6 (T41) |
| 129 | B | Full-run files live in `runs/eval-full/`, apart from the first run's `runs/eval/`; rounds are seeds 11, 12, 13 and the trial uses 99 | One shared folder | The trial must not be counted in the results | 21fb5df (T42) |
| 130 | B | Calls are counted in `runs/eval-full/calls.jsonl`, one line before each request; the Qwen client does not retry by itself | Count from the logs afterwards | A hidden retry would be a call nobody counted | 21fb5df (T42) |
| 131 | B | A whole answer is saved (text, why it ended, tokens), written in one step; a saved reply that no longer fits stops the run | Save the text only | A cut-off reply must replay the same way, and a changed question must never cost a new call by itself | 21fb5df (T42) |
| 132 | B | The summary uses only messy tables that every shown cleaner finished, and lists the rest | Average whatever is there | Unequal tables would compare unfairly | 21fb5df (T42) |
| 133 | B | `--cleaners system` fills both "Yes to all" and "Careful manager" | Two names | One answer serves both | 21fb5df (T42) |
| 134 | B | County sales: the letter `I` in front of every `item_code` (**approved by the user, 2026-12-24**) | Drop the column, or leave it a number | Otherwise `ingest` reads codes as numbers and the rules would cap them. 11,567 distinct codes before and after | f0af913 (T36) |
| 135 | B | Canada cars: one `Model` cell lost the space at its end (**approved by the user, 2026-12-24**) | Remove that row | The clean table must have no edge spaces. No two models or rows became the same | f0af913 (T36) |
| 136 | B | The box ends itself after 150 s (ours is 120): `timeout -s KILL` is process 1, and the eval reads that back before starting | A guard of our own | Signals from inside cannot stop process 1 | 227c5c9 (review) |
| 137 | B | Known limit: stopping `timeout` by tracing it is refused by a setting of this Docker's kernel (Yama 1). On a kernel without it the code might pause the clock; our own 120 s still applies | Write a guard that cannot be traced | Holds on this computer, and a test tries it | 227c5c9 (review) |
| 138 | B | Containers with our label older than 210 s (by Docker's clock) are removed when the box is checked | Remove all with the label | A second run's young box must not be touched | 227c5c9 (review) |
| 139 | B | A reply is `BadOutput` if it is not the expected shape, holds text no file can store, a whole number past 64 bits, or infinity or not-a-number in a number column (also as text) | Score them as wrong values | They would crash the run or show `inf` as "how far off" | 227c5c9 (review) |
| 140 | B | A file that cannot be written stops the run | Count it against the AI | It is not the code's fault | 227c5c9 (review) |
| 141 | B | The summary averages only rounds every table in it has; every missing table and round is named | Average what each round has | A round with fewer tables is not comparable | 227c5c9 (review) |
| 142 | B | A Docker command that fails or answers nonsense is a `BoxError`, also if it surfaces as a `ValueError` inside the coder's check: the run stops and no try is counted | Count it as a bad answer | It would mark the AI "failed" for Docker's trouble | 3e7f181 (review) |
| 143 | B | **Negative numbers are marked like extreme numbers** (**the user's yes, 2026-12-25**); one line of `tests/test_eval_score_full.py` corrected with that yes (`BY_HAND["negative"]`) | Keep them missed | Closer to the real value is better, and the two kinds should be judged alike | 449ad7f (negatives) |
| 144 | B | How far off negatives still are is shown in its own block, per table; the summary adds "Negative numbers softened" | One block for both | A x10 number and a minus sign are different distances | 449ad7f (negatives) |
| 145 | A | The replies of the full run are saved in `eval/results/full-run-replies/` | Keep them only in `runs/` | Anyone can repeat the run free. They hold only words about public tables | 3cdb838 (T43) |
| 146 | A | An "all mistakes found" line in the results, counted by a separate script; the four tables count equally | Only the lines per type | The project goal is about finding mistakes overall. The results say it depends on the mix we planted | 3cdb838 (T43) |
| 147 | A | The README is not changed yet | Add the scores now | The user has not seen them | 3cdb838 (T43) |
| 148 | A | Tokens are counted once per paid call: each saved DeepSeek reply keeps its number in the shared call file | Add up all saved replies | Replies are copied between versions; a plain sum would have hit the 500,000 limit falsely in the final check | e6f3756 (T44) |
| 149 | A | In `planner_v2` an old rule points to "the missing id rule below" instead of "next rule" | Leave the plan's two changes only | The new rule sits in between, so the pointer was wrong | 9fb3a86 (T46) |
| 150 | A | The test replies were recorded again with 13 Qwen calls, not 3 | Tell Qwen to leave zero prices alone | Qwen now empties 12 zero prices in the sample: no customer, no description. Two lines in existing tests added with the user's yes (2026-12-26) | db480ab, e7bc2cd (T46) |
| 151 | B | A re-clean compares a condition on a number column as a number (`0` = `0.0`) (**the user's yes, 2026-12-26**) | Keep comparing text | The app asked twice about the same fix | e7bc2cd (T46) |
| 152 | B | A paid run is refused if any version was answered by another model; a date must be one DuckDB can read | Only check the version's own folder; accept what Python reads | Found by the medium review | 6242131 (review) |
| 153 | A | Not fixed: a re-clean may keep an old yes for whole numbers above 2^53 that differ only in how they are written | Fix it | Too rare to matter now | - |
| 154 | B | Every answer of the AI to the two space flags is replaced by code's fix, except a trim that already runs by itself | Keep a wrong fix next to code's | It would run on top of it, such as filling the cells just emptied | d610a76, f6e1832 (T48) |
| 155 | A | Version a is not asked again on rounds 14 to 16: it replays the answers of ab | 24 more calls | Planned that way; A and B send the AI the same questions | - (T49) |

## Full run: commands that matter

| Who | Command | What it did |
|---|---|---|
| B | `docker pull python:3.12-slim-bookworm`, then `uv run python -m eval.box build` | The box image, from the pinned digest and 4 packages pinned by hash |
| B | `uv run python -m eval.full run --cleaners rules`, then `uv run python -m eval.full summary` | Simple rules on the 6 messy tables there are (weather, Gapminder), free |
| A | `uv run --env-file ../../../.env python -m eval.full run --tables county-sales --seeds 99`, then `uv run python -m eval.full summary --tables county-sales --seeds 99` | The trial: 3 calls, no retry |
| A | `uv run --env-file ../../../.env python -m eval.full run`, then `uv run python -m eval.full summary` | The full run: 36 calls, no retry, 39 of 60 with the trial. The same command goes on after a stop. Summary also lands in `runs/eval-full/summary.txt` |
| next | After any change to planting, cleaners, the box or a prompt: delete the table folders in `runs/eval-full/`, never `calls.jsonl` | A folder counts as finished if the messy file is the same, so it does not notice such a change. `calls.jsonl` is the 60-call count |

## Waiting for you

- Nothing is waiting. The two T36 questions got a yes from the user on 2026-12-24 (rows 134 and 135).
