"""Clean: code applies the approved operations to the data. No LLM, nothing is guessed.

Expected values are worked out by hand on small tables, or counted with plain DuckDB.
"""

import hashlib
from pathlib import Path

import duckdb
import pytest

from eda_agent.schemas import (
    Decision,
    Impact,
    MergePair,
    Operation,
    PlannedOperation,
    SavedPlan,
)
from eda_agent.stages.clean import clean
from eda_agent.stages.ingest import ingest

SAMPLE = Path(__file__).parent.parent / "samples" / "online_retail_5k.csv"


def op(name: str, column: str = "", issue_id: str = "I1", **fields: object) -> Operation:
    base = {
        "issue_id": issue_id,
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


def planned(
    operation: Operation, *, approved: bool = True, count: int = 0, **promised: object
) -> PlannedOperation:
    """`promised` holds what the prompt promised: fill_value, cap_low, cap_high."""
    return PlannedOperation(
        operation=operation,
        impact=Impact(issue_id=operation.issue_id, count=count, unit="rows", pct=0.0, **promised),
        decision=Decision(issue_id=operation.issue_id, approved=approved),
    )


def saved(*operations: PlannedOperation) -> SavedPlan:
    return SavedPlan(question=None, operations=list(operations))


def table(tmp_path: Path, columns: dict[str, str], rows: list[tuple]) -> Path:
    """A parquet file. `columns` maps each name to its DuckDB type; rows hold Python values."""

    def literal(value: object) -> str:
        if value is None:
            return "NULL"
        return "'" + value.replace("'", "''") + "'" if isinstance(value, str) else str(value)

    def quoted(name: str) -> str:
        return '"' + name.replace('"', '""') + '"'

    path = tmp_path / "in.parquet"
    values = ", ".join("(" + ", ".join(literal(v) for v in row) + ")" for row in rows)
    names = ", ".join(quoted(name) for name in columns)
    casts = ", ".join(
        f"CAST({quoted(n)} AS {dtype}) AS {quoted(n)}" for n, dtype in columns.items()
    )
    duckdb.sql(
        f"COPY (SELECT {casts} FROM (VALUES {values}) t({names})) TO '{path.as_posix()}' "
        "(FORMAT parquet)"
    )
    return path


def cleaned(run_dir: Path) -> list[tuple]:
    return duckdb.sql(f"SELECT * FROM '{(run_dir / 'cleaned.parquet').as_posix()}'").fetchall()


def run(tmp_path: Path, columns: dict, rows: list[tuple], *items: PlannedOperation) -> list[tuple]:
    out = tmp_path / "run"
    out.mkdir()
    clean(table(tmp_path, columns, rows), saved(*items), out)
    return cleaned(out)


TEXT_AND_NUMBER = {"d": "VARCHAR", "q": "BIGINT"}


def test_the_mug_example_trim_runs_before_drop_duplicates(tmp_path: Path) -> None:
    # "MUG " and "MUG" are the same cup. Drop duplicates is ranked first in the plan, but the
    # fixed order trims first, so the two rows are equal when duplicates are dropped.
    found = run(
        tmp_path,
        TEXT_AND_NUMBER,
        [("MUG ", 6), ("MUG", 6)],
        planned(op("drop_duplicates", issue_id="I1")),
        planned(op("trim_whitespace", "d", issue_id="I2")),
    )

    assert found == [("MUG", 6)]


def test_merge_runs_first_so_its_mapping_sees_the_raw_values(tmp_path: Path) -> None:
    # The mapping was planned on the raw value "MUG " (with the space). In plan order, trim would
    # turn it into "MUG" first and the mapping would match nothing.
    merge = op("merge_categories", "d", issue_id="I2", mapping=[MergePair(old="MUG ", new="CUP")])

    found = run(
        tmp_path,
        TEXT_AND_NUMBER,
        [("MUG ", 1), ("MUG", 2)],
        planned(op("trim_whitespace", "d", issue_id="I1")),
        planned(merge),
    )

    assert found == [("CUP", 1), ("MUG", 2)]


def test_only_approved_operations_run(tmp_path: Path) -> None:
    found = run(
        tmp_path,
        TEXT_AND_NUMBER,
        [(" a ", 1), (" a ", 1)],
        planned(op("trim_whitespace", "d", issue_id="I1"), approved=False),
        planned(op("drop_duplicates", issue_id="I2")),
    )

    assert found == [(" a ", 1)]  # not trimmed, but the duplicate is gone


def test_the_input_is_never_changed_and_the_outputs_hold_only_the_data(tmp_path: Path) -> None:
    path = table(tmp_path, TEXT_AND_NUMBER, [("a", 1), ("a", 1), ("b", None)])
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    out = tmp_path / "run"
    out.mkdir()

    clean(path, saved(planned(op("drop_duplicates"))), out)

    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in out.iterdir()) == ["cleaned.csv", "cleaned.parquet"]
    assert (out / "cleaned.csv").read_text(encoding="utf-8").splitlines() == ["d,q", "a,1", "b,"]
    names = [
        c[0]
        for c in duckdb.sql(
            f"DESCRIBE SELECT * FROM '{(out / 'cleaned.parquet').as_posix()}'"
        ).fetchall()
    ]
    assert names == ["d", "q"]


