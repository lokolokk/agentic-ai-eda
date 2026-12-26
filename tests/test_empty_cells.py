"""empty_cells_where: the cells of one column become missing where a condition holds."""

from collections.abc import Callable
from pathlib import Path

import duckdb
import pytest
from fakes import FakeSend
from test_clean import op, planned, saved, table
from test_planner import op as planner_op
from test_planner import ranked, reply, run
from test_reclean_cards import left_out

from eda_agent.approval import (
    action_text,
    describe,
    fix_title,
    impact_line,
    plan_changes,
    sort_operations,
)
from eda_agent.llm import LLMError
from eda_agent.schemas import (
    CleaningPlan,
    Impact,
    InspectorResult,
    Operation,
    Pending,
)
from eda_agent.stages.clean import APPLY, Source, Sql, clean
from eda_agent.stages.impact import measure
from eval.manager import careful

NEGATIVE = op("empty_cells_where", "wind", operator="<", value="0")
WIND = [(-4.5, -1), (3.0, -2), (None, -3), (0.0, 4), (-1.0, 5)]  # wind, temp


def weather(tmp_path: Path) -> Path:
    return table(tmp_path, {"wind": "DOUBLE", "temp": "BIGINT"}, WIND)


def rows_of(folder: Path) -> list[tuple]:
    return duckdb.sql(f"SELECT * FROM '{(folder / 'cleaned.parquet').as_posix()}'").fetchall()


def test_the_cells_are_emptied_and_every_row_stays(tmp_path: Path) -> None:
    path = weather(tmp_path)
    [impact] = measure(path, CleaningPlan(operations=[NEGATIVE]))

    assert (impact.count, impact.unit, impact.pct, impact.lossless) == (2, "cells", 40.0, False)

    log = clean(path, saved(planned(NEGATIVE, count=2)), tmp_path)

    # Only wind, only below 0; temp has negatives too and keeps them. Missing stays missing.
    assert rows_of(tmp_path) == [(None, -1), (3.0, -2), (None, -3), (0.0, 4), (None, 5)]
    assert (log.rows_before, log.rows_after) == (5, 5)
    [done] = log.operations
    assert (done.status, done.planned, done.actual) == ("applied", 2, 2)
    types = duckdb.sql(f"DESCRIBE SELECT * FROM '{(tmp_path / 'cleaned.parquet').as_posix()}'")
    assert [r[1] for r in types.fetchall()] == ["DOUBLE", "BIGINT"]


def test_not_equal_leaves_a_missing_cell_alone(tmp_path: Path) -> None:
    other = op("empty_cells_where", "wind", operator="!=", value="0")
    path = weather(tmp_path)

    [impact] = measure(path, CleaningPlan(operations=[other]))
    clean(path, saved(planned(other)), tmp_path)

    assert impact.count == 3
    assert [r[0] for r in rows_of(tmp_path)] == [None, None, None, 0.0, None]


def test_with_a_limit_on_the_same_column_the_cell_ends_empty(tmp_path: Path) -> None:
    cap = op("cap_outliers", "wind", issue_id="I2", method="iqr")

    # The limit is ranked first: run first, it would turn -4.5 into 0 and nothing would match.
    lines = saved(planned(cap, cap_low=0.0, cap_high=2.0), planned(NEGATIVE))
    clean(weather(tmp_path), lines, tmp_path)

    assert [r[0] for r in rows_of(tmp_path)] == [None, 2.0, None, 0.0, None]


def test_a_date_column_works(tmp_path: Path) -> None:
    path = table(tmp_path, {"day": "DATE"}, [("1900-01-01",), ("2012-05-01",)])
    early = op("empty_cells_where", "day", operator="<", value="2000-01-01")

    [impact] = measure(path, CleaningPlan(operations=[early]))
    clean(path, saved(planned(early)), tmp_path)

    assert impact.count == 1
    assert [str(r[0]) for r in rows_of(tmp_path)] == ["None", "2012-05-01"]


