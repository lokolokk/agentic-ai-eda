"""Before and after: the first rows of the cleaned data next to what they were, plus the rows
cleaning removed. Plain code, no LLM, read-only. Reads `data.parquet`, `cleaned.parquet` and
`cleaned_rows.parquet` (Clean writes it: each cleaned row's input row number, 0-based).

A cell counts as changed by the same rule as the cell check: compared as text, a missing value
turning into a value (or back) counts, and "12" turning into 12 does not.
"""

import glob
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from eda_agent.stages.impact import quote


@dataclass
class AfterRow:
    input_row: int
    cells: list[str | None]  # the cleaned values, as text
    changed: list[str] = field(default_factory=list)  # names of the columns whose cell changed
    before: dict[str, str | None] = field(default_factory=dict)  # changed column -> its input text


@dataclass
class RemovedRow:
    input_row: int
    cells: list[str | None]


@dataclass
class BeforeAfter:
    columns: list[str]
    rows: list[AfterRow]  # the first n cleaned rows, in input order
    removed: list[RemovedRow]  # the first n removed rows
    removed_total: int


def before_after(run_dir: Path, n: int, *, data: Path | None = None) -> BeforeAfter:
    """`data` is the input the cleaning ran on. It defaults to the run folder's own
    `data.parquet`; a re-clean `attempt_N/` folder has none, so pass the parent run's."""
    data = glob.escape(str(data or run_dir / "data.parquet"))
    cleaned = glob.escape(str(run_dir / "cleaned.parquet"))
    kept = glob.escape(str(run_dir / "cleaned_rows.parquet"))
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        names = [
            name for name, *_ in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [cleaned])
            .fetchall()
        ]  # fmt: skip
        text = ", ".join(f"CAST({quote(c)} AS VARCHAR)" for c in names)
        after = con.execute(
            f"SELECT k.input_row, {text} FROM read_parquet(?, file_row_number=true) c "
            "JOIN read_parquet(?, file_row_number=true) k USING (file_row_number) "
            "ORDER BY k.input_row LIMIT ?",
            [cleaned, kept, n],
        ).fetchall()
        before = {
            row[0]: row[1:]
            for row in con.execute(
                f"SELECT file_row_number, {text} FROM read_parquet(?, file_row_number=true) "
                "WHERE file_row_number IN (SELECT unnest(?::BIGINT[]))",
                [data, [r[0] for r in after]],
            ).fetchall()
        }
        rows = []
        for input_row, *cells in after:
            was = before[input_row]
            changed = [c for c, now, old in zip(names, cells, was, strict=True) if now != old]
            rows.append(
                AfterRow(
                    input_row=input_row,
                    cells=cells,
                    changed=changed,
                    before={c: was[names.index(c)] for c in changed},
                )
            )
        gone = (
            "FROM read_parquet(?, file_row_number=true) WHERE file_row_number "
            "NOT IN (SELECT input_row FROM read_parquet(?))"
        )
        total = con.execute(f"SELECT count(*) {gone}", [data, kept]).fetchall()[0][0]
        removed = [
            RemovedRow(input_row=row[0], cells=list(row[1:]))
            for row in con.execute(
                f"SELECT file_row_number, {text} {gone} ORDER BY file_row_number LIMIT ?",
                [data, kept, n],
            ).fetchall()
        ]
    return BeforeAfter(columns=names, rows=rows, removed=removed, removed_total=total)
