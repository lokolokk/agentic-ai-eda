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
    rows: list[AfterRow]  # the first n cleaned rows (or the first n changed ones), in input order
    removed: list[RemovedRow]  # the first n removed rows
    removed_total: int
    changed_rows: int = 0  # kept rows with at least one changed cell, all of them
    changed_cells: int = 0  # changed cells in the kept rows, all of them


def before_after(
    run_dir: Path, n: int, *, data: Path | None = None, changed_only: bool = False
) -> BeforeAfter:
    """`data` is the input the cleaning ran on. It defaults to the run folder's own
    `data.parquet`; a re-clean `attempt_N/` folder has none, so pass the parent run's.
    `changed_only` returns the first n rows that have a changed cell, not the first n rows."""
    data = glob.escape(str(data or run_dir / "data.parquet"))
    cleaned = glob.escape(str(run_dir / "cleaned.parquet"))
    kept = glob.escape(str(run_dir / "cleaned_rows.parquet"))
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        names = [
            name for name, *_ in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [cleaned])
            .fetchall()
        ]  # fmt: skip
        now = ", ".join(f"CAST(c.{quote(c)} AS VARCHAR)" for c in names)
        was = ", ".join(f"CAST(d.{quote(c)} AS VARCHAR)" for c in names)
        differs = [
            f"(CAST(c.{quote(c)} AS VARCHAR) IS DISTINCT FROM CAST(d.{quote(c)} AS VARCHAR))"
            for c in names
        ]
        join = (
            "FROM read_parquet(?, file_row_number=true) c "
            "JOIN read_parquet(?, file_row_number=true) k USING (file_row_number) "
            "JOIN read_parquet(?, file_row_number=true) d ON d.file_row_number = k.input_row"
        )
        args = [cleaned, kept, data]
        cells = " + ".join(f"CAST({d} AS INTEGER)" for d in differs)
        where = f"WHERE {' OR '.join(differs)}" if changed_only else ""
        found = con.execute(
            f"SELECT k.input_row, {now}, {was} {join} {where} ORDER BY k.input_row LIMIT ?",
            [*args, n],
        ).fetchall()
        totals = con.execute(
            f"SELECT count(*) FILTER (WHERE {cells} > 0), coalesce(sum({cells}), 0) {join}", args
        ).fetchone()
        rows = []
        width = len(names)
        for input_row, *both in found:
            cells_now, cells_was = both[:width], both[width:]
            changed = [c for c, a, b in zip(names, cells_now, cells_was, strict=True) if a != b]
            rows.append(
                AfterRow(
                    input_row=input_row,
                    cells=cells_now,
                    changed=changed,
                    before={c: cells_was[names.index(c)] for c in changed},
                )
            )
        text = ", ".join(f"CAST({quote(c)} AS VARCHAR)" for c in names)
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
    return BeforeAfter(
        columns=names,
        rows=rows,
        removed=removed,
        removed_total=total,
        changed_rows=totals[0],
        changed_cells=int(totals[1]),
    )
