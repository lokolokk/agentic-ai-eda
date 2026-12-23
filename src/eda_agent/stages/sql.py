"""SQL: run one query Qwen wrote over the cleaned table, locked down (ADR-0017). No LLM.

Every call gets a fresh in-memory DuckDB whose only table is `data`. Three layers:
- the settings turn off files, extensions and settings changes;
- only one statement of type SELECT runs (COMMIT, ATTACH, SET and temp tables would get past
  the other two layers);
- it runs in a read-only transaction (DuckDB 2.0 allows INSERT and DELETE inside a SELECT's WITH).

The error line goes back to Qwen for its retry, and DuckDB quotes cell values in its errors. So
a message is passed on only if it came from planning the query against an empty copy of the
table. Anything that goes wrong with the real rows gets a line written here.

Counting (ADR-0017). `data` has one extra column, `file_row_number`: the 0-based number of each row
in the Parquet file (https://duckdb.org/docs/2.0/data/parquet/overview, parameter
`file_row_number`). A query that returns only that column "picks rows": `row_ids` reads the ids,
`picked_rows` fetches the real rows and counts them (a repeated id is one row, an id no row has
is nothing), and `sql_table` turns the count into the table Qwen may read. Any other result is
shown to the user only: code cannot say how many table rows are behind its numbers.
"""

import threading
from pathlib import Path
from typing import Any, NamedTuple

import duckdb

from eda_agent.schemas import MAX_TOP, ChartSpec, TotalsRow, TotalsTable

TIMEOUT_S = 10
MAX_ROWS = 10_000
ID = "file_row_number"  # DuckDB's own name for the column; see the module docstring
SHOW = "show_"  # a column beside the id that the user reads and Qwen never does
BIGGEST_ID = 2**63 - 1  # a BIGINT: a bigger number names no row, and DuckDB refuses to bind it
CANNOT_COUNT = "The AI did not see this result: code cannot count the rows behind it."
MEMORY_LIMIT = "1GB"
THREADS = 4

# https://duckdb.org/docs/2.0/operations_manual/securing_duckdb/overview
# No allowed_paths: an allowed path can be written to as well as read.
# Order matters: nothing can be changed after lock_configuration.
LOCKS = (
    "SET python_enable_replacements = false",  # or a Python variable's name works as a table
    "SET autoload_known_extensions = false",
    "SET autoinstall_known_extensions = false",
    "SET allow_community_extensions = false",
    "SET allow_persistent_secrets = false",
    "SET secret_directory = ''",  # its default holds the user's home folder
    "SET temp_directory = ''",  # no spilling to disk
    f"SET memory_limit = '{MEMORY_LIMIT}'",
    f"SET threads = {THREADS}",
    "SET enable_external_access = false",
    "SET disabled_filesystems = 'LocalFileSystem'",
    "SET lock_configuration = true",
)
QUERY_MISTAKES = (duckdb.ParserException, duckdb.BinderException, duckdb.CatalogException)


class SqlError(Exception):
    """One line saying why the query did not run. Safe to send to Qwen."""


class SqlResult(NamedTuple):
    columns: list[str]
    rows: list[tuple[Any, ...]]


class Picked(NamedTuple):
    """The real rows a list of ids names. `count` is all of them, `rows` only the first few."""

    count: int
    columns: list[str]
    rows: list[tuple[Any, ...]]


def run_sql(parquet_path: Path, sql: str, *, timeout: float = TIMEOUT_S) -> SqlResult:
    """The result of one SELECT over the table `data`, or SqlError."""
    with _locked(parquet_path, empty=True) as con:
        _check(con, sql)
    with _locked(parquet_path) as con:
        return _run(con, sql, timeout)


def _locked(parquet_path: Path, *, empty: bool = False) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    # A table, not a view: once files are off, a view could no longer read the Parquet file.
    try:
        con.execute(
            f"CREATE TABLE data AS SELECT * FROM read_parquet(?, {ID}=true)"
            + (" LIMIT 0" if empty else ""),
            [str(parquet_path)],
        )
    except duckdb.BinderException:  # the file has a column of that name: DuckDB refuses
        raise SqlError(
            f"the table has its own column called {ID}, so SQL is not available"
        ) from None
    try:
        for setting in LOCKS:
            con.execute(setting)
    except duckdb.OutOfMemoryException:
        # The table is loaded before the cap is set. A table bigger than the cap cannot be locked.
        con.close()
        raise SqlError(f"the table does not fit in memory ({MEMORY_LIMIT} at most)") from None
    # https://duckdb.org/docs/2.0/sql/query_syntax/with (data-modifying CTEs)
    con.execute("BEGIN TRANSACTION READ ONLY")
    return con


def _picks_rows(columns: list[str]) -> bool:
    """The id first, then only columns meant for the user (`show_...`)."""
    return columns[:1] == [ID] and all(column.startswith(SHOW) for column in columns[1:])


