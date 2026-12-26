"""Clean: apply the approved operations to the data. Plain code, no LLM.

Operations run in a fixed order by kind, whatever order the Planner ranked them in (ADR-0014).
Each kind has one apply function. It returns the SQL for the next state of the table, and
`clean` runs it into a new table, which it keeps or drops after the cell check (undo).
"""

import glob
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import duckdb

from eda_agent.approval import describe
from eda_agent.schemas import (
    ROW_ID,
    CellCheck,
    CleanedOperation,
    CleaningLog,
    Impact,
    Operation,
    PlannedOperation,
    SavedPlan,
    reserved_name,
)
from eda_agent.stages.impact import BLANK, EDGES, PADDED, TARGET_TYPES, condition, quote
from eda_agent.stages.verify import ROW_OPERATIONS, cell_check

# The fixed order. Python's sort is stable, so two operations of one kind keep the plan order.
ORDER = (
    "merge_categories",
    "trim_whitespace",
    "blank_to_missing",
    "drop_duplicates",
    "drop_rows_where",
    "empty_cells_where",
    "cap_outliers",
    "fill_missing",
    "parse_type",
)


@dataclass(frozen=True)
class Source:
    """The table an operation reads: its name, and the type of each of its columns."""

    name: str
    types: dict[str, str]  # column name -> DuckDB type, without the hidden row number


Sql = tuple[str, list]  # a SELECT over the source, and its bound values
Apply = Callable[[Operation, Impact, Source], Sql]  # impact holds the promised numbers


def _trim(op: Operation, _: Impact, src: Source) -> Sql:
    col = quote(op.column)
    # Only text with content and edge whitespace changes: a whitespace-only cell is blank's.
    edges = f"regexp_replace({col}, '{EDGES}', '', 'g')"
    cut = f"CASE WHEN regexp_matches({col}, '{PADDED}') THEN {edges} ELSE {col} END"
    return f"SELECT * REPLACE ({cut} AS {col}) FROM {src.name}", []


def _blank_to_missing(op: Operation, _: Impact, src: Source) -> Sql:
    col = quote(op.column)
    blank = f"CASE WHEN regexp_matches({col}, '{BLANK}') THEN NULL ELSE {col} END"
    return f"SELECT * REPLACE ({blank} AS {col}) FROM {src.name}", []


def _merge(op: Operation, _: Impact, src: Source) -> Sql:
    col = quote(op.column)
    changing = [pair for pair in op.mapping if pair.old != pair.new]
    if not changing:
        return f"SELECT * FROM {src.name}", []
    # One CASE, so every old value is looked up in the original column: no chains.
    cases = " ".join(f"WHEN {col} = ? THEN ?" for _ in changing)
    params = [value for pair in changing for value in (pair.old, pair.new)]
    return f"SELECT * REPLACE (CASE {cases} ELSE {col} END AS {col}) FROM {src.name}", params


def _drop_duplicates(op: Operation, _: Impact, src: Source) -> Sql:
    # Rows are equal if every column except the hidden number is equal (missing equals missing).
    # The first of each group stays. This is the same count as `SELECT DISTINCT *` in `measure`.
    same = ", ".join(quote(name) for name in src.types)
    window = f"row_number() OVER (PARTITION BY {same} ORDER BY {ROW_ID})"
    return f"SELECT * FROM {src.name} QUALIFY {window} = 1", []


def _drop_rows_where(op: Operation, _: Impact, src: Source) -> Sql:
    test, params = condition(quote(op.column), src.types[op.column], op)
    # IS NOT TRUE, not NOT: a missing value is not "less than 0", so that row stays.
    return f"SELECT * FROM {src.name} WHERE ({test}) IS NOT TRUE", params


def _empty_cells_where(op: Operation, _: Impact, src: Source) -> Sql:
    col = quote(op.column)
    test, params = condition(col, src.types[op.column], op)
    # A missing value matches no test, so it takes the ELSE and stays missing.
    case = f"CASE WHEN {test} THEN NULL ELSE {col} END"
    return f"SELECT * REPLACE ({case} AS {col}) FROM {src.name}", params


def _cap(op: Operation, impact: Impact, src: Source) -> Sql:
    if impact.cap_low is None or impact.cap_high is None:
        return f"SELECT * FROM {src.name}", []  # nothing to cap with (an empty column)
    col, dtype = quote(op.column), src.types[op.column]
    # The limits are the promised ones, never recomputed. CAST keeps the column's own type, and a
    # missing value matches neither test, so it stays missing (least/greatest would fill it).
    low, high = f"CAST(? AS {dtype})", f"CAST(? AS {dtype})"
    case = f"CASE WHEN {col} < ? THEN {low} WHEN {col} > ? THEN {high} ELSE {col} END"
    params = [impact.cap_low, impact.cap_low, impact.cap_high, impact.cap_high]
    return f"SELECT * REPLACE ({case} AS {col}) FROM {src.name}", params


def _fill(op: Operation, impact: Impact, src: Source) -> Sql:
    if impact.fill_value is None:
        return f"SELECT * FROM {src.name}", []  # nothing to fill with
    col, dtype = quote(op.column), src.types[op.column]
    # The promised value, cast to the column's type (a date or a fixed number arrives as text).
    return f"SELECT * REPLACE (coalesce({col}, CAST(? AS {dtype})) AS {col}) FROM {src.name}", [
        impact.fill_value
    ]


