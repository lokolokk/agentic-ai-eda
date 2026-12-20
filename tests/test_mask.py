"""Rows behind every number (ADR-0009): code counts them, and Qwen never sees a number that
fewer than 5 rows stand behind. Every expected value is counted by hand from the VALUES below."""

import json
from pathlib import Path

import duckdb
from fakes import FakeSend, config

from eda_agent.agents.chart import order_charts
from eda_agent.agents.insight import write_insights
from eda_agent.agents.inspector import inspect_profile
from eda_agent.schemas import ChartSpec, ColumnProfile, Profile, TotalsRow, TotalsTable, ValueCount
from eda_agent.stages.mask import MIN_ROWS, mask_profile, mask_table
from eda_agent.stages.tables import totals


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
        "title": "Quantity by Country",
    }
    return ChartSpec.model_validate({**base, **fields})


def parquet(tmp_path: Path, rows: str, columns: str = "(Country, Quantity)") -> Path:
    path = tmp_path / "t.parquet"
    with duckdb.connect() as con:
        con.execute(
            f"COPY (SELECT * FROM (VALUES {rows}) t{columns}) "
            f"TO '{path.as_posix()}' (FORMAT PARQUET)"
        )
    return path


def many(country: str, count: int, quantity: int = 1) -> str:
    """`count` rows of one country, as a VALUES list."""
    return ", ".join(f"('{country}', {quantity})" for _ in range(count))


def rows_of(table: TotalsTable) -> list[tuple[str, int | float | None, int | None]]:
    return [(r.label, r.value, r.n) for r in table.rows]


# --- n: the rows behind each number ---


def test_every_row_of_a_bar_carries_the_rows_behind_it(tmp_path: Path) -> None:
    # France 3 rows (1+1+1), UK 2 rows (10+10), 2 rows with no country (5+5): 7 rows, Total 32
    path = parquet(tmp_path, f"{many('France', 3)}, {many('UK', 2, 10)}, (NULL, 5), (NULL, 5)")

    table = totals(path, spec(top=1))

    assert rows_of(table) == [
        ("UK", 20, 2),
        ("Others", 3, 3),
        ("(missing)", 10, 2),
        ("Total", 33, 7),
    ]


def test_a_count_total_counts_every_row_and_a_sum_counts_the_rows_that_have_a_number(
    tmp_path: Path,
) -> None:
    # Six salary rows for one team, but only one of them has a number.
    path = parquet(
        tmp_path, "('A', 98000), ('A', NULL), ('A', NULL), ('A', NULL), ('A', NULL), ('A', NULL)"
    )

    summed = totals(path, spec())
    counted = totals(path, spec(total="count"))

    assert rows_of(summed) == [("A", 98000, 1), ("Total", 98000, 1)]
    assert rows_of(counted) == [("A", 6, 6), ("Total", 6, 6)]


def test_a_mean_counts_the_rows_that_have_a_number(tmp_path: Path) -> None:
    path = parquet(tmp_path, "('A', 2), ('A', 4), ('A', NULL)")

    assert rows_of(totals(path, spec(total="mean"))) == [("A", 3, 2)]


def test_a_product_counts_only_rows_where_both_numbers_exist(tmp_path: Path) -> None:
    path = parquet(tmp_path, "('A', 2, 3), ('A', 4, NULL), ('A', NULL, 5)", "(Country, Q, P)")

    table = totals(path, spec(measure="Q", times="P"))

    assert rows_of(table) == [("A", 6, 1), ("Total", 6, 1)]


def test_a_line_and_a_filter_count_their_own_rows(tmp_path: Path) -> None:
    path = parquet(
        tmp_path,
        "(DATE '2011-01-05', 1), (DATE '2011-01-06', 2), "
        "(DATE '2011-02-01', 4), (DATE '2011-02-02', 100)",
        "(d, Quantity)",
    )

    line = totals(
        path,
        spec(
            type="line",
            by="d",
            time_step="month",
            filter_column="Quantity",
            operator="<",
            value="50",
        ),
    )

    assert rows_of(line) == [("2011-01", 3, 2), ("2011-02", 4, 1)]


def test_a_histogram_bin_counts_its_rows(tmp_path: Path) -> None:
    path = parquet(tmp_path, "(0), (0), (10)", "(Quantity)")

    table = totals(path, spec(type="histogram", by="", total="count"))

    assert [r.n for r in table.rows] == [2] + [0] * 18 + [1]


# --- the table Qwen is given ---


