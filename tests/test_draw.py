"""Draw: a totals table becomes a Plotly HTML div. All text is escaped before the figure is built,
because the div goes into the report unescaped (plan rule 11)."""

import json
import re

import pytest

from eda_agent.schemas import ChartSpec, TotalsRow, TotalsTable
from eda_agent.stages.draw import draw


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


def table(s: ChartSpec, *rows: tuple[str, float | None, str], name: str = "sum of Quantity"):
    return TotalsTable(
        spec=s, measure_name=name, rows=[TotalsRow(label=a, value=b, kind=c) for a, b, c in rows]
    )


def figure_data(html: str) -> dict:
    """The JSON plotly puts in the div: Plotly.newPlot(id, data, layout, config)."""
    match = re.search(r"Plotly\.newPlot\(\s*\"[^\"]+\",\s*(\[.*?\]),\s*(\{.*?\}),\s*\{", html, re.S)
    assert match
    return {"data": json.loads(match.group(1)), "layout": json.loads(match.group(2))}


BAR = table(
    spec(),
    ("France", 110, "group"),
    ("Others", 50, "others"),
    ("(missing)", 5, "missing"),
    ("Total", 165, "total"),
)


def test_bar_shows_groups_and_missing_but_not_others_or_total() -> None:
    html = draw(BAR.spec, BAR)
    fig = figure_data(html)
    trace = fig["data"][0]
    assert trace["type"] == "bar"
    assert trace["x"] == ["France", "(missing)"]
    assert trace["y"] == [110, 5]
    assert fig["layout"]["title"]["text"] == "Quantity by Country"
    assert fig["layout"]["yaxis"]["title"]["text"] == "Quantity"


def test_the_div_does_not_carry_plotly_js_and_has_no_currency_sign() -> None:
    html = draw(BAR.spec, BAR)
    assert "plotly.min.js" not in html
    assert len(html) < 20_000
    assert not re.search(r"[$€£¥]", html)


def test_line_draws_points_in_order() -> None:
    s = spec(type="line", by="InvoiceDate", time_step="month", title="Quantity per month")
    t = table(s, ("2010-12", 2, "group"), ("2011-03", 5, "group"))
    trace = figure_data(draw(s, t))["data"][0]
    assert trace["type"] == "scatter"
    assert trace["x"] == ["2010-12", "2011-03"]
    assert trace["y"] == [2, 5]


def test_histogram_draws_bins() -> None:
    s = spec(type="histogram", by="", total="count", title="Rows by Quantity")
    t = table(s, ("0 to 1", 3, "bin"), ("1 to 2", 4, "bin"), name="rows by Quantity")
    trace = figure_data(draw(s, t))["data"][0]
    assert trace["type"] == "bar"
    assert trace["y"] == [3, 4]


def test_log_scale_sets_a_log_axis() -> None:
    s = spec(type="line", by="InvoiceDate", time_step="day", log_scale=True)  # a bar is never log
    assert figure_data(draw(s, table(s, ("A", 1, "group"))))["layout"]["yaxis"]["type"] == "log"


def test_a_table_spec_is_not_drawn() -> None:
    s = spec(type="table")
    with pytest.raises(ValueError, match="table"):
        draw(s, table(s, ("A", 1, "group")))


def test_a_missing_value_is_a_gap() -> None:
    s = spec()
    trace = figure_data(draw(s, table(s, ("A", None, "group"))))["data"][0]
    assert trace["y"] == [None]


def test_hostile_text_comes_out_as_text() -> None:
    evil = "</script><script>x"
    s = spec(by=evil, title='<b>bold</b> <a href="javascript:x">click</a>')
    t = table(s, (evil, 1, "group"), ('<a href="javascript:x">', 2, "group"), name=f"sum of {evil}")
    html = draw(s, t)
    assert html.count("<script") == 1  # plotly's own
    assert html.count("</script>") == 1
    assert "</script><script>x" not in html
    assert "<b>" not in html
    assert "<a " not in html
    # what the figure holds is the escaped text, which plotly shows as the characters
    fig = figure_data(html)
    assert fig["data"][0]["x"][0] == "&lt;/script&gt;&lt;script&gt;x"
    assert fig["layout"]["title"]["text"].startswith("&lt;b&gt;bold&lt;/b&gt;")
    assert '&lt;a href="javascript:x"&gt;' in fig["data"][0]["x"][1]  # quotes stay quotes


def test_others_gets_no_bar_however_big_it_is() -> None:
    s = spec(by="Diagnosis", measure="", total="count", title="Patients by Diagnosis")
    rows = table(
        s,
        ("Flu", 30, "group"),
        ("Asthma", 18, "group"),
        ("Others", 900, "others"),
        ("Total", 948, "total"),
    )
    trace = figure_data(draw(s, rows))["data"][0]
    assert trace["x"] == ["Flu", "Asthma"]
    assert trace["y"] == [30, 18]