def test_rows_stay_in_the_order_they_came(tmp_path: Path) -> None:
    # A B A C: the second A goes, the first stays, and nothing is reordered.
    found = run(
        tmp_path,
        {"d": "VARCHAR"},
        [("A",), ("B",), ("A",), ("C",)],
        planned(op("drop_duplicates")),
    )

    assert found == [("A",), ("B",), ("C",)]


def test_duplicates_count_missing_values_as_equal(tmp_path: Path) -> None:
    found = run(
        tmp_path,
        TEXT_AND_NUMBER,
        [(None, 1), (None, 1), (None, 2)],
        planned(op("drop_duplicates")),
    )

    assert found == [(None, 1), (None, 2)]


def test_drop_rows_keeps_the_rows_where_the_value_is_missing(tmp_path: Path) -> None:
    # Missing is not "less than 0", so those rows stay. NOT (NULL) would drop them.
    below_zero = run(
        tmp_path,
        {"q": "BIGINT"},
        [(-1,), (5,), (None,)],
        planned(op("drop_rows_where", "q", operator="<", value="0")),
    )

    assert below_zero == [(5,), (None,)]


def test_drop_rows_where_text_is_not_equal_keeps_missing_text(tmp_path: Path) -> None:
    found = run(
        tmp_path,
        {"d": "VARCHAR"},
        [("x",), ("y",), (None,)],
        planned(op("drop_rows_where", "d", operator="!=", value="x")),
    )

    assert found == [("x",), (None,)]


def test_drop_rows_where_missing_drops_exactly_the_missing_rows(tmp_path: Path) -> None:
    found = run(
        tmp_path,
        TEXT_AND_NUMBER,
        [("a", 1), (None, 2), ("b", None)],
        planned(op("drop_rows_where", "d", operator="is_missing")),
    )

    assert found == [("a", 1), ("b", None)]


def test_a_decimal_is_compared_as_a_number_on_a_whole_number_column(tmp_path: Path) -> None:
    # Quantity < 4.4 must keep 5 and drop 4 and 1; rounded to 4 it would keep 4.
    found = run(
        tmp_path,
        {"q": "BIGINT"},
        [(1,), (4,), (5,)],
        planned(op("drop_rows_where", "q", operator="<", value="4.4")),
    )

    assert found == [(5,)]


