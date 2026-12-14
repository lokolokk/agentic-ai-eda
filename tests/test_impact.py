"""Impact: code counts what each operation would touch. It changes nothing and runs no LLM text."""

import hashlib
from pathlib import Path

import duckdb
import pytest

from eda_agent.schemas import CleaningPlan, MergePair, Operation
from eda_agent.stages.impact import measure, whole_limits
from eda_agent.stages.ingest import ingest

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"
SAMPLE = Path(__file__).parent.parent / "samples" / "online_retail_5k.csv"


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


def impact_of(parquet: Path, operation: Operation):
    [result] = measure(parquet, CleaningPlan(operations=[operation]))
    return result


@pytest.fixture
def tiny(tmp_path: Path) -> Path:
    return ingest(TINY, tmp_path)


def values_file(tmp_path: Path, values: list[str | None], name: str = "v") -> Path:
    """A parquet file with one text column, written directly (CSV ingest would guess a type)."""
    path = tmp_path / "values.parquet"
    rows = ", ".join("(NULL)" if v is None else f"('{v}')" for v in values)
    quoted = '"' + name.replace('"', '""') + '"'
    duckdb.sql(f"COPY (SELECT * FROM (VALUES {rows}) t({quoted})) TO '{path.as_posix()}'")
    return path


def test_duplicates_count_the_extra_rows(tiny: Path) -> None:
    found = impact_of(tiny, op("drop_duplicates"))

    assert (found.issue_id, found.count, found.unit, found.pct) == ("I1", 1, "rows", 16.67)
    assert found.lossless is False


@pytest.mark.parametrize(
    ("fields", "rows"),
    [
        ({"column": "Quantity", "operator": "<", "value": "0"}, 1),
        # A decimal on a BIGINT column must not be rounded: rounded, these would give 1 and 3.
        ({"column": "Quantity", "operator": "<", "value": "4.4"}, 3),
        ({"column": "Quantity", "operator": ">", "value": "3.6"}, 5),
        ({"column": "CustomerID", "operator": "is_missing"}, 2),
        ({"column": "InvoiceNo", "operator": "==", "value": "536365"}, 2),
        ({"column": "InvoiceNo", "operator": "!=", "value": "536365"}, 4),
        ({"column": "InvoiceDate", "operator": ">=", "value": "2010-12-02"}, 3),
        ({"column": "UnitPrice", "operator": "<=", "value": "1.5"}, 1),
    ],
)
def test_drop_rows_where_counts_the_rows_that_match(tiny: Path, fields: dict, rows: int) -> None:
    found = impact_of(tiny, op("drop_rows_where", **fields))

    assert (found.count, found.unit) == (rows, "rows")


def test_a_value_is_bound_never_pasted_into_the_query(tmp_path: Path) -> None:
    path = values_file(tmp_path, ["a", "b"], name='odd"; DROP TABLE data; --')

    found = impact_of(
        path,
        op(
            "drop_rows_where",
            'odd"; DROP TABLE data; --',
            operator="==",
            value="x'; DROP TABLE data; --",
        ),
    )

    assert found.count == 0
    assert duckdb.sql(f"SELECT count(*) FROM '{path.as_posix()}'").fetchall() == [(2,)]


def test_fill_missing_counts_the_gaps_and_names_the_value(tiny: Path) -> None:
    price = impact_of(tiny, op("fill_missing", "UnitPrice", method="median"))
    median = impact_of(tiny, op("fill_missing", "CustomerID", method="median"))
    common = impact_of(tiny, op("fill_missing", "Description", method="most_common"))
    fixed = impact_of(tiny, op("fill_missing", "CustomerID", method="fixed", value="0"))

    # A whole-number column gets a whole number: 15448.5 rounds to 15449, as milestone 4 will write.
    assert (median.count, median.unit, median.detail) == (2, "cells", "fill with 15449")
    assert price.detail == "fill with 2.5"
    assert (common.count, common.detail) == (1, "fill with MUG")
    assert fixed.detail == "fill with 0"


def test_cap_outliers_counts_cells_outside_the_limits_code_computes(tiny: Path) -> None:
    # Quantity 6, 6, -2, 4, 12, 4: quartiles 4 and 6 give limits 1 to 9; 1% and 99% give -1.7
    # and 11.7. Worked by hand, not read from the code.
    iqr = impact_of(tiny, op("cap_outliers", "Quantity", method="iqr"))
    percent = impact_of(tiny, op("cap_outliers", "Quantity", method="percentile_1_99"))

    assert (iqr.count, iqr.detail) == (2, "limits 1 to 9")
    assert (percent.count, percent.detail) == (2, "limits -1 to 11")


