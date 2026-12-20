"""Tables: check a ChartSpec against the profile, then compute its totals table. No LLM.

Defaults the plan did not spell out (ADR-0015, rule 4):
- A bar or table with sum or count gets groups, then "Others" (only if groups were left out),
  "(missing)" (only if some rows have no value in `by`), then "Total". The missing row is not
  ranked and does not count towards `top`. Mean gets groups and "(missing)" but no Others or Total.
- Groups are ranked by value, biggest first, ties by label. A group with no value sorts last.
- Others is the sum of the groups left out; Total is its own query over every row that passed
  the filter. Values keep full precision.
- A line has every time step that has rows, in time order, no Others, Total or "(missing)": rows
  with no date cannot sit on a time axis, so they are left out. A bar by time step ranks as usual.
- A histogram has 20 equal bins from min to max (the max lands in the last bin). One value gives
  one bin; no values give no rows. Its table has no Others or Total.
- The filter is SQL: a row where the filter column is missing never passes, not even for `!=`.
  A filter that leaves no rows gives an empty table.
- Time steps are labelled year `2011`, month `2011-03`, day and week (its Monday) `2011-03-07`.
- `count` counts rows and ignores `measure`.
"""

import math
from pathlib import Path

import duckdb

from eda_agent.schemas import BINS, MAX_TOP, ChartSpec, Profile, TotalsRow, TotalsTable
from eda_agent.stages.impact import COMPARE, quote
from eda_agent.stages.profile import NUMBER_TYPES

MISSING = "(missing)"
STEP_FORMAT = {"day": "%Y-%m-%d", "week": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}


def _is_date(dtype: str) -> bool:
    return dtype == "DATE" or dtype.startswith("TIMESTAMP")


def check_spec(spec: ChartSpec, profile: Profile) -> str:
    """ "" if the spec fits the cleaned profile, else one line saying the first problem."""
    types = {c.name: c.dtype for c in profile.columns}

    def number(name: str, role: str) -> str:
        if name not in types:
            return f"{role} column {name!r} does not exist"
        if types[name] not in NUMBER_TYPES:
            return f"{role} column {name!r} is not a number column ({types[name]})"
        return ""

    if spec.type != "histogram":
        if spec.by not in types:
            return f"by column {spec.by!r} does not exist"
        if spec.time_step and not _is_date(types[spec.by]):
            return (
                f"time_step needs a date or timestamp column, but {spec.by!r} is {types[spec.by]}"
            )
    if spec.top > MAX_TOP:
        return f"top must be at most {MAX_TOP}"
    for name, role in ((spec.measure, "measure"), (spec.times, "times")):
        if name and (problem := number(name, role)):
            return problem
    if spec.filter_column:
        if spec.filter_column not in types:
            return f"filter column {spec.filter_column!r} does not exist"
        if not _filter_value(spec, types[spec.filter_column]) and spec.value != "":
            return (
                f"filter value {spec.value!r} does not fit column {spec.filter_column!r} "
                f"({types[spec.filter_column]})"
            )
    return ""


def _filter_value(spec: ChartSpec, dtype: str) -> list:
    """The bound value for the filter as a one-item list, or [] if it does not fit the type."""
    if dtype in NUMBER_TYPES:
        try:
            number = float(spec.value)
        except ValueError:
            return []
        if not math.isfinite(number):
            return []
        return [int(number) if number.is_integer() and "." not in spec.value else number]
    if dtype == "VARCHAR":
        return [spec.value]
    with duckdb.connect() as con:
        try:
            ok = con.execute(f"SELECT TRY_CAST(? AS {dtype}) IS NOT NULL", [spec.value]).fetchall()
        except duckdb.Error:
            return []
    return [spec.value] if ok[0][0] else []


def measure_name(spec: ChartSpec) -> str:
    """What the numbers are, in words. No currency sign: the data does not say which."""
    what = f"{spec.measure} × {spec.times}" if spec.times else spec.measure
    if spec.type == "histogram":
        return f"rows by {what}"
    if spec.total == "count":
        return "count of rows"
    return f"{spec.total} of {what}"


def totals(parquet_path: Path, spec: ChartSpec) -> TotalsTable:
    """Compute the table for one spec on the cleaned data. Only reads."""
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        con.read_parquet(str(parquet_path)).create_view("data")
        types = {name: dtype for name, dtype, *_ in con.execute("DESCRIBE data").fetchall()}
        where, params = "true", []
        if spec.filter_column:
            col = quote(spec.filter_column)
            value = _filter_value(spec, types[spec.filter_column])
            if spec.operator and value:
                where, params = f"{col} {COMPARE[spec.operator]} ?", value
            else:  # a spec that check_spec would have refused: match nothing
                where = "false"
        if spec.type == "histogram":
            rows = _histogram(con, spec, types, where, params)
        elif spec.type == "line":
            rows = _line(con, spec, types, where, params)
        else:
            rows = _groups(con, spec, types, where, params)
    return TotalsTable(spec=spec, measure_name=measure_name(spec), rows=rows)


