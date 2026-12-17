"""Totals engine: code computes every table. Expected values are counted by hand on tiny tables,
or by plain DuckDB written in the test (never through the code under test)."""

from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError

from eda_agent.schemas import ChartSpec, ColumnProfile, Profile
from eda_agent.stages.tables import check_spec, totals

SAMPLE = Path(__file__).parent.parent / "samples" / "online_retail_5k.csv"


def spec(**fields: object) -> ChartSpec:
    base = {
        "type": "bar",
        "by": "Country",
        "time_step": "",
        "measure": "Quantity",
        "times": "",
        "total": "sum",
        "top": 10,
        "filter_column": "",
        "operator": "",
        "value": "",
        "log_scale": False,
        "title": "t",
    }
    return ChartSpec.model_validate({**base, **fields})


def parquet(tmp_path: Path, columns: str, rows: str) -> Path:
    """`columns` is e.g. '(Country, Quantity)'; `rows` is a VALUES list."""
    path = tmp_path / "t.parquet"
    with duckdb.connect() as con:
        select = f"SELECT * FROM (VALUES {rows}) t{columns}"
        con.execute(f"COPY ({select}) TO '{path.as_posix()}' (FORMAT PARQUET)")
    return path


def pairs(table) -> list[tuple[str, object, str]]:
    return [(r.label, r.value, r.kind) for r in table.rows]


@pytest.fixture
def three(tmp_path: Path) -> Path:
    # France 100 + 10, UK 50
    return parquet(tmp_path, "(Country, Quantity)", "('France', 100), ('France', 10), ('UK', 50)")


def test_top_1_gives_others_and_total(three: Path) -> None:
    table = totals(three, spec(top=1))
    assert pairs(table) == [
        ("France", 110, "group"),
        ("Others", 50, "others"),
        ("Total", 160, "total"),
    ]
    assert table.measure_name == "sum of Quantity"
    assert 110 / 160 == pytest.approx(0.6875)


def test_no_others_row_when_every_group_is_shown(three: Path) -> None:
    assert pairs(totals(three, spec(top=5))) == [
        ("France", 110, "group"),
        ("UK", 50, "group"),
        ("Total", 160, "total"),
    ]


def test_top_0_means_10_and_over_10_is_a_spec_problem() -> None:
    assert spec(top=0).top == 10
    assert spec(type="line", time_step="day", by="d", top=3).top == 0


def test_count_counts_rows_and_ignores_measure(three: Path) -> None:
    table = totals(three, spec(total="count", measure="Quantity", top=1))
    assert pairs(table) == [
        ("France", 2, "group"),
        ("Others", 1, "others"),
        ("Total", 3, "total"),
    ]
    assert table.measure_name == "count of rows"


def test_mean_has_no_others_and_no_total(three: Path) -> None:
    table = totals(three, spec(total="mean", top=1))
    assert pairs(table) == [("France", 55, "group")]
    assert table.measure_name == "mean of Quantity"


def test_measure_times_another_column(tmp_path: Path) -> None:
    path = parquet(tmp_path, "(Country, Q, P)", "('A', 2, 1.5), ('A', 4, 0.5), ('B', 1, 1.0)")
    table = totals(path, spec(measure="Q", times="P"))
    assert pairs(table) == [("A", 5.0, "group"), ("B", 1.0, "group"), ("Total", 6.0, "total")]
    assert table.measure_name == "sum of Q × P"


def test_missing_group_shows_and_counts_in_the_total(tmp_path: Path) -> None:
    path = parquet(tmp_path, "(Country, Quantity)", "('A', 5), (NULL, 3), (NULL, 2), ('B', 1)")
    assert pairs(totals(path, spec(top=1))) == [
        ("A", 5, "group"),
        ("Others", 1, "others"),
        ("(missing)", 5, "missing"),
        ("Total", 11, "total"),
    ]


def test_a_group_named_total_is_still_a_group(tmp_path: Path) -> None:
    path = parquet(tmp_path, "(Country, Quantity)", "('Total', 5), ('Others', 3)")
    assert [r.kind for r in totals(path, spec(top=1)).rows] == ["group", "others", "total"]


def test_ties_break_by_label(tmp_path: Path) -> None:
    path = parquet(tmp_path, "(Country, Quantity)", "('B', 5), ('A', 5), ('C', 5)")
    assert pairs(totals(path, spec(top=1)))[0] == ("A", 5, "group")