def test_merge_categories_counts_the_cells_that_would_change(tiny: Path) -> None:
    merge = op(
        "merge_categories",
        "Description",
        mapping=[
            MergePair(old="HOLDER", new="MUG"),
            MergePair(old="LANTERN", new="MUG"),
            MergePair(old="MUG", new="MUG"),  # no change: not counted
        ],
    )

    assert impact_of(tiny, merge).count == 2


def test_trim_and_blank_count_cells_that_would_change(tmp_path: Path) -> None:
    path = values_file(tmp_path, ["x", " y ", "   ", None])

    trim = impact_of(path, op("trim_whitespace", "v"))
    blank = impact_of(path, op("blank_to_missing", "v"))

    # Trim counts text with content plus edge spaces (as the profile's `padded` does);
    # whitespace-only cells belong to blank_to_missing.
    assert (trim.count, trim.unit, trim.lossless) == (1, "cells", True)
    assert (blank.count, blank.lossless) == (1, False)


@pytest.mark.parametrize(
    ("values", "target", "all_convert"),
    [
        (["7", "12"], "integer", True),
        (["007", "12"], "integer", False),  # 007 would become 7: an id loses its zeros
        (["7", "x"], "integer", False),
        (["1.5", "2.25"], "decimal", True),
        (["1.50", "2.25"], "decimal", False),
        (["2010-12-01", "2010-12-02"], "date", True),
        (["12/01/2010"], "date", False),
        (["2010-12-01 08:26:00"], "timestamp", True),
    ],
)
def test_a_type_change_is_lossless_only_if_every_value_round_trips(
    tmp_path: Path, values: list[str], target: str, all_convert: bool
) -> None:
    found = impact_of(
        values_file(tmp_path, [*values, None]), op("parse_type", "v", target_type=target)
    )

    assert (found.all_convert, found.lossless) == (all_convert, all_convert)
    assert (found.count, found.unit) == (len(values), "cells")  # nulls are not counted


def test_a_number_column_becomes_text_without_loss(tiny: Path) -> None:
    found = impact_of(tiny, op("parse_type", "CustomerID", target_type="text"))

    assert (found.count, found.all_convert, found.lossless) == (4, True, True)


def test_measuring_never_changes_the_data(tiny: Path) -> None:
    before = hashlib.sha256(tiny.read_bytes()).hexdigest()

    measure(tiny, CleaningPlan(operations=[op("drop_duplicates")]))

    assert hashlib.sha256(tiny.read_bytes()).hexdigest() == before


def test_results_follow_the_plan_order(tiny: Path) -> None:
    plan = CleaningPlan(
        operations=[
            op("drop_duplicates", issue_id="I1"),
            op("trim_whitespace", "Description", issue_id="F3"),
        ]
    )

    assert [m.issue_id for m in measure(tiny, plan)] == ["I1", "F3"]


def test_the_sample_matches_the_known_mess(tmp_path: Path) -> None:
    # Expected numbers: samples/README.md, plus the whitespace count found by hand in DuckDB.
    sample = ingest(SAMPLE, tmp_path)
    plan = CleaningPlan(
        operations=[
            op("drop_duplicates", issue_id="I1"),
            op("drop_rows_where", "UnitPrice", operator="==", value="0", issue_id="I2"),
            op("drop_rows_where", "CustomerID", operator="is_missing", issue_id="I3"),
            op("trim_whitespace", "Description", issue_id="I4"),
        ]
    )

    found = {m.issue_id: m for m in measure(sample, plan)}

    assert (found["I1"].count, found["I1"].pct) == (79, 1.58)
    assert found["I2"].count == 12
    assert (found["I3"].count, found["I3"].pct) == (1205, 24.1)
    assert (found["I4"].count, found["I4"].unit) == (962, "cells")


def test_capping_an_all_missing_column_touches_nothing(tmp_path: Path) -> None:
    path = tmp_path / "gaps.parquet"
    duckdb.sql(f"COPY (SELECT NULL::DOUBLE AS v FROM range(3)) TO '{path.as_posix()}'")

    found = impact_of(path, op("cap_outliers", "v", method="iqr"))

    assert (found.count, found.detail) == (0, "no values")


def test_a_type_change_counts_the_values_that_would_become_missing(tmp_path: Path) -> None:
    # "abc" does not convert, so it would become missing. Missing cells are not counted.
    path = values_file(tmp_path, ["12", "abc", "7", None])

    to_integer = impact_of(path, op("parse_type", "v", target_type="integer"))
    to_text = impact_of(path, op("parse_type", "v", target_type="text"))

    assert (to_integer.count, to_integer.lost, to_integer.lossless) == (3, 1, False)
    assert (to_text.count, to_text.lost) == (3, 0)


