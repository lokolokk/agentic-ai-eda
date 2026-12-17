"""SQL: run one query Qwen wrote over the cleaned table, locked down (ADR-0017). No LLM.

Every call gets a fresh in-memory DuckDB whose only table is `data`. Three layers:
- the settings turn off files, extensions and settings changes;
- only one statement of type SELECT runs (COMMIT, ATTACH, SET and temp tables would get past
  the other two layers);
- it runs in a read-only transaction (DuckDB 2.0 allows INSERT and DELETE inside a SELECT's WITH).

The error line goes back to Qwen for its retry, and DuckDB quotes cell values in its errors. So
a message is passed on only if it came from planning the query against an empty copy of the
table. Anything that goes wrong with the real rows gets a line written here.
"""

import threading
from pathlib import Path
from typing import Any, NamedTuple

import duckdb

TIMEOUT_S = 10
MAX_ROWS = 10_000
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
    con.execute(
        "CREATE TABLE data AS SELECT * FROM read_parquet(?)" + (" LIMIT 0" if empty else ""),
        [str(parquet_path)],
    )
    for setting in LOCKS:
        con.execute(setting)
    # https://duckdb.org/docs/2.0/sql/query_syntax/with (data-modifying CTEs)
    con.execute("BEGIN TRANSACTION READ ONLY")
    return con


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
    timer = threading.Timer(timeout, con.interrupt)
    timer.start()
    try:
        con.execute(sql)
        rows = con.fetchmany(MAX_ROWS + 1)
        columns = [column[0] for column in con.description]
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
    if len(rows) > MAX_ROWS:
        raise SqlError(f"the query returns more than {MAX_ROWS:,} rows; total or filter first")
    return SqlResult(columns, rows)


def _one_line(error: Exception) -> str:
    return " ".join(str(error).split())
