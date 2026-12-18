"""Mask: what Qwen may see of a table or a profile (ADR-0009). Plain code, no LLM.

A number with fewer than MIN_ROWS rows behind it is hidden, and code hides more where what is
left would give it away. The user, `insights.json` and the report keep everything; only the copy
sent to Qwen is masked. Where the rule is "when in doubt, hide": a row that does not know its
rows (`n` is None) is hidden.

Totals tables (`mask_table`). Total minus the rows shown is what the hidden rows add up to, so if
that is under MIN_ROWS rows, more goes: the Others row first (it is the least useful), else the
shown group with the fewest rows, until the rest is 0 or at least MIN_ROWS rows. A histogram is
hidden whole: its bar edges are made from the smallest and largest value (20 equal bars), so any
shown bar gives them away.

Profiles (`mask_profile`, used after cleaning). The smallest and largest value of a column, and
the shortest and longest text, are each one row's value, so they go. Mean and std go when fewer
than MIN_ROWS rows have a number. Values and shapes with fewer than MIN_ROWS rows leave their
lists, with the same rule for what is left when the list is complete.
"""

from eda_agent.schemas import ColumnProfile, Profile, TotalsTable, ValueCount

MIN_ROWS = 5
HIDDEN = f"hidden from the AI: fewer than {MIN_ROWS} rows behind it"  # why a claim was dropped


def mask_table(table: TotalsTable) -> TotalsTable:
    """The rows of `table` that Qwen may see."""
    if table.spec.type == "histogram":
        return table.model_copy(update={"rows": []})
    rows = table.rows
    hidden = {i for i, r in enumerate(rows) if r.n is None or r.n < MIN_ROWS}
    total = next((i for i, r in enumerate(rows) if r.kind == "total"), None)
    while total is not None and total not in hidden:
        parts = [i for i in range(len(rows)) if i != total and i not in hidden]
        left = (rows[total].n or 0) - sum(rows[i].n or 0 for i in parts)
        if left == 0 or left >= MIN_ROWS:
            break
        others = [i for i in parts if rows[i].kind == "others"]
        if others:
            hidden.add(others[0])
        elif parts:
            hidden.add(min(parts, key=lambda i: (rows[i].n or 0, -i)))
        else:
            hidden.add(total)
    return table.model_copy(update={"rows": [r for i, r in enumerate(rows) if i not in hidden]})


def mask_profile(profile: Profile) -> Profile:
    """The profile of cleaned data as Qwen may see it."""
    columns = [_mask_column(c, profile.rows - c.nulls) for c in profile.columns]
    return profile.model_copy(update={"columns": columns})


def _mask_column(column: ColumnProfile, filled: int) -> ColumnProfile:
    update: dict = {
        "min": None,
        "max": None,
        "min_length": None,
        "max_length": None,
        "top_values": _mask_counts(column.top_values, filled),
        "shapes": _mask_counts(column.shapes, filled),
    }
    if filled < MIN_ROWS:
        update |= {"mean": None, "std": None}
    return column.model_copy(update=update)


def _mask_counts(items: list[ValueCount], filled: int) -> list[ValueCount]:
    kept = [v for v in items if v.count >= MIN_ROWS]
    if sum(v.count for v in items) == filled:  # a complete list: the rest is what is hidden
        while kept and 0 < filled - sum(v.count for v in kept) < MIN_ROWS:
            kept.remove(min(reversed(kept), key=lambda v: v.count))
    return kept
