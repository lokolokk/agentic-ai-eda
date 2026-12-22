"""Draw look (T14): the chart fixes the user asked for. Plan rule 13: they change how a chart is
drawn, never the spec, measure_name or what Qwen sees. Expected values are hand counts."""

import plotly.graph_objects as go
import pytest

from eda_agent.schemas import ChartSpec, TotalsRow, TotalsTable
from eda_agent.stages.draw import COLOR, draw, figure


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


def table(s: ChartSpec, *rows: tuple[str, float | None, str], name: str = "sum of Quantity"):
    return TotalsTable(
        spec=s, measure_name=name, rows=[TotalsRow(label=a, value=b, kind=c) for a, b, c in rows]
    )


def line_table(values: list[float]) -> tuple[ChartSpec, TotalsTable]:
    s = spec(type="line", by="InvoiceDate", time_step="day", title="Order lines per day")
    rows = [(f"2010-12-{i + 1:02d}", v, "group") for i, v in enumerate(values)]
    return s, table(s, *rows, name="count of rows")


def test_the_figure_is_a_plotly_figure_and_the_report_div_draws_it() -> None:
    s = spec()
    t = table(s, ("France", 1234, "group"))
    assert isinstance(figure(s, t), go.Figure)
    html = draw(s, t)  # the report's div carries the figure's text, so both share one drawing
    assert "1,234" in html
    assert "tozero" in html
    assert "#1f5fbf" in html


def test_the_bar_colour_is_the_design_accent() -> None:
    s = spec()
    assert COLOR == "#1f5fbf"
    assert figure(s, table(s, ("A", 1, "group"))).data[0].marker.color == "#1f5fbf"


def test_value_axis_starts_at_zero() -> None:
    s = spec()
    assert figure(s, table(s, ("A", 1800, "group"))).layout.yaxis.rangemode == "tozero"
    s, t = line_table([1851, 2895])
    assert figure(s, t).layout.yaxis.rangemode == "tozero"


def test_a_log_axis_cannot_start_at_zero_so_it_is_left_alone() -> None:
    s = spec(type="line", by="InvoiceDate", time_step="day", log_scale=True)  # a bar is never log
    layout = figure(s, table(s, ("A", 10, "group"))).layout
    assert layout.yaxis.type == "log"
    assert layout.yaxis.rangemode is None


def test_bars_carry_their_values_with_thousands_commas() -> None:
    s = spec()
    t = table(s, ("UK", 42845, "group"), ("Norway", 3480.09, "group"), ("Spain", None, "group"))
    trace = figure(s, t).data[0]
    assert list(trace.text) == ["42,845", "3,480.09", ""]
    assert trace.textposition == "outside"
    assert trace.cliponaxis is False


def test_histogram_bins_carry_values_too() -> None:
    s = spec(type="histogram", by="", total="count", title="Rows by Quantity")
    t = table(s, ("0 to 1", 3, "bin"), ("1 to 2", 1200, "bin"), name="rows by Quantity")
    assert list(figure(s, t).data[0].text) == ["3", "1,200"]


def test_a_long_line_labels_only_first_last_and_highest() -> None:
    values = [5, 9, 3, 9, 4, 6, 2, 7, 8, 1]  # two points tie for the highest (index 1 and 3)
    s, t = line_table(values)
    text = list(figure(s, t).data[0].text)
    labelled = [i for i, x in enumerate(text) if x]
    assert labelled == [0, 1, 9]  # first, the first of the tied highest, last
    assert text[0] == "5" and text[1] == "9" and text[9] == "1"


def test_a_short_line_labels_every_point() -> None:
    s, t = line_table([1851, 2895])
    assert list(figure(s, t).data[0].text) == ["1,851", "2,895"]


def test_a_line_shows_text_with_its_markers() -> None:
    s, t = line_table([1, 2, 3])
    assert figure(s, t).data[0].mode == "lines+markers+text"


def test_value_axis_name_is_the_chart_titles_plain_words() -> None:
    cases = {
        "Units sold (Quantity) by Country": "Units sold",
        "Money spent (Quantity × UnitPrice) by Description": "Money spent",
        "Order lines per day": "Order lines",
        "Quantity by Country": "Quantity",
    }
    for title, expected in cases.items():
        s = spec(title=title)
        layout = figure(s, table(s, ("A", 1, "group"))).layout
        assert layout.yaxis.title.text == expected


def test_a_title_with_no_split_word_falls_back_to_the_measure_name() -> None:
    s = spec(title="Top countries")
    layout = figure(s, table(s, ("A", 1, "group"), name="sum of Quantity")).layout
    assert layout.yaxis.title.text == "sum of Quantity"


def test_a_title_that_starts_with_the_split_word_falls_back() -> None:
    s = spec(title="by Country")
    layout = figure(s, table(s, ("A", 1, "group"), name="sum of Quantity")).layout
    assert layout.yaxis.title.text == "sum of Quantity"


def test_display_names_are_escaped() -> None:
    s = spec(title="<b>x</b> by Country")
    assert figure(s, table(s, ("A", 1, "group"))).layout.yaxis.title.text == "&lt;b&gt;x&lt;/b&gt;"


def test_a_line_names_its_time_step_on_the_x_axis() -> None:
    s, t = line_table([1, 2])
    assert figure(s, t).layout.xaxis.title.text == "Day"
    s2 = spec(type="line", by="InvoiceDate", time_step="month", title="Orders per month")
    assert figure(s2, table(s2, ("2010-12", 1, "group"))).layout.xaxis.title.text == "Month"


def test_a_bar_names_its_column_on_the_x_axis() -> None:
    s = spec()
    assert figure(s, table(s, ("A", 1, "group"))).layout.xaxis.title.text == "Country"


def test_the_chart_is_tall_and_a_fixed_height() -> None:
    s = spec()
    layout = figure(s, table(s, ("A", 1, "group"))).layout
    assert layout.height == 420


def test_the_spec_and_measure_name_are_not_touched() -> None:
    s = spec()
    t = table(s, ("A", 1, "group"), name="sum of Quantity")
    figure(s, t)
    assert t.measure_name == "sum of Quantity"
    assert s.title == "Units sold (Quantity) by Country"


@pytest.mark.parametrize("n", [1, 2])
def test_one_or_two_points_do_not_crash(n: int) -> None:
    s, t = line_table([float(i + 1) for i in range(n)])
    assert len(figure(s, t).data[0].x) == n
