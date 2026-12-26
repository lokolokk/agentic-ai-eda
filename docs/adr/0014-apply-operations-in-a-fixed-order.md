---
status: accepted
date: 2026-12-14
---

# Apply approved operations in a fixed order by kind

Clean runs approved operations in one fixed order, whatever order the Planner ranked them in: merge, trim, blank→missing, drop duplicates, drop rows, empty cells, cap, fill, convert. Every operation and its numbers were planned on the original data, so the order keeps each one as close as possible to what the Planner saw and the user approved:

- Merge goes first because its mappings name the raw values (`"MUG "`, with the space).
- Trim goes before drop duplicates, or `"MUG "` and `"MUG"` survive as two rows.
- Empty cells (`empty_cells_where`, added 2026-12-26) goes after drop rows and before cap. A row that is dropped needs no emptying, and cap would first pull a `-4.5` up to its limit, so `< 0` would no longer match it.
- Cap goes before fill, or an approved fill of 0 under a lower limit of 5 is silently raised to 5.
- Convert goes last, so every other operation compares values in the type it was planned for. As text, `"9" > "17000"` is true.

The literature gives no single standard order (Rahm & Do 2000; de Jonge & van der Loo; AutoDCWorkflow), only a broad shape (formats, then duplicates, then missing values, then outliers), which this follows.

## Considered options

- **Plan order:** rejected. The result would depend on the ranking: a duplicate survives if dedup is ranked above trim.
- **Convert early ("fix types first"):** rejected. Operations planned on the old type would run on the new one. Text→number early, number→text late closes two small gaps but brings back that risk.

## Consequences

- A fill on the same column also fills the cells that were just emptied, with the value shown at the prompt. That is shown as more than planned.
- Convert last leaves two small gaps: values that fail to convert become missing after fill has run, and rows such as `"12"` and `"12.0"` only become duplicates after convert. The report shows both from the cleaned profile.
- Counts can differ from the prompt (an earlier operation removed rows). That is shown as planned vs actual, not treated as a failure.
