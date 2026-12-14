"""Profile: deterministic stats computed by DuckDB. No LLM."""

import math
from pathlib import Path

import duckdb

from eda_agent.schemas import ColumnProfile, Profile, ValueCount

NUMBER_TYPES = {"TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "FLOAT", "DOUBLE"}
FEW = 20  # a text column with this many distinct values or fewer lists them all
MANY_KEEP = 5  # otherwise only the most common
SHAPE_MAX_LENGTH = 20  # longer text is free text: its shapes would be noise
VALUE_MAX_CHARS = 50  # stored values are cut here (ADR-0009)


def profile(parquet_path: Path, run_dir: Path, file_name: str = "profile.json") -> Profile:
    """Profile one Parquet file and save it as `file_name` in the run folder."""
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        con.read_parquet(str(parquet_path)).create_view("data")
        rows = _row(con, "SELECT count(*) FROM data")[0]
        distinct_rows = _row(con, "SELECT count(*) FROM (SELECT DISTINCT * FROM data)")[0]
        columns = [
            _column(con, name, dtype, rows)
            for name, dtype, *_ in con.execute("DESCRIBE data").fetchall()
        ]
    result = Profile(rows=rows, duplicate_rows=rows - distinct_rows, columns=columns)
    (run_dir / file_name).write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return result


def _column(con: duckdb.DuckDBPyConnection, name: str, dtype: str, rows: int) -> ColumnProfile:
    # Column names come from the user's file, so always quote them.
    col = '"' + name.replace('"', '""') + '"'
    present, distinct = _row(con, f"SELECT count({col}), count(DISTINCT {col}) FROM data")
    nulls = rows - present
    extra: dict = {}
    if dtype in NUMBER_TYPES:
        extra = _number_stats(con, col, dtype)
    elif dtype == "DATE" or dtype.startswith("TIMESTAMP"):
        low, high = _row(con, f"SELECT min({col})::VARCHAR, max({col})::VARCHAR FROM data")
        extra = {"min": low, "max": high}
    elif dtype == "VARCHAR":
        # Every value appears once: listing five of them says nothing and exposes raw values.
        extra = _text_stats(con, col, skip_values=distinct == present)
    return ColumnProfile(
        name=name,
        dtype=dtype,
        nulls=nulls,
        null_pct=round(100 * nulls / rows, 2) if rows else 0.0,  # a cleaned table can be empty
        distinct=distinct,
        constant=distinct == 1,
        all_unique=nulls == 0 and distinct == rows,
        **extra,
    )


def _number_stats(con: duckdb.DuckDBPyConnection, col: str, dtype: str) -> dict:
    # inf and nan would swallow min, max and mean, and do not survive JSON.
    is_float = dtype in ("FLOAT", "DOUBLE")
    finite = f"isfinite({col})" if is_float else "true"
    stats = [
        f"min({col}) FILTER (WHERE {finite})",
        f"max({col}) FILTER (WHERE {finite})",
        f"avg({col}) FILTER (WHERE {finite})",
        f"count(*) FILTER (WHERE {finite} AND {col} < 0)",
        f"count(*) FILTER (WHERE {finite} AND {col} = 0)",
        f"stddev_samp({col}) FILTER (WHERE {finite})",
    ]
    if is_float:
        stats.append(f"count({col}) FILTER (WHERE NOT isfinite({col}))")
    low, high, mean, negatives, zeros, std, *non_finite = _row(
        con, f"SELECT {', '.join(stats)} FROM data"
    )
    if mean is not None and not math.isfinite(mean):
        mean = None  # the sum overflowed
    if std is not None:
        std = round(std, 4) if math.isfinite(std) else None
    return {
        "min": low,
        "max": high,
        "mean": mean,
        "negatives": negatives,
        "zeros": zeros,
        "std": std,
        "non_finite": non_finite[0] if non_finite else None,
    }


def _text_stats(con: duckdb.DuckDBPyConnection, col: str, *, skip_values: bool) -> dict:
    padded, blanks, shortest, longest = _row(
        con,
        f"""SELECT count(*) FILTER (WHERE regexp_matches({col}, '^\\s+\\S|\\S\\s+$')),
                   count(*) FILTER (WHERE regexp_matches({col}, '^\\s*$')),
                   min(length({col})), max(length({col})) FROM data""",
    )
    # \p{L} and \p{N} are any letter and any digit, so accented letters match too.
    letter, digit = r"\p{L}", r"\p{N}"
    shape = f"regexp_replace(regexp_replace({col}, '{letter}', 'A', 'g'), '{digit}', '9', 'g')"
    return {
        "padded": padded,
        "blanks": blanks,
        "min_length": shortest,
        "max_length": longest,
        "top_values": [] if skip_values else _most_common(con, col, col),
        "shapes": _most_common(con, col, shape) if (longest or 0) <= SHAPE_MAX_LENGTH else [],
    }


def _most_common(con: duckdb.DuckDBPyConnection, col: str, expr: str) -> list[ValueCount]:
    """All values if there are few, else the most common. Ties break by value, so runs match."""
    found = con.execute(
        f"""SELECT {expr} AS v, count(*) AS n FROM data WHERE {col} IS NOT NULL
            GROUP BY v ORDER BY n DESC, v ASC LIMIT {FEW + 1}"""
    ).fetchall()
    if len(found) > FEW:
        found = found[:MANY_KEEP]
    return [ValueCount(value=_cut(value), count=count) for value, count in found]


def _cut(value: str) -> str:
    return value if len(value) <= VALUE_MAX_CHARS else value[: VALUE_MAX_CHARS - 1] + "…"


def _row(con: duckdb.DuckDBPyConnection, sql: str) -> tuple:
    # fetchall, not fetchone: DuckDB refuses a new query while a result is unfinished.
    return con.execute(sql).fetchall()[0]
