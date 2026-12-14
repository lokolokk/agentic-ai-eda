"""Clean: apply the approved operations to the data. Plain code, no LLM.

Operations run in a fixed order by kind, whatever order the Planner ranked them in (ADR-0014).
Each kind has one apply function. It returns the SQL for the next state of the table, and
`clean` runs it into a new table, so a later step can keep or drop the new state (undo, T5).
"""

import glob
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import duckdb

from eda_agent.approval import describe
from eda_agent.schemas import CleanedOperation, CleaningLog, Operation, SavedPlan
from eda_agent.stages.impact import BLANK, EDGES, PADDED, condition, quote

ROW_ID = "__row_id"  # hidden: the row's place in the input, so steps can be compared cell by cell

# The fixed order. Python's sort is stable, so two operations of one kind keep the plan order.
ORDER = (
    "merge_categories",
    "trim_whitespace",
    "blank_to_missing",
    "drop_duplicates",
    "drop_rows_where",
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
Apply = Callable[[Operation, Source], Sql]


def _trim(op: Operation, src: Source) -> Sql:
    col = quote(op.column)
    # Only text with content and edge whitespace changes: a whitespace-only cell is blank's.
    edges = f"regexp_replace({col}, '{EDGES}', '', 'g')"
    cut = f"CASE WHEN regexp_matches({col}, '{PADDED}') THEN {edges} ELSE {col} END"
    return f"SELECT * REPLACE ({cut} AS {col}) FROM {src.name}", []


def _blank_to_missing(op: Operation, src: Source) -> Sql:
    col = quote(op.column)
    blank = f"CASE WHEN regexp_matches({col}, '{BLANK}') THEN NULL ELSE {col} END"
    return f"SELECT * REPLACE ({blank} AS {col}) FROM {src.name}", []


def _merge(op: Operation, src: Source) -> Sql:
    col = quote(op.column)
    changing = [pair for pair in op.mapping if pair.old != pair.new]
    if not changing:
        return f"SELECT * FROM {src.name}", []
    # One CASE, so every old value is looked up in the original column: no chains.
    cases = " ".join(f"WHEN {col} = ? THEN ?" for _ in changing)
    params = [value for pair in changing for value in (pair.old, pair.new)]
    return f"SELECT * REPLACE (CASE {cases} ELSE {col} END AS {col}) FROM {src.name}", params


def _drop_duplicates(op: Operation, src: Source) -> Sql:
    # Rows are equal if every column except the hidden number is equal (missing equals missing).
    # The first of each group stays. This is the same count as `SELECT DISTINCT *` in `measure`.
    same = ", ".join(quote(name) for name in src.types)
    window = f"row_number() OVER (PARTITION BY {same} ORDER BY {ROW_ID})"
    return f"SELECT * FROM {src.name} QUALIFY {window} = 1", []


def _drop_rows_where(op: Operation, src: Source) -> Sql:
    test, params = condition(quote(op.column), src.types[op.column], op)
    # IS NOT TRUE, not NOT: a missing value is not "less than 0", so that row stays.
    return f"SELECT * FROM {src.name} WHERE ({test}) IS NOT TRUE", params


APPLY: dict[str, Apply] = {
    "merge_categories": _merge,
    "trim_whitespace": _trim,
    "blank_to_missing": _blank_to_missing,
    "drop_duplicates": _drop_duplicates,
    "drop_rows_where": _drop_rows_where,
}


def clean(parquet_path: Path, saved: SavedPlan, run_dir: Path) -> CleaningLog:
    """Apply the approved operations and write `cleaned.parquet` and `cleaned.csv`.

    The input file is only read. The hidden row number is not written out.
    """
    steps = sorted(
        (p for p in saved.operations if p.decision.approved),
        key=lambda p: ORDER.index(p.operation.op),
    )
    for step in steps:
        if step.operation.op not in APPLY:
            raise ValueError(f"{step.operation.op} is not built yet")
    source = glob.escape(str(parquet_path))  # DuckDB reads [ ] * ? in a path as a pattern
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        types = {
            name: dtype
            for name, dtype, *_ in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)", [source]
            ).fetchall()
        }
        if ROW_ID in types:
            raise ValueError(
                f"the data has a column called {ROW_ID}, which cleaning needs for itself"
            )
        con.execute(
            f"CREATE TABLE step0 AS SELECT file_row_number AS {ROW_ID}, "
            "* EXCLUDE (file_row_number) FROM read_parquet(?, file_row_number=true)",
            [source],
        )
        current = "step0"
        rows_before = _count(con, current)
        done: list[CleanedOperation] = []
        for number, step in enumerate(steps, start=1):
            sql, params = APPLY[step.operation.op](step.operation, Source(current, types))
            con.execute(f"CREATE TABLE step{number} AS {sql}", params)
            con.execute(f"DROP TABLE {current}")
            current = f"step{number}"
            done.append(
                CleanedOperation(
                    issue_id=step.operation.issue_id,
                    description=describe(step.operation),
                    planned=step.impact.count,
                    unit=step.impact.unit,
                )
            )
        # Back in input order, without the hidden number.
        out = con.sql(f"SELECT * EXCLUDE ({ROW_ID}) FROM {current} ORDER BY {ROW_ID}")
        out.write_parquet(str(run_dir / "cleaned.parquet"))
        out.write_csv(str(run_dir / "cleaned.csv"), header=True)
        return CleaningLog(
            rows_before=rows_before, rows_after=_count(con, current), operations=done
        )


def _count(con: duckdb.DuckDBPyConnection, table: str) -> int:
    return con.execute(f"SELECT count(*) FROM {table}").fetchall()[0][0]