def test_trim_cuts_edge_whitespace_but_leaves_blank_cells_alone(tmp_path: Path) -> None:
    # \s covers tabs and newlines too. The whitespace-only cell belongs to blank_to_missing.
    found = run(
        tmp_path,
        {"d": "VARCHAR"},
        [("x",), (" y ",), ("   ",), (None,), ("\t z\n",), ("in ner",)],
        planned(op("trim_whitespace", "d")),
    )

    assert found == [("x",), ("y",), ("   ",), (None,), ("z",), ("in ner",)]


def test_blank_to_missing_turns_whitespace_only_cells_into_missing(tmp_path: Path) -> None:
    found = run(
        tmp_path,
        {"d": "VARCHAR"},
        [("x",), (" ",), ("",), (None,), (" y",)],
        planned(op("blank_to_missing", "d")),
    )

    assert found == [("x",), (None,), (None,), (None,), (" y",)]


def test_merge_changes_every_old_value_at_once(tmp_path: Path) -> None:
    # a -> b and b -> c in one go: the first b is not merged twice into c.
    mapping = [
        MergePair(old="a", new="b"),
        MergePair(old="b", new="c"),
        MergePair(old="c", new="c"),  # no change
    ]

    found = run(
        tmp_path,
        {"d": "VARCHAR"},
        [("a",), ("b",), ("c",), (None,)],
        planned(op("merge_categories", "d", mapping=mapping)),
    )

    assert found == [("b",), ("c",), ("c",), (None,)]


def test_names_and_values_are_never_pasted_into_the_query(tmp_path: Path) -> None:
    name = 'odd"; DROP TABLE data; --'

    found = run(
        tmp_path,
        {name: "VARCHAR"},
        [("x'; DROP TABLE data; --",), ("keep",)],
        planned(op("drop_rows_where", name, operator="==", value="x'; DROP TABLE data; --")),
    )

    assert found == [("keep",)]


def test_a_column_called_like_the_hidden_row_number_is_refused(tmp_path: Path) -> None:
    path = table(tmp_path, {"__row_id": "BIGINT"}, [(1,)])
    out = tmp_path / "run"
    out.mkdir()

    with pytest.raises(ValueError, match="__row_id"):
        clean(path, saved(planned(op("drop_duplicates"))), out)


def test_the_log_lists_what_ran_in_the_order_it_ran(tmp_path: Path) -> None:
    path = table(tmp_path, TEXT_AND_NUMBER, [(" a", 1), (" a", 1), ("b ", 2)])
    out = tmp_path / "run"
    out.mkdir()
    plan = saved(
        planned(op("drop_duplicates", issue_id="I1"), count=1),
        planned(op("trim_whitespace", "d", issue_id="I3"), count=2),
        planned(op("trim_whitespace", "q", issue_id="I4"), approved=False),
        planned(op("drop_rows_where", "q", operator=">", value="1", issue_id="I2"), count=1),
    )

    log = clean(path, plan, out)

    # Fixed order by kind (trim, drop duplicates, drop rows); I4 was not approved.
    assert [o.issue_id for o in log.operations] == ["I3", "I1", "I2"]
    assert [o.status for o in log.operations] == ["applied"] * 3
    assert [o.planned for o in log.operations] == [2, 1, 1]
    assert log.operations[1].description == "drop duplicate rows"
    assert (log.rows_before, log.rows_after) == (3, 1)


def test_two_operations_of_one_kind_keep_the_plan_order(tmp_path: Path) -> None:
    path = table(tmp_path, TEXT_AND_NUMBER, [(" a", 1)])
    out = tmp_path / "run"
    out.mkdir()
    plan = saved(
        planned(op("trim_whitespace", "d", issue_id="I9")),
        planned(op("trim_whitespace", "d", issue_id="I2")),
    )

    log = clean(path, plan, out)

    assert [o.issue_id for o in log.operations] == ["I9", "I2"]