def _convert(op: Operation, _: Impact, src: Source) -> Sql:
    col = quote(op.column)
    if op.target_type == "text":
        return f"SELECT * REPLACE (CAST({col} AS VARCHAR) AS {col}) FROM {src.name}", []
    # TRY_CAST: a value that does not convert becomes missing. The prompt said how many.
    kind = TARGET_TYPES[op.target_type]
    return f"SELECT * REPLACE (TRY_CAST({col} AS {kind}) AS {col}) FROM {src.name}", []


APPLY: dict[str, Apply] = {
    "merge_categories": _merge,
    "trim_whitespace": _trim,
    "blank_to_missing": _blank_to_missing,
    "drop_duplicates": _drop_duplicates,
    "drop_rows_where": _drop_rows_where,
    "empty_cells_where": _empty_cells_where,
    "cap_outliers": _cap,
    "fill_missing": _fill,
    "parse_type": _convert,
}


def clean(
    parquet_path: Path, saved: SavedPlan, run_dir: Path, *, apply: dict[str, Apply] | None = None
) -> CleaningLog:
    """Apply the approved operations, check each one, and write the cleaned data and its log.

    After each operation a cell check compares every cell with the table before it. An operation
    that went out of scope is undone: its result is thrown away and cleaning goes on from the
    table before it. Writes `cleaned.parquet`, `cleaned.csv`, `cleaned_rows.parquet` (the input row
    number of each cleaned row) and `cleaning_log.json`. The input
    file is only read, and the hidden row number is not written out. `apply` swaps in other apply
    functions (the tests use it to make an operation misbehave).
    """
    apply = apply or APPLY
    approved = sorted(
        (p for p in saved.operations if p.decision.approved),
        key=lambda p: ORDER.index(p.operation.op),
    )
    source = glob.escape(str(parquet_path))  # DuckDB reads [ ] * ? in a path as a pattern
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        types = {
            name: dtype
            for name, dtype, *_ in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)", [source]
            ).fetchall()
        }
        if (clash := reserved_name(types)) is not None:
            raise ValueError(f"column name {clash} is reserved: cleaning needs it for itself")
        con.execute(
            f"CREATE TABLE table_0 AS SELECT file_row_number AS {ROW_ID}, "
            "* EXCLUDE (file_row_number) FROM read_parquet(?, file_row_number=true)",
            [source],
        )
        current = "table_0"
        rows_before = _count(con, current)
        done: list[CleanedOperation] = []
        for number, planned in enumerate(approved, start=1):
            current, entry = _run(con, apply, planned, current, f"table_{number}", types)
            done.append(entry)
        # Back in input order, without the hidden number.
        out = con.sql(f"SELECT * EXCLUDE ({ROW_ID}) FROM {current} ORDER BY {ROW_ID}")
        out.write_parquet(str(run_dir / "cleaned.parquet"))
        out.write_csv(str(run_dir / "cleaned.csv"), header=True)
        # Row k here is row k of cleaned.parquet: the input row it came from (0-based). A separate
        # file, so the cleaned data has no extra column and before_after can show changed cells.
        con.sql(f"SELECT {ROW_ID} AS input_row FROM {current} ORDER BY {ROW_ID}").write_parquet(
            str(run_dir / "cleaned_rows.parquet")
        )
        log = CleaningLog(rows_before=rows_before, rows_after=_count(con, current), operations=done)
    (run_dir / "cleaning_log.json").write_text(log.model_dump_json(indent=2), encoding="utf-8")
    return log


def _run(
    con: duckdb.DuckDBPyConnection,
    apply: dict[str, Apply],
    planned: PlannedOperation,
    current: str,
    new: str,
    types: dict[str, str],
) -> tuple[str, CleanedOperation]:
    """Run one operation into `new`, cell check it, and keep it or throw it away.

    Returns the table cleaning goes on from (`new` if it stayed in scope, else `current`) and
    the log line. An undone operation reports nothing done: its change was taken back.
    """
    op = planned.operation
    sql, params = apply[op.op](op, planned.impact, Source(current, types))
    converted = _count(con, current, op.column) if op.op == "parse_type" else 0
    lost = 0
    try:
        con.execute(f"CREATE TABLE {new} AS {sql}", params)
        check = cell_check(con, current, new, op, ROW_ID)
        if op.op == "parse_type" and check.in_scope:
            lost = max(converted - _count(con, new, op.column), 0)
    except duckdb.Error as error:
        # A crash undoes this one operation; the others still run.
        check = CellCheck(in_scope=False, problem=f"error: {str(error).splitlines()[0]}")
    if check.in_scope:
        con.execute(f"DROP TABLE {current}")
        keep, actual = new, _actual(op, check, converted)
    else:
        con.execute(f"DROP TABLE IF EXISTS {new}")
        keep, actual, lost = current, 0, 0
    return keep, CleanedOperation(
        issue_id=op.issue_id,
        description=describe(op),
        column=op.column,
        unit=planned.impact.unit,
        planned=planned.impact.count,
        actual=actual,
        status="applied" if check.in_scope else "undone",
        more_than_planned=check.in_scope and actual > planned.impact.count,
        lost=lost,
        check=check,
    )


def _actual(op: Operation, check: CellCheck, converted: int) -> int:
    """What the operation did: rows removed, cells converted, or cells changed."""
    if op.op in ROW_OPERATIONS:
        return check.rows_removed
    if op.op == "parse_type":
        # Converting 17850 to "17850" changes no text, so count the cells it converted.
        return converted
    return check.changed_cells.get(op.column, 0)


def _count(con: duckdb.DuckDBPyConnection, table: str, column: str | None = None) -> int:
    """Rows in the table, or the cells of one column that are not missing."""
    target = "*" if column is None else quote(column)
    return con.execute(f"SELECT count({target}) FROM {table}").fetchall()[0][0]
