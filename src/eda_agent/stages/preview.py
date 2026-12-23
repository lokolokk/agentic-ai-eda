"""Preview: the first rows of a CSV, as text, before anything runs. Read-only, no LLM."""

import glob
from pathlib import Path

import duckdb

from eda_agent.stages.impact import quote


def preview(csv_path: Path, n: int = 10) -> tuple[list[str], list[tuple[str, ...]]]:
    """Column names and the first n rows. A cell is text; a missing cell is an empty string."""
    with duckdb.connect() as con:
        table = con.read_csv(glob.escape(str(csv_path)), sample_size=-1, all_varchar=True)
        columns = list(table.columns)
        shown = ", ".join(f"coalesce({quote(c)}, '')" for c in columns)
        table.create_view("preview_rows")
        rows = con.sql(f"SELECT {shown} FROM preview_rows LIMIT {int(n)}").fetchall()
    return columns, rows


NUMBER_TYPES = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "FLOAT", "DOUBLE", "DECIMAL")


def shape(csv_path: Path) -> tuple[int, int, list[int]]:
    """Rows, columns and the positions of the number columns, read the way ingest reads the file."""
    with duckdb.connect() as con:
        table = con.read_csv(glob.escape(str(csv_path)), sample_size=-1)
        numeric = [i for i, t in enumerate(table.types) if str(t).startswith(NUMBER_TYPES)]
        count = table.aggregate("count(*)").fetchall()[0][0]
        return count, len(table.columns), numeric
