"""Impact: count the rows or cells each operation would touch. Plain code, no LLM.

It only reads. Values from the plan are bound as query parameters, never pasted into SQL, and
numbers are bound as numbers, so `Quantity < 4.5` works on a whole-number column.
"""

import math
import re
from pathlib import Path

import duckdb

from eda_agent.schemas import CleaningPlan, Impact, Operation, code_fix, is_lossless
from eda_agent.stages.profile import NUMBER_TYPES

COMPARE = {"==": "=", "!=": "<>", "<": "<", "<=": "<=", ">": ">", ">=": ">="}
TARGET_TYPES = {"integer": "BIGINT", "decimal": "DOUBLE", "date": "DATE", "timestamp": "TIMESTAMP"}
# Whitespace is `\s` everywhere (profile, here, and the cleaning in milestone 4), never trim().
PADDED = r"^\s+\S|\S\s+$"  # content plus edge spaces; whitespace-only cells are blanks
EDGES = r"^\s+|\s+$"
BLANK = r"^\s*$"


def quote(name: str) -> str:
    """A column name from the user's file, made safe to put in SQL. Clean and verify use it too."""
    return '"' + name.replace('"', '""') + '"'


def measure(parquet_path: Path, plan: CleaningPlan) -> list[Impact]:
    """One Impact per operation, in plan order. Changes nothing."""
    # Code's own emptying runs first and nobody can refuse it, so what follows finds more missing.
    emptied = {
        o.column for o in plan.operations if o.op == "blank_to_missing" and code_fix(o.issue_id)
    }
    with duckdb.connect() as con:
        con.read_parquet(str(parquet_path)).create_view("input")
        rows = con.execute("SELECT count(*) FROM input").fetchall()[0][0]
        types = {name: dtype for name, dtype, *_ in con.execute("DESCRIBE input").fetchall()}
        impacts = []
        for op in plan.operations:
            seen = "SELECT * FROM input"
            sees_missing = op.op == "fill_missing" or (
                op.op == "drop_rows_where" and op.operator == "is_missing"
            )
            if sees_missing and op.column in emptied:
                col = quote(op.column)
                blank = f"CASE WHEN regexp_matches({col}, '{BLANK}') THEN NULL ELSE {col} END"
                seen = f"SELECT * REPLACE ({blank} AS {col}) FROM input"
            con.execute(f"CREATE OR REPLACE VIEW data AS {seen}")
            impacts.append(_measure(con, op, types, rows))
        return impacts


def _measure(
    con: duckdb.DuckDBPyConnection, op: Operation, types: dict[str, str], rows: int
) -> Impact:
    col = quote(op.column)
    dtype = types.get(op.column, "")
    unit, detail, all_convert = "cells", "", False
    fill_value: int | float | str | None = None
    cap_low = cap_high = None
    lost = 0

    def count(where: str, params: list | None = None) -> int:
        sql = f"SELECT count(*) FROM data WHERE {where}"
        return con.execute(sql, params or []).fetchall()[0][0]

    match op.op:
        case "drop_duplicates":
            unit = "rows"
            distinct = con.execute("SELECT count(*) FROM (SELECT DISTINCT * FROM data)")
            found = rows - distinct.fetchall()[0][0]
        case "drop_rows_where":
            unit = "rows"
            found = count(*condition(col, dtype, op))
        case "empty_cells_where":
            found = count(*condition(col, dtype, op))
        case "fill_missing":
            found = count(f"{col} IS NULL")
            fill_value = _fill_value(con, col, op, dtype)
            detail = f"fill with {'nothing' if fill_value is None else _number(fill_value)}"
        case "trim_whitespace":
            found = count(f"regexp_matches({col}, '{PADDED}')")
        case "blank_to_missing":
            found = count(f"regexp_matches({col}, '{BLANK}')")
        case "merge_categories":
            changing = [p for p in op.mapping if p.old != p.new]
            marks = ", ".join("?" for _ in changing)
            found = count(f"{col} IN ({marks})", [p.old for p in changing]) if changing else 0
        case "cap_outliers":
            low, high = cap_limits(con, col, op.method)
            if low is None or high is None:
                found, detail = 0, "no values"
            else:
                if is_whole(dtype):  # a whole-number column keeps whole numbers
                    low, high = whole_limits(low, high)
                found = count(f"{col} < ? OR {col} > ?", [low, high])
                cap_low, cap_high = float(low), float(high)
                detail = f"limits {_number(low)} to {_number(high)}"
        case "parse_type":
            found = count(f"{col} IS NOT NULL")
            all_convert = _round_trips(con, col, op.target_type)
            lost = _lost(con, col, op.target_type)
        case _:
            raise ValueError(f"unknown operation {op.op}")
    return Impact(
        issue_id=op.issue_id,
        count=found,
        unit=unit,
        pct=round(100 * found / rows, 2) if rows else 0.0,
        detail=detail,
        all_convert=all_convert,
        lossless=is_lossless(op, all_convert=all_convert),
        fill_value=fill_value,
        cap_low=cap_low,
        cap_high=cap_high,
        lost=lost,
    )


