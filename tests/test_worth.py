"""Worth showing (ADR-0018): plain code decides, on the full totals table, whether a chart says
enough for its form. It changes only how a chart is drawn. Expected values are hand counts."""

import re
from pathlib import Path

import pytest

from eda_agent.schemas import ChartSpec, Profile, SavedInsights, TotalsRow, TotalsTable
from eda_agent.stages.draw import chart_page, draw, figure
from eda_agent.stages.ingest import ingest
from eda_agent.stages.report import _followup_view, _insights_view, report
from eda_agent.stages.tables import totals
from eda_agent.stages.worth import worth

FIXTURE = Path(__file__).parent / "fixtures" / "ten_days.csv"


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
        "title": "Units sold (Quantity) by Country",
    }
    return ChartSpec.model_validate({**base, **fields})


def table(s: ChartSpec, *rows: tuple, name: str = "sum of Quantity") -> TotalsTable:
    made = [
        TotalsRow(label=r[0], value=r[1], kind=r[2], n=r[3] if len(r) > 3 else 50) for r in rows
    ]
    return TotalsTable(spec=s, measure_name=name, rows=made)


def line(step: str, count: int, title: str = "Order lines per day") -> TotalsTable:
    s = spec(type="line", by="InvoiceDate", time_step=step, title=title, total="count", measure="")
    return table(s, *[(f"p{i}", i + 1, "group") for i in range(count)], name="count of rows")


SENTENCE_END = "It can't show a trend."


def test_two_days_become_bars_with_a_note() -> None:
    t = line("day", 2)
    assert worth(t.spec, t) == (
        "bar",
        "Only 2 days of data, so this compares the days. " + SENTENCE_END,
    )


def test_the_note_names_the_time_step() -> None:
    t = line("month", 3, "Orders per month")
    assert worth(t.spec, t) == (
        "bar",
        "Only 3 months of data, so this compares the months. " + SENTENCE_END,
    )


def test_one_point_says_there_is_nothing_to_compare() -> None:
    t = line("day", 1)
    assert worth(t.spec, t) == (
        "bar",
        "Only 1 day of data, so there is nothing to compare. " + SENTENCE_END,
    )


@pytest.mark.parametrize("count", [5, 10])
def test_five_or_more_points_stay_a_line(count: int) -> None:
    t = line("day", count)
    assert worth(t.spec, t) == ("line", "")


def test_four_points_are_still_too_few() -> None:
    t = line("week", 4, "Orders per week")
    form, note = worth(t.spec, t)
    assert form == "bar" and note.startswith("Only 4 weeks of data")


def test_a_missing_date_counts_as_a_drawn_point_and_total_and_others_do_not() -> None:
    s = spec(type="line", by="InvoiceDate", time_step="day", total="count", measure="")
    t = table(
        s,
        ("2011-03-01", 3, "group"),
        ("2011-03-02", 4, "group"),
        ("2011-03-03", 5, "group"),
        ("(missing)", 2, "missing"),
        ("Others", 9, "others"),
        ("Total", 23, "total"),
    )
    assert worth(s, t)[0] == "bar"  # 4 drawn points
    t5 = table(
        s,
        *[(f"2011-03-0{i}", 1, "group") for i in range(1, 5)],
        ("(missing)", 2, "missing"),
        ("Total", 6, "total"),
    )
    assert worth(s, t5) == ("line", "")  # 4 days plus (missing) are 5 drawn points


def test_one_group_becomes_a_line_of_text() -> None:
    s = spec()
    t = table(s, ("United Kingdom", 42845, "group"), ("Total", 42845, "total"))
    assert worth(s, t) == (
        "text",
        "Only one Country in the data: United Kingdom. Units sold: 42,845.",
    )


def test_one_group_with_missing_is_still_a_chart() -> None:
    s = spec()
    t = table(s, ("United Kingdom", 42845, "group"), ("(missing)", 5, "missing"))
    assert worth(s, t) == ("bar", "")


def test_one_group_shown_and_one_group_hidden_from_qwen_is_a_chart() -> None:
    s = spec()
    t = table(s, ("United Kingdom", 42845, "group", 900), ("Norway", 73, "group", 2))
    assert worth(s, t) == ("bar", "")


def test_one_group_with_others_is_a_chart() -> None:
    s = spec(top=1)
    t = table(s, ("United Kingdom", 42845, "group"), ("Others", 2867, "others"))
    assert worth(s, t) == ("bar", "")


def test_two_groups_are_a_chart() -> None:
    s = spec()
    t = table(s, ("A", 1, "group"), ("B", 2, "group"))
    assert worth(s, t) == ("bar", "")


def test_a_histogram_and_a_table_are_left_alone() -> None:
    h = spec(type="histogram", by="", total="count", title="Rows by Quantity")
    assert worth(h, table(h, ("0 to 1", 3, "bin"), name="rows by Quantity")) == ("bar", "")
    tb = spec(type="table")
    assert worth(tb, table(tb, ("A", 1, "group")))[1] == ""


def test_an_empty_table_is_left_alone() -> None:
    t = line("day", 0)
    assert worth(t.spec, t) == ("line", "")