def test_the_sample_after_dropping_duplicates_and_zero_prices(tmp_path: Path) -> None:
    # Hand count in plain DuckDB on the 5,000-row sample: 4,921 distinct rows, and 4,909 of
    # them have a UnitPrice other than 0 (12 distinct rows have a zero price).
    parquet = ingest(SAMPLE, tmp_path)
    out = tmp_path / "run"
    out.mkdir()
    plan = saved(
        planned(op("drop_rows_where", "UnitPrice", issue_id="I3", operator="==", value="0")),
        planned(op("drop_duplicates", issue_id="I1")),
        planned(op("trim_whitespace", "Description", issue_id="I4")),
    )

    log = clean(parquet, plan, out)

    assert (log.rows_before, log.rows_after) == (5000, 4909)
    path = (out / "cleaned.parquet").as_posix()
    count = f"SELECT count(*) FROM '{path}'"
    assert duckdb.sql(count).fetchall() == [(4909,)]
    padded = r"WHERE regexp_matches(Description, '^\s+\S|\S\s+$')"
    assert duckdb.sql(f"{count} {padded}").fetchall() == [(0,)]


def column_types(run_dir: Path) -> dict[str, str]:
    path = (run_dir / "cleaned.parquet").as_posix()
    return {n: t for n, t, *_ in duckdb.sql(f"DESCRIBE SELECT * FROM '{path}'").fetchall()}


def run_typed(
    tmp_path: Path, columns: dict, rows: list[tuple], *items: PlannedOperation
) -> tuple[list[tuple], dict[str, str]]:
    out = tmp_path / "run"
    out.mkdir()
    clean(table(tmp_path, columns, rows), saved(*items), out)
    return cleaned(out), column_types(out)


def test_cap_pulls_values_in_to_the_promised_limits_and_keeps_the_type(tmp_path: Path) -> None:
    # The limits are the numbers the prompt showed, not recomputed from the data (whose
    # quartiles would give other limits). A missing value stays missing; the type stays whole.
    cap = op("cap_outliers", "q", method="iqr")

    found, types = run_typed(
        tmp_path,
        {"q": "BIGINT"},
        [(1,), (2,), (3,), (4,), (100,), (None,)],
        planned(cap, cap_low=2.0, cap_high=4.0),
    )

    assert found == [(2,), (2,), (3,), (4,), (4,), (None,)]
    assert types == {"q": "BIGINT"}


def test_cap_keeps_the_decimals_of_a_decimal_column(tmp_path: Path) -> None:
    cap = op("cap_outliers", "v", method="iqr")

    found, types = run_typed(
        tmp_path,
        {"v": "DOUBLE"},
        [(0.5,), (9.5,), (5.0,)],
        planned(cap, cap_low=1.5, cap_high=8.5),
    )

    assert found == [(1.5,), (8.5,), (5.0,)]
    assert types == {"v": "DOUBLE"}


def test_cap_with_no_limits_changes_nothing(tmp_path: Path) -> None:
    cap = op("cap_outliers", "v", method="iqr")

    found, _ = run_typed(tmp_path, {"v": "DOUBLE"}, [(None,), (None,)], planned(cap))

    assert found == [(None,), (None,)]


def test_fill_writes_the_promised_value_not_a_recomputed_one(tmp_path: Path) -> None:
    # Prices 1, 1, 1, 5, 9 and a gap. The median the prompt promised is 1. After duplicates are
    # dropped (1, 5, 9 and the gap) the median would be 5: the promise wins.
    fill = op("fill_missing", "p", issue_id="I2", method="median")

    found, _ = run_typed(
        tmp_path,
        {"p": "DOUBLE"},
        [(1.0,), (1.0,), (1.0,), (5.0,), (9.0,), (None,)],
        planned(op("drop_duplicates", issue_id="I1")),
        planned(fill, fill_value=1.0),
    )

    assert found == [(1.0,), (5.0,), (9.0,), (1.0,)]


