"""SQL answers counted by code (ADR-0017, "How a SQL answer is counted").

Qwen's query picks rows by `file_row_number`; code fetches those rows, counts them and builds the
table Qwen may read. Expected values are hand counts of the 8-row table below.
"""

from pathlib import Path

import duckdb
import pytest

from eda_agent.stages.mask import mask_table
from eda_agent.stages.sql import (
    ID,
    SqlError,
    picked_rows,
    row_ids,
    run_sql,
    sql_table,
)

# 8 rows, file_row_number 0 to 7. Customers: A 0-2, B 3-4, C 5, D 6, E 7 (5 customers).
CUSTOMERS = ["A", "A", "A", "B", "B", "C", "D", "E"]
ONE_EACH = "SELECT min(file_row_number) AS file_row_number FROM data GROUP BY customer"


@pytest.fixture
def table(tmp_path: Path) -> Path:
    path = tmp_path / "cleaned.parquet"
    values = ", ".join(f"('{c}', {n})" for n, c in enumerate(CUSTOMERS, start=10))
    with duckdb.connect() as con:
        con.execute(
            f"COPY (SELECT * FROM (VALUES {values}) t(customer, amount)) "
            f"TO '{path.as_posix()}' (FORMAT parquet)"
        )
    return path


def ids_of(table: Path, sql: str) -> list[int] | None:
    return row_ids(run_sql(table, sql))


# --- the id column ---


def test_the_table_has_a_row_number_column_counting_from_zero(table: Path) -> None:
    result = run_sql(table, f"SELECT {ID} FROM data ORDER BY {ID}")

    assert [r[0] for r in result.rows] == list(range(8))


def test_the_column_is_called_file_row_number() -> None:
    assert ID == "file_row_number"


def test_a_file_with_its_own_file_row_number_column_gives_a_clean_error(tmp_path: Path) -> None:
    path = tmp_path / "clash.parquet"
    with duckdb.connect() as con:
        con.execute(
            f"COPY (SELECT 'a' AS k, 7 AS file_row_number) TO '{path.as_posix()}' (FORMAT parquet)"
        )

    with pytest.raises(SqlError, match="file_row_number"):
        run_sql(path, "SELECT 1")


# --- which results count as "rows picked" ---


def test_one_row_per_customer_is_five_ids(table: Path) -> None:
    assert ids_of(table, ONE_EACH) == [0, 3, 5, 6, 7]


def test_the_same_row_twice_is_one_id(table: Path) -> None:
    # The trick from ADR-0017: one customer's row, copied 5 times.
    twice = "SELECT d.file_row_number AS file_row_number FROM data d, range(5) WHERE customer = 'C'"

    assert ids_of(table, twice) == [5]


def test_a_null_id_is_ignored(table: Path) -> None:
    sql = "SELECT * FROM (VALUES (3), (NULL)) t(file_row_number)"

    assert ids_of(table, sql) == [3]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT customer FROM data",  # another column
        "SELECT file_row_number, customer FROM data",  # more than the id
        "SELECT min(file_row_number) FROM data",  # not named file_row_number
        "SELECT CAST(file_row_number AS VARCHAR) AS file_row_number FROM data",  # not numbers
    ],
)
def test_any_other_result_is_not_a_list_of_rows(table: Path, sql: str) -> None:
    assert ids_of(table, sql) is None


def test_an_empty_result_picks_no_rows(table: Path) -> None:
    sql = "SELECT file_row_number FROM data WHERE false"

    assert ids_of(table, sql) == []


# --- code fetches the real rows and counts them ---


def test_the_rows_are_fetched_by_id_and_counted(table: Path) -> None:
    picked = picked_rows(table, [0, 3, 5, 6, 7])

    assert picked.count == 5
    assert picked.columns == ["customer", "amount"]
    assert picked.rows == [("A", 10), ("B", 13), ("C", 15), ("D", 16), ("E", 17)]


def test_ids_no_row_has_are_not_counted(table: Path) -> None:
    picked = picked_rows(table, [3, 99, -1])

    assert picked.count == 1 and picked.rows == [("B", 13)]


def test_only_the_asked_number_of_rows_come_back_but_all_are_counted(table: Path) -> None:
    picked = picked_rows(table, list(range(8)), limit=3)

    assert picked.count == 8
    assert [r[1] for r in picked.rows] == [10, 11, 12]


# --- the table Qwen may read ---


def test_five_rows_picked_show_their_count_to_qwen(table: Path) -> None:
    shown = mask_table(sql_table(picked_rows(table, [0, 3, 5, 6, 7]).count, counted=True))

    assert [(r.label, r.kind, r.value, r.n) for r in shown.rows] == [("Total", "total", 5, 5)]


def test_four_rows_picked_are_all_hidden_from_qwen(table: Path) -> None:
    count = picked_rows(table, [0, 3, 5, 6]).count

    assert count == 4
    assert mask_table(sql_table(count, counted=True)).rows == []


def test_the_copied_row_is_one_row_and_hidden(table: Path) -> None:
    twice = "SELECT d.file_row_number AS file_row_number FROM data d, range(5) WHERE customer = 'C'"
    count = picked_rows(table, ids_of(table, twice) or []).count

    assert count == 1  # 5 ids came back, but they are one row
    assert mask_table(sql_table(count, counted=True)).rows == []


def test_a_result_code_cannot_count_is_always_hidden() -> None:
    # 500 rows of anything: the rows are not rows of the table, so nothing is shown.
    assert mask_table(sql_table(500, counted=False)).rows == []


def test_the_table_names_what_it_counts() -> None:
    shown = sql_table(7, counted=True)

    assert shown.measure_name == "count of rows"
    assert shown.spec.type == "table" and shown.spec.total == "count"


# --- the row limits ---


def test_a_result_of_ids_may_be_as_long_as_the_table(table: Path) -> None:
    assert len(ids_of(table, f"SELECT {ID} FROM data") or []) == 8


def test_more_ids_than_the_table_has_rows_must_repeat_a_row(table: Path) -> None:
    with pytest.raises(SqlError, match="once"):
        run_sql(table, f"SELECT {ID} FROM data, range(2)")


# --- ids come from Qwen: none of them may crash the chat ---


@pytest.mark.parametrize(
    "number",
    ["18446744073709551615::UBIGINT", "170141183460469231731687303715884105727::HUGEINT", "-1"],
)
def test_an_id_too_big_for_a_row_number_names_no_row(table: Path, number: str) -> None:
    ids = ids_of(table, f"SELECT {number} AS file_row_number")

    assert picked_rows(table, ids or []).count == 0


def test_no_ids_pick_no_rows(table: Path) -> None:
    picked = picked_rows(table, [])

    assert (picked.count, picked.rows) == (0, [])