def test_the_spec_and_measure_name_are_never_changed() -> None:
    t = line("day", 2)
    before = t.spec.model_dump(), t.measure_name
    worth(t.spec, t)
    figure(t.spec, t, "bar")
    assert (t.spec.model_dump(), t.measure_name) == before
    assert t.spec.type == "line"


def test_short_line_is_drawn_as_bars_with_values_and_the_time_step_name() -> None:
    t = line("day", 2)
    fig = figure(t.spec, t, "bar")
    assert fig.data[0].type == "bar"
    assert list(fig.data[0].text) == ["1", "2"]
    assert fig.layout.xaxis.title.text == "Day"
    assert fig.layout.yaxis.rangemode == "tozero"


def test_a_line_is_drawn_as_a_line_unless_worth_says_bars() -> None:
    t = line("day", 6)
    assert figure(t.spec, t, "line").data[0].type == "scatter"
    assert figure(t.spec, t).data[0].type == "scatter"
    assert draw(t.spec, t, "bar").count("plotly-graph-div") >= 1


# The 10-day fixture, counted by hand: day d has d order lines (55 in all), all United Kingdom,
# every line Quantity 2.


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return ingest(FIXTURE, tmp_path_factory.mktemp("ten"))


def test_ten_days_of_the_fixture_stay_a_line(data: Path) -> None:
    s = spec(type="line", by="InvoiceDate", time_step="day", total="count", measure="")
    t = totals(data, s)
    assert [r.value for r in t.rows if r.kind == "group"] == list(range(1, 11))
    assert worth(s, t) == ("line", "")


def test_two_days_of_the_fixture_become_bars(data: Path) -> None:
    s = spec(
        type="line", by="InvoiceDate", time_step="day", total="count", measure="",
        filter_column="InvoiceDate", operator="<", value="2011-03-03",
    )  # fmt: skip
    t = totals(data, s)
    assert [r.value for r in t.rows if r.kind == "group"] == [1, 2]
    assert worth(s, t)[0] == "bar"


def test_the_fixtures_one_country_becomes_text(data: Path) -> None:
    s = spec()  # sum of Quantity by Country: 55 lines times 2
    t = totals(data, s)
    assert worth(s, t) == (
        "text",
        "Only one Country in the data: United Kingdom. Units sold: 110.",
    )


# Report and chat page: the note sits under the chart, the anchor stays, nothing is stored.


def saved(*tables: TotalsTable, charts: int | None = None) -> SavedInsights:
    return SavedInsights(
        question=None, charts=len(tables) if charts is None else charts,
        tables=list(tables), claims=[], cannot_answer="",
    )  # fmt: skip


def test_the_report_shows_the_note_and_keeps_the_chart_anchor(tmp_path: Path) -> None:
    one = table(spec(), ("United Kingdom", 42845, "group"))
    two = line("day", 2)
    view = _insights_view(None, None, None, [], None, saved(one, two))
    first, second = view["charts"]
    assert first["div"] == "" and first["note"].startswith("Only one Country")
    assert second["div"] != "" and second["note"].startswith("Only 2 days of data")
    profile = Profile(rows=1, duplicate_rows=0, columns=[])
    html = report(profile, tmp_path, insights=saved(one, two)).read_text("utf-8")
    assert 'id="chart-1"' in html and 'id="chart-2"' in html
    assert "Code checked: Only one Country in the data" in html
    assert "Code checked: Only 2 days of data" in html
    assert "No rows to draw" not in html


def test_the_report_with_no_note_has_no_note_line() -> None:
    two = table(spec(), ("A", 1, "group"), ("B", 2, "group"))
    view = _insights_view(None, None, None, [], None, saved(two))
    assert view["charts"][0]["note"] == ""


def test_a_followup_shows_the_note(tmp_path: Path) -> None:
    folder = tmp_path / "1"
    folder.mkdir()
    (folder / "insights.json").write_text(saved(line("day", 2)).model_dump_json(), "utf-8")
    view = _followup_view(folder, tmp_path)
    assert view["div"] != "" and view["worth"].startswith("Only 2 days of data")


def test_the_chat_chart_page_carries_the_note_under_the_chart() -> None:
    t = line("day", 2)
    page = chart_page(t.spec, t)
    assert "Code checked: Only 2 days of data" in page
    assert page.count("plotly-graph-div") >= 1
    one = table(spec(), ("United Kingdom", 42845, "group"))
    text_page = chart_page(one.spec, one)
    assert "Code checked: Only one Country in the data" in text_page
    assert "plotly-graph-div" not in text_page


def test_hostile_labels_come_out_as_text_in_the_note() -> None:
    evil = "<script>x</script>"
    s = spec(by=evil, title="<b>y</b> by Country")
    t = table(s, (evil, 1, "group"))
    note = worth(s, t)[1]
    page = chart_page(s, t)
    assert "<script>x" not in page and "<b>" not in page
    assert "&lt;script&gt;x" in page
    assert evil in note  # the note is plain text; each place that shows it escapes it
    assert not re.search(r"<script>x", page)
