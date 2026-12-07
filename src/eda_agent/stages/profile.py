"""Profile: deterministic stats computed by DuckDB. No LLM."""

import math
from pathlib import Path

import duckdb

from eda_agent.schemas import ColumnProfile, Profile

NUMBER_TYPES = {"TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "FLOAT", "DOUBLE"}


def profile(parquet_path: Path, run_dir: Path) -> Profile:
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
    (run_dir / "profile.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return result


def _column(con: duckdb.DuckDBPyConnection, name: str, dtype: str, rows: int) -> ColumnProfile:
    # Column names come from the user's file, so always quote them.
    col = '"' + name.replace('"', '""') + '"'
    present, distinct = _row(con, f"SELECT count({col}), count(DISTINCT {col}) FROM data")
    low = high = mean = None
    if dtype in NUMBER_TYPES:
        # inf and nan would swallow min, max and mean, and do not survive JSON.
        finite = f" FILTER (WHERE isfinite({col}))" if dtype in ("FLOAT", "DOUBLE") else ""
        stats = ", ".join(f"{func}({col}){finite}" for func in ("min", "max", "avg"))
        low, high, mean = _row(con, f"SELECT {stats} FROM data")
        if mean is not None and not math.isfinite(mean):
            mean = None  # the sum overflowed
    elif dtype == "DATE" or dtype.startswith("TIMESTAMP"):
        low, high = _row(con, f"SELECT min({col})::VARCHAR, max({col})::VARCHAR FROM data")
    return ColumnProfile(
        name=name,
        dtype=dtype,
        nulls=rows - present,
        null_pct=round(100 * (rows - present) / rows, 2),
        distinct=distinct,
        min=low,
        max=high,
        mean=mean,
    )


def _row(con: duckdb.DuckDBPyConnection, sql: str) -> tuple:
    # fetchall, not fetchone: DuckDB refuses a new query while a result is unfinished.
    return con.execute(sql).fetchall()[0]