def row(label: str, value: float, kind: str, n: int | None) -> TotalsRow:
    return TotalsRow(label=label, value=value, kind=kind, n=n)


def table_of(*rows: TotalsRow, **fields: object) -> TotalsTable:
    return TotalsTable(spec=spec(**fields), measure_name="sum of Quantity", rows=list(rows))


def shown(masked: TotalsTable) -> list[str]:
    return [r.label for r in masked.rows]


def test_a_table_with_enough_rows_behind_every_number_is_not_changed() -> None:
    full = table_of(
        row("UK", 50, "group", 5), row("France", 40, "group", 6), row("Total", 90, "total", 11)
    )

    assert mask_table(full) == full


def test_one_row_per_group_hides_every_group_but_the_total_of_five_rows_stays() -> None:
    # Mean salary by id: each group is one person.
    full = table_of(
        *[row(f"id{i}", 1000 + i, "group", 1) for i in range(5)], row("Total", 5010, "total", 5)
    )

    assert shown(mask_table(full)) == ["Total"]


def test_a_group_of_two_rows_is_hidden_and_so_is_the_smallest_shown_one() -> None:
    # Total minus UK and France would give the 2 Netherlands rows, and 14 Australia rows are the
    # smallest shown group, so they go too: 16 rows are left behind the Total.
    full = table_of(
        row("UK", 4746, "group", 4746),
        row("France", 20, "group", 20),
        row("Australia", 14, "group", 14),
        row("Netherlands", 97, "group", 2),
        row("Total", 4877, "total", 4782),
    )

    assert shown(mask_table(full)) == ["UK", "France", "Total"]


def test_one_small_group_and_a_total_would_give_it_away_so_a_big_group_goes_too() -> None:
    full = table_of(
        row("A", 300, "group", 30), row("B", 7, "group", 1), row("Total", 307, "total", 31)
    )

    assert shown(mask_table(full)) == ["Total"]


def test_two_one_row_groups_together_are_still_fewer_than_five_rows() -> None:
    full = table_of(
        row("A", 300, "group", 30),
        row("B", 7, "group", 1),
        row("C", 8, "group", 1),
        row("Total", 315, "total", 32),
    )

    assert shown(mask_table(full)) == ["Total"]


def test_a_small_group_inside_others_hides_others_and_one_more() -> None:
    # Others holds one row. B is the smallest shown group.
    full = table_of(
        row("A", 200, "group", 20),
        row("B", 100, "group", 10),
        row("Others", 5, "others", 1),
        row("Total", 305, "total", 31),
    )

    assert shown(mask_table(full)) == ["A", "Total"]


def test_others_goes_first_when_it_is_shown_and_something_small_is_hidden() -> None:
    # Two rows with no country are hidden. Hiding Others (12 rows) is enough and keeps A's share.
    full = table_of(
        row("A", 200, "group", 20),
        row("Others", 12, "others", 12),
        row("(missing)", 2, "missing", 2),
        row("Total", 214, "total", 34),
    )

    assert shown(mask_table(full)) == ["A", "Total"]


def test_five_hidden_rows_in_all_are_enough_so_nothing_else_goes() -> None:
    full = table_of(
        row("A", 100, "group", 10),
        row("B", 7, "group", 1),
        row("C", 4, "group", 4),
        row("Total", 111, "total", 15),
    )

    assert shown(mask_table(full)) == ["A", "Total"]


def test_a_total_over_fewer_than_five_rows_is_hidden_too() -> None:
    full = table_of(row("A", 3, "group", 2), row("B", 4, "group", 1), row("Total", 7, "total", 3))

    assert shown(mask_table(full)) == []


def test_a_table_without_a_total_hides_only_the_small_rows() -> None:
    full = table_of(
        row("2011-01", 5, "group", 40),
        row("2011-02", 4, "group", 3),
        type="line",
        by="d",
        time_step="month",
    )

    assert shown(mask_table(full)) == ["2011-01"]


def test_a_row_that_does_not_know_its_rows_is_hidden() -> None:
    full = table_of(TotalsRow(label="A", value=1, kind="group"))  # n is None

    assert mask_table(full).rows == []


def test_a_histogram_is_hidden_whole() -> None:
    # The first and last bar edges give away the column's smallest and largest value.
    full = table_of(row("0 to 30", 4890, "bin", 4890), type="histogram", by="", total="count")

    assert mask_table(full).rows == []


# --- the profile Qwen is given after cleaning ---


