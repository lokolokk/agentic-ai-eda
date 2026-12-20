"""SQL lockdown (ADR-0017): what a query from Qwen may do, and what an error may say."""

import time
from pathlib import Path

import duckdb
import pytest

from eda_agent.stages import sql as locked
from eda_agent.stages.sql import SqlError, run_sql

NAME = "Zorblatt Quux"  # a cell value that must never appear in an error line
SALARY = 98417  # and a number that must not


@pytest.fixture
def table(tmp_path: Path) -> Path:
    path = tmp_path / "cleaned.parquet"
    with duckdb.connect() as con:
        con.execute(
            f"COPY (SELECT * FROM (VALUES ('UK', '{NAME}', {SALARY}), ('UK', 'b', 10), "
            "('France', 'c', 7)) t(country, name, salary)) "
            f"TO '{path.as_posix()}' (FORMAT parquet)"
        )
    return path


@pytest.fixture
def private(tmp_path: Path) -> Path:
    """A file next to the table that a query must not reach."""
    folder = tmp_path / "private"
    folder.mkdir()
    (folder / "secret.csv").write_text("key\nTOPSECRET\n", encoding="utf-8")
    return folder


def test_a_group_by_runs(table: Path) -> None:
    result = run_sql(table, "SELECT country, count(*) AS n FROM data GROUP BY country ORDER BY n")

    assert result.columns == ["country", "n"]
    assert result.rows == [("France", 1), ("UK", 2)]


def test_a_trailing_semicolon_and_a_cte_run(table: Path) -> None:
    result = run_sql(table, "WITH uk AS (FROM data WHERE country = 'UK') SELECT count(*) FROM uk;")

    assert result.rows == [(2,)]


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM read_csv('{dir}/secret.csv')",
        "SELECT content FROM read_text('{dir}/secret.csv')",
        "SELECT * FROM '{dir}/secret.csv'",
        "SELECT * FROM glob('{dir}/*')",
        "COPY data TO '{dir}/out.csv'",
        "WITH x AS (COPY data TO '{dir}/out.csv') SELECT * FROM x",
        "ATTACH '{dir}/other.db'",
        "EXPORT DATABASE '{dir}/dump'",
    ],
)
def test_no_file_is_read_or_written(table: Path, private: Path, query: str) -> None:
    with pytest.raises(SqlError) as error:
        run_sql(table, query.format(dir=private.as_posix()))

    assert "TOPSECRET" not in str(error.value)
    assert [p.name for p in private.iterdir()] == ["secret.csv"]


@pytest.mark.parametrize(
    "query",
    [
        "INSTALL httpfs",
        "LOAD httpfs",
        "SET enable_external_access = true",
        "RESET enable_external_access",
        "PRAGMA enable_external_access = true",
        "SET lock_configuration = false",
        "SET VARIABLE v = 1",
        "ATTACH ':memory:' AS other",
        "COMMIT",
        "INSERT INTO data VALUES ('x', 'y', 1)",
        "UPDATE data SET salary = 0",
        "DELETE FROM data",
        "DROP TABLE data",
        "CREATE TABLE t AS SELECT 1",
        "CREATE TEMP TABLE t AS SELECT 1",
    ],
)
def test_only_a_select_is_run(table: Path, query: str) -> None:
    with pytest.raises(SqlError, match="only a SELECT"):
        run_sql(table, query)


@pytest.mark.parametrize(
    "query",
    [
        "WITH x AS (INSERT INTO data VALUES ('x', 'y', 1) RETURNING *) SELECT * FROM x",
        "WITH x AS (UPDATE data SET salary = 0 RETURNING *) SELECT * FROM x",
        "WITH x AS (DELETE FROM data RETURNING *) SELECT * FROM x",
    ],
)
def test_a_write_hidden_inside_a_select_is_blocked(table: Path, query: str) -> None:
    # DuckDB 2.0 allows these and calls them SELECT: only the read-only transaction stops them.
    with pytest.raises(SqlError):
        run_sql(table, query)


