"""Log scale (Checkpoint C audit): a bar's length must mean its size, so bars are always drawn on
a straight axis from 0, whatever scale Qwen asked for. A line may use a log axis."""

from eda_agent.schemas import ChartSpec, TotalsRow, TotalsTable
from eda_agent.stages.draw import figure
from eda_agent.stages.worth import worth

NOTE = "Drawn on a straight axis from 0: bar lengths on a log scale would mislead."


def spec(**fields: object) -> ChartSpec:
    base = {
        "type": "bar", "by": "Country", "time_step": "", "measure": "Quantity", "times": "",
        "total": "sum", "top": 10, "filter_column": "", "operator": "", "value": "",
        "log_scale": True, "title": "Units sold by Country",
    }  # fmt: skip
    return ChartSpec.model_validate({**base, **fields})


def table(s: ChartSpec, values: list[float], kind: str = "group") -> TotalsTable:
    rows = [TotalsRow(label=f"G{i}", value=v, kind=kind) for i, v in enumerate(values)]
    return TotalsTable(spec=s, measure_name="sum of Quantity", rows=rows)


def test_a_bar_chart_is_linear_from_zero_even_if_log_was_asked() -> None:
    s = spec()
    layout = figure(s, table(s, [97879, 1919, 855])).layout
    assert layout.yaxis.type == "linear" and layout.yaxis.rangemode == "tozero"


def test_a_histogram_is_linear_from_zero_too() -> None:
    s = spec(type="histogram", by="", total="count", title="Rows by Quantity")
    layout = figure(s, table(s, [5, 4910], kind="bin")).layout
    assert layout.yaxis.type == "linear" and layout.yaxis.rangemode == "tozero"


def test_a_line_may_still_use_a_log_axis() -> None:
    s = spec(type="line", by="InvoiceDate", time_step="day", title="Sales per day")
    layout = figure(s, table(s, [10, 1000, 100000, 5, 7])).layout
    assert layout.yaxis.type == "log" and layout.yaxis.rangemode is None


def test_a_short_line_drawn_as_bars_is_linear_too() -> None:
    s = spec(type="line", by="InvoiceDate", time_step="day", title="Sales per day")
    t = table(s, [10, 1000])
    assert figure(s, t, "bar").layout.yaxis.type == "linear"


def test_the_override_is_said_in_a_code_checked_note() -> None:
    s = spec()
    assert worth(s, table(s, [97879, 1919])) == ("bar", NOTE)


def test_no_note_when_log_was_not_asked_or_the_chart_is_a_line() -> None:
    s = spec(log_scale=False)
    assert worth(s, table(s, [5, 3])) == ("bar", "")
    line = spec(type="line", by="InvoiceDate", time_step="day", title="Sales per day")
    assert worth(line, table(line, [1, 2, 3, 4, 5])) == ("line", "")