def column(name: str, **fields: object) -> ColumnProfile:
    base = {"dtype": "VARCHAR", "nulls": 0, "null_pct": 0.0, "distinct": 2}
    return ColumnProfile(name=name, **(base | fields))


def test_the_smallest_and_largest_value_are_hidden_from_every_column() -> None:
    profile = Profile(
        rows=100,
        duplicate_rows=0,
        columns=[
            column("UnitPrice", dtype="DOUBLE", min=0.03, max=607.49, mean=3.8, std=13.3),
            column(
                "InvoiceDate",
                dtype="TIMESTAMP",
                min="2010-12-01 08:26:00",
                max="2010-12-02 18:08:00",
            ),
            column("Name", min_length=4, max_length=14),
        ],
    )

    price, date, name = mask_profile(profile).columns

    assert (price.min, price.max, price.mean, price.std) == (None, None, 3.8, 13.3)
    assert (date.min, date.max) == (None, None)
    assert (name.min_length, name.max_length) == (None, None)


def test_the_mean_is_hidden_when_fewer_than_five_rows_have_a_number() -> None:
    profile = Profile(
        rows=100,
        duplicate_rows=0,
        columns=[column("Salary", dtype="DOUBLE", nulls=96, null_pct=96.0, mean=98000.0, std=0.0)],
    )

    (salary,) = mask_profile(profile).columns

    assert (salary.mean, salary.std) == (None, None)


def counts(*pairs: tuple[str, int]) -> list[ValueCount]:
    return [ValueCount(value=v, count=n) for v, n in pairs]


def test_values_with_fewer_than_five_rows_leave_the_list() -> None:
    profile = Profile(
        rows=97,
        duplicate_rows=0,
        columns=[
            column(
                "Country",
                distinct=4,
                top_values=counts(("UK", 60), ("France", 30), ("Norway", 5), ("Netherlands", 2)),
            )
        ],
    )

    (country,) = mask_profile(profile).columns

    # Netherlands (2) is hidden; the 3 rows left behind it are fewer than 5, so Norway (5) goes too.
    assert [(v.value, v.count) for v in country.top_values] == [("UK", 60), ("France", 30)]


def test_a_list_of_the_most_common_values_has_no_hidden_remainder_to_protect() -> None:
    profile = Profile(
        rows=100,
        duplicate_rows=0,
        columns=[column("Item", distinct=50, top_values=counts(("a", 20), ("b", 9), ("c", 4)))],
    )

    (item,) = mask_profile(profile).columns

    assert [(v.value, v.count) for v in item.top_values] == [("a", 20), ("b", 9)]


def test_value_shapes_follow_the_same_rule() -> None:
    profile = Profile(
        rows=100,
        duplicate_rows=0,
        columns=[column("Code", shapes=counts(("AAA", 90), ("AA9", 3)))],
    )

    (code,) = mask_profile(profile).columns

    assert [v.value for v in code.shapes] == ["AAA"]


def test_the_threshold_is_five() -> None:
    assert MIN_ROWS == 5


# --- what the agents send ---


def sample_profile() -> Profile:
    return Profile(
        rows=100,
        duplicate_rows=0,
        columns=[
            column(
                "Country",
                distinct=3,
                top_values=counts(("UK", 90), ("France", 8), ("Netherlands", 2)),
            ),
            column("UnitPrice", dtype="DOUBLE", min=0.03, max=607.49, mean=3.8, std=13.3),
        ],
    )


def written(*claims: dict) -> str:
    return json.dumps({"cannot_answer": "", "claims": list(claims)})


def claim(kind: str, group: str, value: str, text: str) -> dict:
    return {
        "kind": kind,
        "table": "T1",
        "group": group,
        "value": value,
        "text": text,
        "answer": False,
    }


def test_the_chart_agent_never_sees_the_extremes_or_rare_values_of_a_cleaned_table(
    tmp_path: Path,
) -> None:
    send = FakeSend(json.dumps({"charts": [spec(measure="UnitPrice").model_dump()] * 3}))

    order_charts(
        sample_profile(), None, [], config=config(), log_path=tmp_path / "log.jsonl", send=send
    )

    text = send.calls[0][1]["content"]
    assert "607.49" not in text and "0.03" not in text and "Netherlands" not in text
    assert "UK" in text and "mean 3.8" in text


def test_the_inspector_still_sees_everything_because_it_has_to_find_the_errors(
    tmp_path: Path,
) -> None:
    send = FakeSend(json.dumps({"issues": [], "dismissed": [], "column_meanings": []}))

    try:
        inspect_profile(
            sample_profile(), [], None, config=config(), log_path=tmp_path / "log.jsonl", send=send
        )
    except Exception:
        pass  # the reply is not valid for this profile; only what was sent matters

    text = send.calls[0][1]["content"]
    assert "607.49" in text and "Netherlands" in text