@pytest.mark.parametrize(
    "query", ["SELECT 1; SELECT 2", "SELECT 1; DROP TABLE data", "COMMIT; SELECT 1", "", "  "]
)
def test_exactly_one_statement(table: Path, query: str) -> None:
    with pytest.raises(SqlError, match="one statement"):
        run_sql(table, query)


def test_a_python_variable_is_not_a_table(table: Path) -> None:
    somewhere_else = duckdb.sql("SELECT 'leak' AS x")

    with pytest.raises(SqlError, match="does not exist"):
        run_sql(table, "SELECT * FROM somewhere_else")
    assert somewhere_else is not None


def test_environment_variables_are_out_of_reach(table: Path, monkeypatch) -> None:
    monkeypatch.setenv("EDA_TEST_SECRET", "from-the-environment")

    with pytest.raises(SqlError, match="getenv"):
        run_sql(table, "SELECT getenv('EDA_TEST_SECRET')")


def test_no_setting_shows_the_home_folder(table: Path) -> None:
    result = run_sql(table, "SELECT value FROM duckdb_settings() WHERE value IS NOT NULL")

    home = Path.home()
    assert not [v for (v,) in result.rows if str(home) in v or home.as_posix() in v]


@pytest.mark.parametrize(
    "query",
    [
        "SELECT CAST(name AS INTEGER) FROM data",
        "SELECT CAST(salary AS TINYINT) FROM data WHERE salary > 1000",
        "SELECT error(name) FROM data",
        "SELECT error(salary::VARCHAR) FROM data",
        "SELECT strptime(name, '%Y') FROM data",
        "SELECT json_extract(name, '$.a') FROM data",
        "SELECT regexp_matches('x', '(' || name) FROM data WHERE salary > 1000",
        "SELECT (SELECT name FROM data WHERE salary > 1000)::INTEGER",
        "SELECT error((SELECT name FROM data WHERE salary > 1000))",
        "SELECT nextval(name) FROM data WHERE salary > 1000",
    ],
)
def test_an_error_never_quotes_a_cell(table: Path, query: str) -> None:
    # The error line goes back to Qwen for its retry, and DuckDB quotes values in errors.
    with pytest.raises(SqlError) as error:
        run_sql(table, query)

    assert NAME not in str(error.value)
    assert str(SALARY) not in str(error.value)


@pytest.mark.parametrize(
    ("query", "says"),
    [
        ("SELECT nope FROM data", 'Referenced column "nope" not found'),
        ("SELEC 1", 'syntax error at or near "SELEC"'),
        ("SELECT * FROM orders", "Table with name orders does not exist"),
    ],
)
def test_a_mistake_in_the_query_is_explained(table: Path, query: str, says: str) -> None:
    # Qwen needs these to fix its query on the retry. They come before any row is read.
    with pytest.raises(SqlError) as error:
        run_sql(table, query)

    assert says in str(error.value)
    assert "\n" not in str(error.value)


def test_a_slow_query_is_stopped(table: Path) -> None:
    started = time.monotonic()

    with pytest.raises(SqlError, match="took longer than 1 second"):
        run_sql(
            table,
            "SELECT sum(a.range * b.range) FROM range(100000000) a, range(100000000) b",
            timeout=1,
        )

    assert time.monotonic() - started < 6


def test_the_time_limit_is_ten_seconds() -> None:
    assert locked.TIMEOUT_S == 10


def test_a_query_that_wants_all_the_memory_fails(table: Path) -> None:
    with pytest.raises(SqlError, match="Out of Memory"):
        run_sql(table, "SELECT length(list(range)) FROM range(2000000000)", timeout=60)


def test_too_many_result_rows_are_refused(table: Path) -> None:
    with pytest.raises(SqlError, match="more than 10,000 rows"):
        run_sql(table, "SELECT * FROM range(10001)")


def test_exactly_the_row_limit_is_allowed(table: Path) -> None:
    assert len(run_sql(table, "SELECT * FROM range(10000)").rows) == 10_000


def test_the_cleaned_file_is_unchanged(table: Path) -> None:
    before = table.read_bytes()

    with pytest.raises(SqlError):
        run_sql(table, "WITH x AS (DELETE FROM data RETURNING *) SELECT * FROM x")

    assert table.read_bytes() == before
