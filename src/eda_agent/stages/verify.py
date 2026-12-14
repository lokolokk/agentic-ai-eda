"""Verify: compare every cell before and after one operation. Plain code, no LLM (ADR-0005).

Each operation has a scope: a cell operation may change its own column's cells and nothing
else; a row operation may remove whole rows and nothing else. Anything outside it fails.
"""

import duckdb

from eda_agent.schemas import CellCheck, Operation
from eda_agent.stages.impact import quote

ROW_OPERATIONS = ("drop_duplicates", "drop_rows_where")


def cell_check(
    con: duckdb.DuckDBPyConnection, before: str, after: str, op: Operation, row_id: str
) -> CellCheck:
    """Compare two tables that share a hidden row number. `before` and `after` are table names."""
    old, new = _columns(con, before, row_id), _columns(con, after, row_id)
    problems: list[str] = []
    if set(old) != set(new):
        gone, extra = sorted(set(old) - set(new)), sorted(set(new) - set(old))
        problems.append(f"columns changed (lost {gone}, added {extra})")
    kept = [name for name in old if name in new]
    rid = quote(row_id)

    removed = _number(
        con, f"SELECT count(*) FROM {before} WHERE {rid} NOT IN (SELECT {rid} FROM {after})"
    )
    # A row is added if its number was not there before, or if a number now appears twice.
    added = _number(
        con,
        f"SELECT (SELECT count(*) FROM {after} WHERE {rid} NOT IN (SELECT {rid} FROM {before})) "
        f"+ (SELECT count(*) - count(DISTINCT {rid}) FROM {after})",
    )
    changed = _changed_cells(con, before, after, kept, rid)

    if added:
        problems.append(f"added {added} rows")
    if op.op in ROW_OPERATIONS:
        if changed:
            problems.append(f"changed cells in rows it kept ({_list(changed)})")
    else:
        if removed:
            problems.append(f"removed {removed} rows")
        other = {name: n for name, n in changed.items() if name != op.column}
        if other:
            problems.append(f"changed other columns ({_list(other)})")
    return CellCheck(
        changed_cells=changed,
        rows_removed=removed,
        rows_added=added,
        in_scope=not problems,
        problem="; ".join(problems),
    )


def _changed_cells(
    con: duckdb.DuckDBPyConnection, before: str, after: str, names: list[str], rid: str
) -> dict[str, int]:
    """Cells that differ, per column, for the rows both tables hold.

    Both sides are compared as text with IS DISTINCT FROM: a missing value turning into a value
    (or back) counts, and "12" turning into 12 does not.
    """
    if not names:
        return {}
    counts = ", ".join(
        f"count(*) FILTER (WHERE CAST(b.{quote(n)} AS VARCHAR) "
        f"IS DISTINCT FROM CAST(a.{quote(n)} AS VARCHAR))"
        for n in names
    )
    row = con.execute(
        f"SELECT {counts} FROM {before} b JOIN {after} a ON b.{rid} = a.{rid}"
    ).fetchall()[0]
    return {name: n for name, n in zip(names, row, strict=True) if n}


def _columns(con: duckdb.DuckDBPyConnection, table: str, row_id: str) -> list[str]:
    return [
        name
        for name, *_ in con.execute(f"DESCRIBE SELECT * FROM {table}").fetchall()
        if name != row_id
    ]


def _number(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    return con.execute(sql).fetchall()[0][0]


def _list(counts: dict[str, int]) -> str:
    return ", ".join(f"{name}: {n}" for name, n in counts.items())