def condition(col: str, dtype: str, op: Operation) -> tuple[str, list]:
    if op.operator == "is_missing":
        return f"{col} IS NULL", []
    sql_operator = COMPARE[op.operator]
    if dtype in NUMBER_TYPES:
        number = int(op.value) if re.fullmatch(r"-?\d+", op.value) else float(op.value)
        return f"{col} {sql_operator} ?", [number]
    if dtype == "VARCHAR":
        return f"{col} {sql_operator} ?", [op.value]
    return f"{col} {sql_operator} CAST(? AS {dtype})", [op.value]


def same_rows(parquet_path: Path, first: Operation, second: Operation) -> bool:
    """True if two conditions on one column hit exactly the same rows of the input, at least one."""
    col = quote(first.column)
    with duckdb.connect() as con:
        con.read_parquet(str(parquet_path)).create_view("data")
        types = {name: dtype for name, dtype, *_ in con.execute("DESCRIBE data").fetchall()}
        one, first_values = condition(col, types[first.column], first)
        two, second_values = condition(col, types[second.column], second)
        sql = (
            f"SELECT count(*) FILTER (WHERE ({one}) IS TRUE), "
            f"count(*) FILTER (WHERE (({one}) IS TRUE) <> (({two}) IS TRUE)) FROM data"
        )
        hit, differ = con.execute(sql, first_values * 2 + second_values).fetchall()[0]
    return hit > 0 and differ == 0


def castable(value: str, dtype: str) -> bool:
    """True if DuckDB can read `value` as `dtype`, so comparing a column of that type works."""
    with duckdb.connect() as con:
        sql = f"SELECT TRY_CAST(? AS {dtype}) IS NOT NULL"
        return con.execute(sql, [value]).fetchall()[0][0]


def _fill_value(
    con: duckdb.DuckDBPyConnection, col: str, op: Operation, dtype: str
) -> int | float | str | None:
    """The value a fill would write, or None if there is nothing to fill with.

    A whole-number column gets a whole number (rounded). Numbers stay numbers; anything else
    (text, dates) is kept as text, which Clean casts back to the column type.
    """
    if op.method == "fixed":
        return op.value
    if op.method == "most_common":
        sql = (
            f"SELECT {col} FROM data WHERE {col} IS NOT NULL "
            f"GROUP BY {col} ORDER BY count(*) DESC, {col} LIMIT 1"
        )
    else:
        stat = f"{'median' if op.method == 'median' else 'avg'}({col})"
        sql = f"SELECT {f'round({stat})' if is_whole(dtype) else stat} FROM data"
    found = con.execute(sql).fetchall()
    value = found[0][0] if found else None
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer() and is_whole(dtype):
        return int(value)
    return value if isinstance(value, int | float) else str(value)


def cap_limits(
    con: duckdb.DuckDBPyConnection, col: str, method: str
) -> tuple[float | None, float | None]:
    """The limits `cap_outliers` pulls values in to, as decimals. `measure` rounds them inward."""
    if method == "iqr":
        q1, q3 = con.execute(
            f"SELECT quantile_cont({col}, 0.25), quantile_cont({col}, 0.75) FROM data"
        ).fetchall()[0]
        if q1 is None or q3 is None:
            return None, None
        spread = 1.5 * (q3 - q1)
        return q1 - spread, q3 + spread
    low, high = con.execute(
        f"SELECT quantile_cont({col}, 0.01), quantile_cont({col}, 0.99) FROM data"
    ).fetchall()[0]
    return low, high


def is_whole(dtype: str) -> bool:
    """True for whole-number column types (not decimals, not text)."""
    return dtype in NUMBER_TYPES and dtype not in ("FLOAT", "DOUBLE")


def whole_limits(low: float, high: float) -> tuple[int, int]:
    """Cap limits for a whole-number column: rounded inward, so the column stays whole.

    The same cells are capped as with the decimal limits, because the values are whole. If
    rounding inward would cross (1.2 to 1.8), round outward instead.
    """
    inside = (math.ceil(low), math.floor(high))
    return inside if inside[0] <= inside[1] else (math.floor(low), math.ceil(high))


def _round_trips(con: duckdb.DuckDBPyConnection, col: str, target: str) -> bool:
    """True if every non-null value, cast to the target and back to text, is unchanged."""
    if target == "text":
        return True
    kind = TARGET_TYPES[target]
    broken = con.execute(
        f"""SELECT count(*) FROM data WHERE {col} IS NOT NULL AND (
                TRY_CAST({col} AS {kind}) IS NULL
                OR CAST(TRY_CAST({col} AS {kind}) AS VARCHAR) <> CAST({col} AS VARCHAR))"""
    ).fetchall()[0][0]
    return broken == 0


def _lost(con: duckdb.DuckDBPyConnection, col: str, target: str) -> int:
    """Values that do not convert to the target type, so they would become missing."""
    if target == "text":
        return 0
    return con.execute(
        f"SELECT count(*) FROM data WHERE {col} IS NOT NULL "
        f"AND TRY_CAST({col} AS {TARGET_TYPES[target]}) IS NULL"
    ).fetchall()[0][0]


def _number(value: object) -> str:
    if isinstance(value, float):
        value = round(value, 4)
        if value == int(value):
            return str(int(value))
    return str(value)
