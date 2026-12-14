"""Cell check: code compares every cell before and after one operation. No LLM.

Each table below is a few rows written by hand, so the expected counts are counted by eye.
"""

import duckdb
import pytest

from eda_agent.schemas import Operation
from eda_agent.stages.verify import cell_check

RID = "__row_id"


def op(name: str, column: str = "", **fields: object) -> Operation:
    base = {
        "issue_id": "I1",
        "op": name,
        "column": column,
        "operator": "",
        "value": "",
        "method": "",
        "target_type": "",
        "mapping": [],
        "reason": "because",
    }
    return Operation.model_validate({**base, **fields})


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    with duckdb.connect() as connection:
        yield connection


def make(con: duckdb.DuckDBPyConnection, name: str, columns: str, rows: str) -> None:
    """`columns` is e.g. '(__row_id, d, q)'; `rows` is the VALUES list."""
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM (VALUES {rows}) t{columns}")


def check(con: duckdb.DuckDBPyConnection, operation: Operation):
    return cell_check(con, "t_before", "t_after", operation, RID)


def test_nothing_changed_is_in_scope(con: duckdb.DuckDBPyConnection) -> None:
    rows = "(0, 'a', 1), (1, 'b', 2)"
    make(con, "t_before", f"({RID}, d, q)", rows)
    make(con, "t_after", f"({RID}, d, q)", rows)

    found = check(con, op("trim_whitespace", "d"))

    assert (found.in_scope, found.changed_cells, found.rows_removed, found.problem) == (
        True,
        {},
        0,
        "",
    )


def test_a_cell_operation_may_change_its_own_column(con: duckdb.DuckDBPyConnection) -> None:
    make(con, "t_before", f"({RID}, d, q)", "(0, 'a', 1), (1, ' b', 2), (2, 'c ', 3)")
    make(con, "t_after", f"({RID}, d, q)", "(0, 'a', 1), (1, 'b', 2), (2, 'c', 3)")

    found = check(con, op("trim_whitespace", "d"))

    assert (found.in_scope, found.changed_cells) == (True, {"d": 2})


def test_a_change_in_another_column_is_out_of_scope(con: duckdb.DuckDBPyConnection) -> None:
    make(con, "t_before", f"({RID}, d, q)", "(0, ' a', 1), (1, 'b', 2)")
    make(con, "t_after", f"({RID}, d, q)", "(0, 'a', 1), (1, 'b', 20)")

    found = check(con, op("trim_whitespace", "d"))

    assert found.in_scope is False
    assert found.changed_cells == {"d": 1, "q": 1}
    assert "q" in found.problem


def test_a_missing_value_turning_into_a_value_and_back_is_a_change(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Plain <> would call NULL -> 'y' and 'x' -> NULL "unchanged" and miss both.
    make(con, "t_before", f"({RID}, d)", "(0, NULL), (1, 'x'), (2, NULL)")
    make(con, "t_after", f"({RID}, d)", "(0, 'y'), (1, NULL), (2, NULL)")

    found = check(con, op("fill_missing", "d", method="fixed", value="y"))

    assert found.changed_cells == {"d": 2}


def test_a_type_change_counts_only_what_really_changed(con: duckdb.DuckDBPyConnection) -> None:
    # "12" -> 12 is the same value; "abc" -> missing is lost.
    make(con, "t_before", f"({RID}, d)", "(0, '12'), (1, 'abc'), (2, '7')")
    make(con, "t_after", f"({RID}, d)", "(0, 12::BIGINT), (1, NULL), (2, 7::BIGINT)")

    found = check(con, op("parse_type", "d", target_type="integer"))

    assert (found.in_scope, found.changed_cells) == (True, {"d": 1})


def test_a_row_operation_may_remove_rows(con: duckdb.DuckDBPyConnection) -> None:
    make(con, "t_before", f"({RID}, d, q)", "(0, 'a', 1), (1, 'a', 1), (2, 'b', 2), (3, 'b', 2)")
    make(con, "t_after", f"({RID}, d, q)", "(0, 'a', 1), (2, 'b', 2)")

    found = check(con, op("drop_duplicates"))

    assert (found.in_scope, found.rows_removed, found.changed_cells) == (True, 2, {})


def test_a_row_operation_must_not_edit_the_rows_it_keeps(con: duckdb.DuckDBPyConnection) -> None:
    make(con, "t_before", f"({RID}, d, q)", "(0, 'a', 1), (1, 'a', 1), (2, 'b', 2)")
    make(con, "t_after", f"({RID}, d, q)", "(0, 'a', 1), (2, 'b', 99)")

    found = check(con, op("drop_duplicates"))

    assert found.in_scope is False
    assert found.rows_removed == 1
    assert "q" in found.problem


def test_a_cell_operation_must_not_lose_rows(con: duckdb.DuckDBPyConnection) -> None:
    make(con, "t_before", f"({RID}, d)", "(0, 'a'), (1, 'b')")
    make(con, "t_after", f"({RID}, d)", "(0, 'a')")

    found = check(con, op("trim_whitespace", "d"))

    assert (found.in_scope, found.rows_removed) == (False, 1)
    assert "removed" in found.problem


def test_rows_that_appear_out_of_nowhere_are_out_of_scope(con: duckdb.DuckDBPyConnection) -> None:
    make(con, "t_before", f"({RID}, d)", "(0, 'a'), (1, 'b')")
    make(con, "t_after", f"({RID}, d)", "(0, 'a'), (1, 'b'), (1, 'b'), (7, 'z')")

    found = check(con, op("drop_duplicates"))

    assert (found.in_scope, found.rows_added) == (False, 2)
    assert "added" in found.problem


def test_a_changed_set_of_columns_is_out_of_scope(con: duckdb.DuckDBPyConnection) -> None:
    make(con, "t_before", f"({RID}, d, q)", "(0, 'a', 1)")
    make(con, "t_after", f"({RID}, d)", "(0, 'a')")

    found = check(con, op("trim_whitespace", "d"))

    assert found.in_scope is False
    assert "q" in found.problem