def _value_sql(spec: ChartSpec, types: dict[str, str]) -> str:
    expr = quote(spec.measure) if spec.measure else "1"
    if spec.times:
        if not {types[spec.measure], types[spec.times]} & {"FLOAT", "DOUBLE"}:
            expr = f"CAST({expr} AS HUGEINT)"  # two 64-bit whole numbers can multiply past 64 bits
        expr = f"{expr} * {quote(spec.times)}"
    return expr


def _rows_behind(spec: ChartSpec, types: dict[str, str]) -> str:
    """How many rows the aggregate is made of: a sum or mean skips rows with no number."""
    return "count(*)" if spec.total == "count" else f"count({_value_sql(spec, types)})"


def _aggregate(spec: ChartSpec, types: dict[str, str]) -> str:
    return {
        "sum": f"sum({_value_sql(spec, types)})",
        "count": "count(*)",
        "mean": f"avg({_value_sql(spec, types)})",
    }[spec.total]


def _label_sql(spec: ChartSpec, types: dict[str, str]) -> str:
    col = quote(spec.by)
    if spec.time_step:
        return f"strftime(date_trunc('{spec.time_step}', {col}), '{STEP_FORMAT[spec.time_step]}')"
    return f"CAST({col} AS VARCHAR)"


def _line(con, spec: ChartSpec, types: dict[str, str], where: str, params: list) -> list[TotalsRow]:
    label = _label_sql(spec, types)
    found = con.execute(
        f"SELECT {label} AS label, {_aggregate(spec, types)}, {_rows_behind(spec, types)} "
        f"FROM data WHERE ({where}) AND {quote(spec.by)} IS NOT NULL GROUP BY label "
        "ORDER BY label",
        params,
    ).fetchall()
    return [TotalsRow(label=name, value=value, kind="group", n=n) for name, value, n in found]


def _groups(
    con, spec: ChartSpec, types: dict[str, str], where: str, params: list
) -> list[TotalsRow]:
    label = _label_sql(spec, types)
    found = con.execute(
        f"SELECT {label} AS label, {_aggregate(spec, types)}, {_rows_behind(spec, types)} "
        f"FROM data WHERE ({where}) GROUP BY label",
        params,
    ).fetchall()
    if not found:
        return []
    named = [group for group in found if group[0] is not None]
    named.sort(key=lambda g: (g[1] is None, -(g[1] or 0), g[0]))
    shown, left = named[: spec.top], named[spec.top :]
    rows = [TotalsRow(label=name, value=value, kind="group", n=n) for name, value, n in shown]
    adds_up = spec.total != "mean"
    if left and adds_up:
        others = TotalsRow(
            label="Others", value=_add(g[1] for g in left), kind="others", n=sum(g[2] for g in left)
        )
        rows.append(others)
    for name, value, n in found:
        if name is None:
            rows.append(TotalsRow(label=MISSING, value=value, kind="missing", n=n))
    if adds_up:
        everything, n = con.execute(
            f"SELECT {_aggregate(spec, types)}, {_rows_behind(spec, types)} FROM data "
            f"WHERE ({where})",
            params,
        ).fetchall()[0]
        rows.append(TotalsRow(label="Total", value=everything, kind="total", n=n))
    return rows


def _add(values) -> int | float | None:
    """A sum that stays whole for whole numbers and does not drift for floats."""
    present = [v for v in values if v is not None]
    if not present:
        return None
    return math.fsum(present) if any(isinstance(v, float) for v in present) else sum(present)


def _histogram(
    con, spec: ChartSpec, types: dict[str, str], where: str, params: list
) -> list[TotalsRow]:
    x = f"CAST({_value_sql(spec, types)} AS DOUBLE)"
    low, high, n = con.execute(
        f"SELECT min({x}), max({x}), count({x}) FROM data WHERE ({where}) AND isfinite({x})", params
    ).fetchall()[0]
    if not n:
        return []
    if low == high:
        return [TotalsRow(label=_num(low), value=n, kind="bin", n=n)]
    width = (high - low) / BINS
    counts = dict(
        con.execute(
            f"SELECT least(CAST(floor(({x} - ?) / ?) AS BIGINT), {BINS - 1}) AS b, count(*) "
            f"FROM data WHERE ({where}) AND isfinite({x}) GROUP BY b",
            [low, width, *params],
        ).fetchall()
    )
    return [
        TotalsRow(
            label=f"{_num(low + i * width)} to {_num(low + (i + 1) * width)}",
            value=counts.get(i, 0),
            kind="bin",
            n=counts.get(i, 0),
        )
        for i in range(BINS)
    ]


def _num(x: float) -> str:
    return f"{x:.6g}"