@pytest.mark.parametrize(
    ("fields", "why"),
    [
        ({"operator": "is_missing"}, "cannot use is_missing"),
        ({"operator": "<", "value": ""}, "needs value"),
        ({"operator": "==", "value": ""}, "needs value"),
        ({"value": "0"}, "needs operator"),
    ],
)
def test_a_condition_it_cannot_use_is_refused(fields: dict, why: str) -> None:
    with pytest.raises(ValueError, match=why):
        op("empty_cells_where", "wind", **fields)


def test_the_value_is_kept_and_the_unused_parameters_are_cleared() -> None:
    cleaned = op("empty_cells_where", "wind", operator="<", value="0", method="iqr")

    assert (cleaned.operator, cleaned.value, cleaned.method) == ("<", "0", "")


def planner(send: FakeSend, tmp_path: Path, column: str) -> CleaningPlan:
    issue = InspectorResult(
        issues=[ranked(1, "", "impossible_value", column, "HIGH", "bad")],
        dismissed=[],
        column_meanings=[],
    )
    return run(send, tmp_path, inspected=issue)


def answer(column: str, operator: str, value: str) -> str:
    fields = {"operator": operator, "value": value}
    return reply([planner_op("I1", "empty_cells_where", column, **fields)])


@pytest.mark.parametrize(
    ("column", "operator", "value", "why"),
    [
        ("Description", "<", "a", "I1 empty_cells_where with < needs a number or date column"),
        ("Quantity", "<", "abc", "is not a number"),
        ("InvoiceDate", ">", "soon", "is not a date"),
    ],
)
def test_the_planner_checks_the_value_as_for_a_row_drop(
    tmp_path: Path, column: str, operator: str, value: str, why: str
) -> None:
    bad = answer(column, operator, value)
    send = FakeSend(bad, bad, bad)

    with pytest.raises(LLMError):
        planner(send, tmp_path, column)

    assert why in send.calls[1][-1]["content"]


@pytest.mark.parametrize(
    ("column", "operator", "value"),
    [("Quantity", "<", "0"), ("InvoiceDate", ">", "2010-12-01"), ("Description", "==", "x")],
)
def test_the_planner_takes_a_good_condition(
    tmp_path: Path, column: str, operator: str, value: str
) -> None:
    send = FakeSend(answer(column, operator, value))

    [planned_op] = planner(send, tmp_path, column).operations

    assert (planned_op.op, planned_op.column, planned_op.value) == (
        "empty_cells_where",
        column,
        value,
    )


def _touches_another_column(o: Operation, i: Impact, src: Source) -> Sql:
    sql, params = APPLY["empty_cells_where"](o, i, src)
    return f"SELECT * REPLACE (temp + 1 AS temp) FROM ({sql})", params


def _removes_a_row(o: Operation, i: Impact, src: Source) -> Sql:
    sql, params = APPLY["empty_cells_where"](o, i, src)
    return f"SELECT * FROM ({sql}) WHERE temp <> 4", params


@pytest.mark.parametrize(
    ("faulty", "problem"),
    [(_touches_another_column, "changed other columns"), (_removes_a_row, "removed 1 rows")],
)
def test_the_cell_check_undoes_a_faulty_one(tmp_path: Path, faulty: Callable, problem: str) -> None:
    log = clean(
        weather(tmp_path),
        saved(planned(NEGATIVE)),
        tmp_path,
        apply={**APPLY, "empty_cells_where": faulty},
    )

    [done] = log.operations
    assert done.status == "undone" and problem in done.check.problem
    assert rows_of(tmp_path) == WIND


@pytest.mark.parametrize(("cells", "allowed"), [(5, True), (6, False)])
def test_the_careful_manager_allows_five_percent(cells: int, allowed: bool) -> None:
    impact = Impact(issue_id="I1", count=cells, unit="cells", pct=cells)
    waiting = Pending(
        issue_id="I1",
        operation=NEGATIVE,
        impact=impact,
        severity="HIGH",
        explanation="x",
        restore=False,
    )

    assert careful([waiting], rows=100)[0].approved is allowed