def test_a_lossless_type_change_loses_nothing(tmp_path: Path) -> None:
    found = impact_of(
        values_file(tmp_path, ["7", "12"]), op("parse_type", "v", target_type="integer")
    )

    assert (found.lost, found.lossless) == (0, True)


def test_the_fill_value_is_kept_as_the_exact_value_the_prompt_promises(tiny: Path) -> None:
    # Worked by hand on tests/fixtures/tiny.csv (see the fill test above): the detail text shows
    # a rounded value, the field holds what milestone 4 writes.
    whole = impact_of(tiny, op("fill_missing", "CustomerID", method="median"))
    price = impact_of(tiny, op("fill_missing", "UnitPrice", method="median"))
    common = impact_of(tiny, op("fill_missing", "Description", method="most_common"))
    fixed = impact_of(tiny, op("fill_missing", "CustomerID", method="fixed", value="0"))
    cap = impact_of(tiny, op("cap_outliers", "Quantity", method="iqr"))

    assert (whole.fill_value, type(whole.fill_value)) == (15449, int)  # 15448.5 rounded
    assert price.fill_value == 2.5
    assert common.fill_value == "MUG"
    assert fixed.fill_value == "0"
    assert cap.fill_value is None


def test_the_fill_value_is_none_when_there_is_nothing_to_fill_with(tmp_path: Path) -> None:
    path = tmp_path / "gaps.parquet"
    duckdb.sql(f"COPY (SELECT NULL::DOUBLE AS v FROM range(3)) TO '{path.as_posix()}'")

    found = impact_of(path, op("fill_missing", "v", method="median"))

    assert (found.count, found.fill_value) == (3, None)


def test_the_cap_limits_are_kept_as_the_exact_numbers_the_prompt_promises(tiny: Path) -> None:
    # tiny Quantity 6, 6, -2, 4, 12, 4: quartiles 4 and 6 give limits 1 to 9 (by hand).
    iqr = impact_of(tiny, op("cap_outliers", "Quantity", method="iqr"))
    percent = impact_of(tiny, op("cap_outliers", "Quantity", method="percentile_1_99"))
    other = impact_of(tiny, op("trim_whitespace", "Description"))

    assert (iqr.cap_low, iqr.cap_high) == (1, 9)
    # 1% and 99% give -1.7 and 11.7; Quantity is whole numbers, so they round inward (T4).
    assert (percent.cap_low, percent.cap_high) == (-1, 11)
    assert (other.cap_low, other.cap_high) == (None, None)


def test_the_sample_cap_limits(tmp_path: Path) -> None:
    # Hand count in plain DuckDB: Quantity quartiles 1 and 10, so limits 1 - 13.5 and 10 + 13.5.
    sample = ingest(SAMPLE, tmp_path)

    found = impact_of(sample, op("cap_outliers", "Quantity", method="iqr"))

    assert (found.cap_low, found.cap_high) == (-12, 23)  # -12.5 and 23.5, rounded inward
    assert found.count == 572


def test_cap_limits_on_a_decimal_column_keep_their_decimals(tmp_path: Path) -> None:
    # 0.5, 1.5, 2.5, 3.5, 99.5: quartiles 1.5 and 3.5, spread 1.5 * 2 = 3, so limits -1.5 and
    # 6.5 (by hand). Only whole-number columns are rounded.
    path = tmp_path / "d.parquet"
    duckdb.sql(
        "COPY (SELECT CAST(v AS DOUBLE) AS v "
        "FROM (VALUES (0.5), (1.5), (2.5), (3.5), (99.5)) t(v)) "
        f"TO '{path.as_posix()}'"
    )

    found = impact_of(path, op("cap_outliers", "v", method="iqr"))

    assert (found.cap_low, found.cap_high, found.count) == (-1.5, 6.5, 1)


def test_all_missing_column_has_no_cap_limits(tmp_path: Path) -> None:
    path = tmp_path / "gaps.parquet"
    duckdb.sql(f"COPY (SELECT NULL::DOUBLE AS v FROM range(3)) TO '{path.as_posix()}'")

    found = impact_of(path, op("cap_outliers", "v", method="iqr"))

    assert (found.cap_low, found.cap_high) == (None, None)


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [
        (-12.5, 23.5, (-12, 23)),  # inward: a whole-number column never gets a decimal limit
        (1.0, 9.0, (1, 9)),
        (-1.7, 11.7, (-1, 11)),
        # Inward would cross (2 > 1): widen to the nearest whole numbers instead.
        (1.2, 1.8, (1, 2)),
    ],
)
def test_whole_number_limits_round_inward(
    low: float, high: float, expected: tuple[int, int]
) -> None:
    assert whole_limits(low, high) == expected
