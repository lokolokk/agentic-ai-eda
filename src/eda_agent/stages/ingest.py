"""Ingest: load a UTF-8 CSV, detect delimiter and types, save as Parquet."""

import glob
from pathlib import Path

import duckdb

from eda_agent.schemas import ROW_ID


class IngestError(Exception):
    """The input could not be loaded. The message is one line, meant for the user."""


def check_input(csv_path: Path) -> None:
    """The cheap checks, so callers can fail before spending anything."""
    if not csv_path.is_file():
        raise IngestError(f"file not found: {csv_path}")


def ingest(csv_path: Path, run_dir: Path) -> Path:
    check_input(csv_path)
    parquet_path = run_dir / "data.parquet"
    try:
        with duckdb.connect() as con:
            # Dates without a zone must not depend on this computer's timezone.
            con.execute("SET TimeZone = 'UTC'")
            # DuckDB treats [ ] * ? in a path as a pattern, so escape them.
            table = con.read_csv(glob.escape(str(csv_path)), sample_size=-1)
            if ROW_ID in {name.lower() for name in table.columns}:  # DuckDB ignores case
                raise IngestError(f"column name {ROW_ID} is reserved: rename it in {csv_path}")
            # Count instead of fetching a row: a zoned date fetched into Python needs tzdata.
            if table.limit(1).count("*").fetchall()[0][0] == 0:
                raise IngestError(f"no data rows in {csv_path}")
            table.write_parquet(str(parquet_path))
    except duckdb.Error as error:
        if "not utf-8 encoded" in str(error):
            raise IngestError(f"file is not UTF-8: {csv_path}") from error
        raise IngestError(f"could not read CSV: {str(error).splitlines()[0]}") from error
    return parquet_path
