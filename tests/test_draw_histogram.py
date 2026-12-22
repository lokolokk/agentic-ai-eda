"""Histogram look (Checkpoint C audit): the value axis counts rows, empty bins carry no label."""

from eda_agent.schemas import ChartSpec, TotalsRow, TotalsTable
from eda_agent.stages.draw import figure


def histogram(values: list[float], title: str = "Spread of Quantity per invoice line"):
    spec = ChartSpec.model_validate(
        {
            "type": "histogram", "by": "", "time_step": "", "measure": "Quantity", "times": "",
            "total": "count", "top": 0, "filter_column": "", "operator": "", "value": "",
            "log_scale": False, "title": title,
        }
    )  # fmt: skip
    rows = [TotalsRow(label=f"{i} to {i + 1}", value=v, kind="bin") for i, v in enumerate(values)]
    return spec, TotalsTable(spec=spec, measure_name="rows by Quantity", rows=rows)


def test_the_value_axis_of_a_histogram_counts_rows_whatever_the_title_says() -> None:
    spec, table = histogram([1, 4910, 2])
    assert figure(spec, table).layout.yaxis.title.text == "Rows"


def test_the_bottom_axis_still_names_the_measure() -> None:
    spec, table = histogram([1, 2])
    assert figure(spec, table).layout.xaxis.title.text == "Quantity"


def test_empty_bins_have_no_label_and_the_others_keep_theirs() -> None:
    spec, table = histogram([1, 0, 0, 4910, 0, 2])
    assert list(figure(spec, table).data[0].text) == ["1", "", "", "4,910", "", "2"]


def test_a_missing_bin_value_has_no_label() -> None:
    spec, table = histogram([3, 0])
    table.rows[1].value = None
    assert list(figure(spec, table).data[0].text) == ["3", ""]


def test_a_bar_chart_keeps_a_zero_label() -> None:
    spec, table = histogram([5])
    bar = spec.model_copy(update={"type": "bar", "by": "Country", "total": "sum"})
    rows = [TotalsRow(label="Spain", value=0, kind="group")]
    zero = TotalsTable(spec=bar, measure_name="sum of Quantity", rows=rows)
    assert list(figure(bar, zero).data[0].text) == ["0"]  # a real group worth zero says so