def test_it_waits_for_a_yes_and_the_card_says_what_it_does() -> None:
    impact = Impact(issue_id="I1", count=20, unit="cells", pct=1.33)
    inspected = InspectorResult(
        issues=[ranked(1, "", "impossible_value", "wind", "HIGH", "bad")],
        dismissed=[],
        column_meanings=[],
    )

    [waiting], by_code = sort_operations(CleaningPlan(operations=[NEGATIVE]), [impact], inspected)

    assert by_code == []
    assert describe(NEGATIVE) == "empty wind cells where wind < 0"
    assert fix_title(NEGATIVE, impact) == "Empty wind cells where wind < 0"
    assert impact_line(NEGATIVE, impact) == "Would empty 20 cells (1.33%)"
    assert action_text(waiting) == "empty wind cells where wind < 0   -> 20 cells (1.33%)"


def test_two_on_one_column_can_both_run_after_a_re_clean() -> None:
    below = {"name": "empty_cells_where", "column": "wind", "operator": "<", "value": "0"}
    above = below | {"operator": ">", "value": "100"}

    assert left_out([("F3", below)], [above]) == ["empty_cells_where <0"]


def asked_again(name: str, old_value: str, new_value: str, numbers: set[str]) -> bool:
    """Does a re-clean ask again when the new plan writes the condition with another value?"""
    old = op(name, "wind", operator="==", value=old_value)
    new = op(name, "wind", issue_id="I4", operator="==", value=new_value)
    impact = Impact(issue_id="I4", count=1, unit="cells", pct=1)
    changes = plan_changes([planned(old)], CleaningPlan(operations=[new]), [impact], numbers)
    if changes.changed:
        assert [o.value for o in changes.dropped] == [old_value]
        return True
    assert [d.issue_id for d in changes.kept] == ["I4"] and not changes.dropped
    return False


@pytest.mark.parametrize("name", ["empty_cells_where", "drop_rows_where"])
@pytest.mark.parametrize(("old", "new"), [("0.0", "0"), ("-4.50", "-4.5"), ("1000", "1e3")])
def test_one_number_written_two_ways_keeps_its_answer(name: str, old: str, new: str) -> None:
    assert not asked_again(name, old, new, {"wind"})


@pytest.mark.parametrize("name", ["empty_cells_where", "drop_rows_where"])
@pytest.mark.parametrize(
    ("old", "new"),
    [("0", "0.5"), ("9007199254740992", "9007199254740993")],  # equal if read as floats
)
def test_another_number_is_asked_again(name: str, old: str, new: str) -> None:
    assert asked_again(name, old, new, {"wind"})


@pytest.mark.parametrize("name", ["empty_cells_where", "drop_rows_where"])
def test_on_a_text_column_the_two_ways_are_two_values(name: str) -> None:
    assert asked_again(name, "0.0", "0", set())


@pytest.mark.parametrize(
    "value",
    [
        "20101201",
        "2010-W48-3",
        "2010-12-01 08",
        "2010-12-01 0826",
        "2010-12-01x08:26",
        "2010-12-01+08:00",
    ],
)
def test_a_date_duckdb_cannot_read_is_retried(tmp_path: Path, value: str) -> None:
    bad = answer("InvoiceDate", ">", value)
    send = FakeSend(bad, bad, bad)

    with pytest.raises(LLMError):
        planner(send, tmp_path, "InvoiceDate")

    assert f"value {value} is not a date like 2010-12-01" in send.calls[1][-1]["content"]


@pytest.mark.parametrize(
    "value",
    ["2010-12-01 08:26", "2010-12-01T08:26:00", "2010-12-01 08:26:00.5", "2010-12-01T08:26:00Z"],
)
def test_a_date_with_a_time_is_still_taken(tmp_path: Path, value: str) -> None:
    send = FakeSend(answer("InvoiceDate", ">", value))

    [planned_op] = planner(send, tmp_path, "InvoiceDate").operations

    assert planned_op.value == value