def insight_run(tmp_path: Path, rows: str, chart: ChartSpec, replies: list[str], question=None):
    path = parquet(tmp_path, rows)
    send = FakeSend(*replies)
    result = write_insights(
        Profile(
            rows=1,
            duplicate_rows=0,
            columns=[column("Country"), column("Quantity", dtype="BIGINT")],
        ),
        question,
        [],
        [totals(path, chart)],
        path,
        config=config(),
        log_path=tmp_path / "log.jsonl",
        send=send,
    )
    return result, send


NO_TABLES = json.dumps({"tables": []})
# UK 50 rows (1 each), France 40, Australia 14, Netherlands 2 (97 each): Total 106 rows.
ROWS = ", ".join(
    [many("UK", 50), many("France", 40), many("Australia", 14), many("Netherlands", 2, 97)]
)


def test_qwen_gets_the_shown_rows_and_a_line_saying_some_are_hidden(tmp_path: Path) -> None:
    _, send = insight_run(
        tmp_path, ROWS, spec(), [NO_TABLES, written(claim("total", "UK", "50", "UK: 50"))]
    )

    text = send.calls[0][1]["content"]
    assert "<v>UK</v> = 50" in text and "<v>France</v> = 40" in text and "Total = 298" in text
    assert "Netherlands" not in text and "Australia" not in text and "194" not in text
    assert "(2 rows hidden: small groups)" in text


def test_the_numbers_of_rows_are_never_shown_to_qwen(tmp_path: Path) -> None:
    _, send = insight_run(
        tmp_path, ROWS, spec(), [NO_TABLES, written(claim("total", "UK", "50", "UK: 50"))]
    )

    assert (
        "n =" not in send.calls[0][1]["content"]
        and "rows behind =" not in send.calls[0][1]["content"]
    )


def test_a_claim_on_a_hidden_row_is_dropped_even_when_the_number_is_right(tmp_path: Path) -> None:
    right = claim("total", "Netherlands", "194", "The Netherlands bought 194 units")
    result, _ = insight_run(tmp_path, ROWS, spec(), [NO_TABLES, written(right)])

    [checked] = result.checked
    assert not checked.kept
    assert checked.found == "hidden from the AI: fewer than 5 rows behind it"


def test_a_claim_on_a_shown_row_is_kept(tmp_path: Path) -> None:
    result, _ = insight_run(
        tmp_path, ROWS, spec(), [NO_TABLES, written(claim("total", "UK", "50", "UK: 50"))]
    )

    assert [c.kept for c in result.checked] == [True]


def test_the_full_table_stays_for_the_user(tmp_path: Path) -> None:
    result, _ = insight_run(
        tmp_path, ROWS, spec(), [NO_TABLES, written(claim("total", "UK", "50", "UK: 50"))]
    )

    assert [r.label for r in result.tables[0].rows] == [
        "Netherlands",
        "UK",
        "France",
        "Australia",
        "Total",
    ]


def test_top_is_checked_against_the_full_table_so_a_hidden_bigger_group_cannot_be_overlooked(
    tmp_path: Path,
) -> None:
    # A 10 rows x 10, B 1 row x 5000, C 4 rows x 1: the 5 hidden rows keep A shown, but B is bigger.
    rows = ", ".join([many("A", 10, 10), many("B", 1, 5000), many("C", 4, 1)])
    top = claim("top", "A", "100", "A bought the most: 100")

    result, _ = insight_run(tmp_path, rows, spec(), [NO_TABLES, written(top)])

    [checked] = result.checked
    assert not checked.kept
    assert "is not first" in checked.found


def test_a_histogram_is_hidden_from_qwen_but_still_in_the_result(tmp_path: Path) -> None:
    chart = spec(type="histogram", by="", total="count")
    result, send = insight_run(
        tmp_path, ROWS, chart, [NO_TABLES, written(claim("total", "0 to 5", "1", "x"))]
    )

    text = send.calls[0][1]["content"]
    assert "T1 (chart, histogram)" in text and "(hidden from you)" in text
    assert (
        "to"
        not in text.split("(hidden from you)")[0]
        .splitlines()[-1]
        .split(":")[-1]
        .split("rows by")[0]
    )
    assert len(result.tables[0].rows) == 20
    assert not result.checked[0].kept