def test_filter_keeps_matching_rows_and_drops_missing(tmp_path: Path) -> None:
    path = parquet(tmp_path, "(Country, Quantity)", "('A', 5), ('A', 20), ('B', 1), ('C', NULL)")
    over = totals(path, spec(filter_column="Quantity", operator=">", value="4.5"))
    assert pairs(over) == [("A", 25, "group"), ("Total", 25, "total")]
    # != drops rows where the filter column is missing (SQL rule): no "(missing)" row appears
    gaps = parquet(tmp_path, "(Country, Quantity)", "('A', 5), (NULL, 7), ('B', 1)")
    not_a = totals(gaps, spec(filter_column="Country", operator="!=", value="A"))
    assert pairs(not_a) == [("B", 1, "group"), ("Total", 1, "total")]


def test_filter_that_leaves_nothing_gives_an_empty_table(three: Path) -> None:
    table = totals(three, spec(filter_column="Quantity", operator=">", value="1000"))
    assert table.rows == []


def test_line_runs_in_time_order_and_skips_missing_dates(tmp_path: Path) -> None:
    path = parquet(
        tmp_path,
        "(d, Quantity)",
        "(DATE '2011-03-15', 1), (DATE '2010-12-31', 2), (DATE '2011-03-02', 4), (NULL, 8)",
    )
    month = totals(path, spec(type="line", by="d", time_step="month"))
    assert pairs(month) == [("2010-12", 2, "group"), ("2011-03", 5, "group")]
    year = totals(path, spec(type="line", by="d", time_step="year"))
    assert pairs(year) == [("2010", 2, "group"), ("2011", 5, "group")]


def test_week_starts_on_monday_and_day_is_the_date(tmp_path: Path) -> None:
    # 2011-03-02 is a Wednesday: its week starts Monday 2011-02-28
    path = parquet(tmp_path, "(d, Quantity)", "(TIMESTAMP '2011-03-02 10:00:00', 4)")
    assert pairs(totals(path, spec(type="line", by="d", time_step="week"))) == [
        ("2011-02-28", 4, "group")
    ]
    assert pairs(totals(path, spec(type="line", by="d", time_step="day"))) == [
        ("2011-03-02", 4, "group")
    ]


def test_bar_by_time_step_ranks_by_value(tmp_path: Path) -> None:
    path = parquet(
        tmp_path,
        "(d, Quantity)",
        "(DATE '2011-01-05', 1), (DATE '2011-02-05', 9), (DATE '2011-02-06', 1)",
    )
    table = totals(path, spec(by="d", time_step="month", top=1))
    assert pairs(table) == [
        ("2011-02", 10, "group"),
        ("Others", 1, "others"),
        ("Total", 11, "total"),
    ]


def test_histogram_has_20_bins_and_the_max_lands_in_the_last(tmp_path: Path) -> None:
    # 0..20 step 1 (21 values): width 1, bin 19 holds 19 and 20
    values = ", ".join(f"({n})" for n in range(21))
    path = parquet(tmp_path, "(Quantity)", values)
    table = totals(path, spec(type="histogram", by="", total="count"))
    assert len(table.rows) == 20
    assert all(r.kind == "bin" for r in table.rows)
    assert [r.value for r in table.rows] == [1] * 19 + [2]
    assert table.rows[0].label == "0 to 1"
    assert table.rows[-1].label == "19 to 20"
    assert table.measure_name == "rows by Quantity"


def test_histogram_of_one_value_and_of_no_values(tmp_path: Path) -> None:
    one = parquet(tmp_path, "(Quantity)", "(5), (5), (5)")
    assert pairs(totals(one, spec(type="histogram", by="", total="count"))) == [("5", 3, "bin")]
    none = parquet(tmp_path, "(Quantity)", "(CAST(NULL AS INTEGER))")
    assert totals(none, spec(type="histogram", by="", total="count")).rows == []


def test_column_names_are_quoted(tmp_path: Path) -> None:
    path = parquet(tmp_path, '("a""b", "c d")', "('x', 2)")
    table = totals(path, spec(by='a"b', measure="c d"))
    assert pairs(table) == [("x", 2, "group"), ("Total", 2, "total")]


def test_sample_money_by_country_matches_plain_duckdb(tmp_path: Path) -> None:
    path = tmp_path / "sample.parquet"
    with duckdb.connect() as con:
        con.execute(
            f"COPY (SELECT * FROM read_csv('{SAMPLE.as_posix()}')) "
            f"TO '{path.as_posix()}' (FORMAT PARQUET)"
        )
        expected = con.execute(
            "SELECT Country, sum(Quantity * UnitPrice) s FROM read_csv(?) "
            "GROUP BY Country ORDER BY s DESC, Country LIMIT 5",
            [str(SAMPLE)],
        ).fetchall()
        everything = con.execute(
            "SELECT sum(Quantity * UnitPrice) FROM read_csv(?)", [str(SAMPLE)]
        ).fetchall()[0][0]
    table = totals(path, spec(measure="Quantity", times="UnitPrice", top=5))
    groups = [r for r in table.rows if r.kind == "group"]
    assert [r.label for r in groups] == [c for c, _ in expected]
    for row, (_, value) in zip(groups, expected, strict=True):
        assert row.value == pytest.approx(value)
    assert table.rows[-1].kind == "total"
    assert table.rows[-1].value == pytest.approx(everything)
    assert sum(r.value for r in table.rows if r.kind != "total") == pytest.approx(everything)