def _check(con: duckdb.DuckDBPyConnection, sql: str) -> None:
    """Refuse what is not one SELECT, and explain mistakes. `con` holds no rows."""
    try:
        statements = con.extract_statements(sql)
    except duckdb.Error as error:
        raise SqlError(_one_line(error)) from None
    if len(statements) != 1:
        raise SqlError(f"write exactly one statement, not {len(statements)}")
    if statements[0].type != duckdb.StatementType.SELECT:
        raise SqlError("only a SELECT query is allowed")
    try:
        con.execute(f"EXPLAIN {sql}")
    except QUERY_MISTAKES as error:
        raise SqlError(_one_line(error)) from None
    except duckdb.Error:
        pass  # the real run below reports it, without DuckDB's words


def _run(con: duckdb.DuckDBPyConnection, sql: str, timeout: float) -> SqlResult:
    table_rows = con.execute("SELECT count(*) FROM data").fetchone()[0]
    timer = threading.Timer(timeout, con.interrupt)
    timer.start()
    try:
        con.execute(sql)
        columns = [column[0] for column in con.description]
        # Ids may be as many as the table has rows. More means a row came back twice.
        limit = table_rows if _picks_rows(columns) else MAX_ROWS
        rows = con.fetchmany(limit + 1)
    except duckdb.InterruptException:
        unit = "second" if timeout == 1 else "seconds"
        raise SqlError(f"the query took longer than {timeout:g} {unit}") from None
    except duckdb.OutOfMemoryException:
        raise SqlError(f"Out of Memory: the query needs more than {MEMORY_LIMIT}") from None
    except duckdb.Error as error:
        kind = type(error).__name__
        raise SqlError(
            f"the query failed while running ({kind}); the details are hidden, "
            "because they can quote values from the data"
        ) from None
    finally:
        timer.cancel()
    if len(rows) > limit:
        if _picks_rows(columns):
            raise SqlError(f"the query returns more than {limit:,} row ids; return each id once")
        raise SqlError(f"the query returns more than {MAX_ROWS:,} rows; total or filter first")
    return SqlResult(columns, rows)


def row_ids(result: SqlResult) -> list[int] | None:
    """The distinct ids of a result that only picks rows, else None (not a list of rows). Ids no
    row can have (negative, past a BIGINT) are left out: they come from Qwen, so none may crash."""
    if not _picks_rows(result.columns):
        return None
    ids = [row[0] for row in result.rows if row[0] is not None]
    if not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        return None
    return sorted({i for i in ids if 0 <= i <= BIGGEST_ID})


def shown_rows(result: SqlResult) -> tuple[list[str], list[tuple]] | None:
    """What a list of rows has to show for each pick: its `show_` columns, without the prefix, one
    line per id in the query's order. None without such columns. The values are the query's own:
    they are for the user, and never go to Qwen."""
    if not _picks_rows(result.columns) or len(result.columns) == 1:
        return None
    lines: dict[int, tuple] = {}
    for row_id, *values in result.rows:
        if row_id is not None and 0 <= row_id <= BIGGEST_ID:
            lines.setdefault(row_id, tuple(values))
    return [column.removeprefix(SHOW) for column in result.columns[1:]], list(lines.values())


def picked_rows(parquet_path: Path, ids: list[int], limit: int = MAX_ROWS) -> Picked:
    """Fetch the real rows with these ids. Plain code, not Qwen's query: ids are only numbers."""
    found = f"read_parquet(?, {ID}=true) WHERE {ID} IN (SELECT unnest(?::BIGINT[]))"
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        args = [str(parquet_path), ids]
        count = con.execute(f"SELECT count(*) FROM {found}", args).fetchone()[0]
        con.execute(f"SELECT * EXCLUDE ({ID}) FROM {found} ORDER BY {ID} LIMIT {int(limit)}", args)
        rows = con.fetchall()
        columns = [column[0] for column in con.description]
    return Picked(count, columns, rows)


def sql_table(count: int, *, counted: bool) -> TotalsTable:
    """The table of one SQL answer: a single Total row. With `counted` it is the rows code found
    behind the ids, so a claim about it can be checked; else code cannot count what is behind it,
    its `n` is unknown, and the masking rule hides it (when in doubt, hide)."""
    spec = ChartSpec(
        type="table", by=ID, time_step="", measure="", times="", total="count", top=MAX_TOP,
        filter_column="", operator="", value="", log_scale=False, title="Rows the query picked",
    )  # fmt: skip
    row = TotalsRow(label="Total", value=count, kind="total", n=count if counted else None)
    return TotalsTable(spec=spec, measure_name="count of rows", rows=[row])


def _one_line(error: Exception) -> str:
    return " ".join(str(error).split())