@pytest.mark.parametrize(
    ("dtype", "method", "value", "gap", "expected"),
    [
        ("BIGINT", "median", 15449, None, 15449),  # a whole-number column stays whole
        ("VARCHAR", "most_common", "MUG", None, "MUG"),
        ("BIGINT", "fixed", "0", None, 0),  # a fixed value is text; it is cast to the column type
        ("DATE", "most_common", "2010-12-01", None, "2010-12-01"),
    ],
)
def test_fill_casts_the_promised_value_to_the_column_type(
    tmp_path: Path, dtype: str, method: str, value: object, gap: object, expected: object
) -> None:
    fill = op("fill_missing", "c", method=method, value=value if method == "fixed" else "")

    found, types = run_typed(tmp_path, {"c": dtype}, [(gap,)], planned(fill, fill_value=value))

    assert str(found[0][0]) == str(expected)
    assert types == {"c": dtype}


def test_fill_with_nothing_to_fill_with_changes_nothing(tmp_path: Path) -> None:
    fill = op("fill_missing", "v", method="median")

    found, _ = run_typed(tmp_path, {"v": "DOUBLE"}, [(None,)], planned(fill))

    assert found == [(None,)]


def test_cap_runs_before_fill_so_the_filled_value_is_not_capped(tmp_path: Path) -> None:
    # Fill 0 under a lower limit of 5. Filled first, the 0 would be capped up to 5.
    found, _ = run_typed(
        tmp_path,
        {"v": "DOUBLE"},
        [(10.0,), (None,), (100.0,)],
        planned(op("fill_missing", "v", issue_id="I1", method="fixed", value="0"), fill_value="0"),
        planned(op("cap_outliers", "v", issue_id="I2", method="iqr"), cap_low=5.0, cap_high=90.0),
    )

    assert found == [(10.0,), (0.0,), (90.0,)]


def test_convert_turns_what_does_not_fit_into_missing(tmp_path: Path) -> None:
    convert = op("parse_type", "d", target_type="integer")

    found, types = run_typed(
        tmp_path, {"d": "VARCHAR"}, [("12",), ("abc",), (None,), ("7",)], planned(convert)
    )

    assert found == [(12,), (None,), (None,), (7,)]
    assert types == {"d": "BIGINT"}


@pytest.mark.parametrize(
    ("target", "dtype", "value", "expected"),
    [
        ("decimal", "DOUBLE", "1.5", 1.5),
        ("date", "DATE", "2010-12-01", "2010-12-01"),
        ("timestamp", "TIMESTAMP", "2010-12-01 08:26:00", "2010-12-01 08:26:00"),
    ],
)
def test_convert_text_to_the_other_types(
    tmp_path: Path, target: str, dtype: str, value: str, expected: object
) -> None:
    found, types = run_typed(
        tmp_path,
        {"d": "VARCHAR"},
        [(value,), ("nope",)],
        planned(op("parse_type", "d", target_type=target)),
    )

    assert (str(found[0][0]), found[1][0], types) == (str(expected), None, {"d": dtype})


def test_convert_a_number_to_text(tmp_path: Path) -> None:
    found, types = run_typed(
        tmp_path,
        {"c": "BIGINT"},
        [(9,), (None,)],
        planned(op("parse_type", "c", target_type="text")),
    )

    assert found == [("9",), (None,)]
    assert types == {"c": "VARCHAR"}


def test_convert_runs_last_so_a_comparison_still_sees_numbers(tmp_path: Path) -> None:
    # `CustomerID > 17000` was planned on numbers. As text, "9" > "17000" is true, so converting
    # first would drop customer 9 by mistake.
    found, _ = run_typed(
        tmp_path,
        {"c": "BIGINT"},
        [(9,), (17500,), (20000,), (None,)],
        planned(op("parse_type", "c", issue_id="I1", target_type="text")),
        planned(op("drop_rows_where", "c", issue_id="I2", operator=">", value="17000")),
    )

    assert found == [("9",), (None,)]