# --- the spec itself and check_spec ---


def col(name: str, dtype: str) -> ColumnProfile:
    return ColumnProfile(name=name, dtype=dtype, nulls=0, null_pct=0.0, distinct=2)


PROFILE = Profile(
    rows=3,
    duplicate_rows=0,
    columns=[
        col("Country", "VARCHAR"),
        col("Quantity", "BIGINT"),
        col("UnitPrice", "DOUBLE"),
        col("InvoiceDate", "TIMESTAMP"),
        col("Born", "DATE"),
    ],
)


def test_a_good_spec_has_no_problem() -> None:
    assert check_spec(spec(), PROFILE) == ""
    assert check_spec(spec(measure="Quantity", times="UnitPrice"), PROFILE) == ""
    assert check_spec(spec(type="line", by="InvoiceDate", time_step="month"), PROFILE) == ""
    assert check_spec(spec(filter_column="Born", operator=">", value="2011-01-01"), PROFILE) == ""
    assert check_spec(spec(filter_column="Quantity", operator=">", value="4.5"), PROFILE) == ""
    assert check_spec(spec(type="histogram", by="", total="count"), PROFILE) == ""


@pytest.mark.parametrize(
    ("fields", "word"),
    [
        ({"by": "Nope"}, "Nope"),
        ({"measure": "Country"}, "number"),
        ({"measure": "Quantity", "times": "Country"}, "number"),
        ({"measure": "Nope"}, "Nope"),
        ({"type": "line", "by": "Country", "time_step": "month"}, "date"),
        ({"by": "Quantity", "time_step": "day"}, "date"),
        ({"top": 11}, "10"),
        ({"filter_column": "Nope", "operator": "==", "value": "1"}, "Nope"),
        ({"filter_column": "Quantity", "operator": ">", "value": "lots"}, "lots"),
        ({"filter_column": "Born", "operator": ">", "value": "not a date"}, "not a date"),
        ({"type": "histogram", "by": "", "measure": "Country", "total": "count"}, "number"),
    ],
)
def test_a_broken_spec_gets_one_line_naming_the_problem(fields: dict, word: str) -> None:
    problem = check_spec(spec(**fields), PROFILE)
    assert word in problem
    assert "\n" not in problem


@pytest.mark.parametrize(
    "fields",
    [
        {"by": ""},
        {"type": "line", "time_step": ""},
        {"type": "histogram", "by": "", "measure": ""},
        {"measure": ""},
        {"filter_column": "Quantity"},
        {"filter_column": "Quantity", "operator": ">"},
        {"top": -1},
        {"times": "UnitPrice", "measure": ""},
    ],
)
def test_a_spec_missing_a_needed_field_fails_validation(fields: dict) -> None:
    with pytest.raises(ValidationError):
        spec(**fields)


def test_fields_a_type_does_not_use_are_cleared() -> None:
    hist = spec(type="histogram", by="Country", time_step="day", top=5, total="sum")
    assert (hist.by, hist.time_step, hist.top, hist.total) == ("", "", 0, "count")
    count = spec(total="count", measure="Quantity", times="UnitPrice")
    assert (count.measure, count.times) == ("", "")
    assert spec(operator="", value="x").value == ""


def test_two_whole_number_columns_can_multiply_past_64_bits(tmp_path: Path) -> None:
    path = tmp_path / "big.parquet"
    with duckdb.connect() as con:
        con.execute(
            "COPY (SELECT 'x' AS g, 4000000000::BIGINT AS a, 4000000000::BIGINT AS b) "
            f"TO '{path.as_posix()}' (FORMAT PARQUET)"
        )
    big = ChartSpec.model_validate(
        {
            "type": "bar", "by": "g", "time_step": "", "measure": "a", "times": "b",
            "total": "sum", "top": 10, "filter_column": "", "operator": "", "value": "",
            "log_scale": False, "title": "t",
        }
    )  # fmt: skip

    assert totals(path, big).rows[0].value == 16_000_000_000_000_000_000
