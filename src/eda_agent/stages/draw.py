"""Draw: turn a totals table into a Plotly HTML div. Trusted code, no LLM, no LLM-written code.

The div goes into the report unescaped, so every piece of text (column names, group labels, the
AI's title) is HTML-escaped before the figure is built. Plotly shows `&lt;` as the character `<`,
so the reader sees the text as typed. The div does not carry plotly.js: the report loads it once.
Total and Others are not drawn: each is a sum of many groups and would tower over the real ones
(the report says Others in words under the chart). (missing) is drawn.
"""

from html import escape as _escape

import plotly.graph_objects as go
from plotly.offline import get_plotlyjs_version

from eda_agent.schemas import ChartSpec, TotalsTable

COLOR = "#2f6fdf"
PLOTLY_JS = f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"


def escape(text: str) -> str:
    """< > & only: plotly decodes those three, and would show &quot; as typed."""
    return _escape(text, quote=False)


def draw(spec: ChartSpec, table: TotalsTable) -> str:
    """A Plotly div for a bar, line or histogram spec. A `table` spec is never drawn."""
    if spec.type == "table":
        raise ValueError("a table spec is not drawn")
    rows = [row for row in table.rows if row.kind not in ("total", "others")]
    labels = [escape(row.label) for row in rows]
    values = [row.value for row in rows]
    if spec.type == "line":
        trace = go.Scatter(x=labels, y=values, mode="lines+markers", line={"color": COLOR})
        x_title = spec.by
    else:
        trace = go.Bar(x=labels, y=values, marker={"color": COLOR})
        x_title = spec.measure if spec.type == "histogram" else spec.by
    figure = go.Figure(trace)
    figure.update_layout(
        title={"text": escape(spec.title)},
        xaxis={"title": {"text": escape(x_title)}, "type": "category"},
        yaxis={
            "title": {"text": escape(table.measure_name)},
            "type": "log" if spec.log_scale else "linear",
        },
        margin={"l": 60, "r": 20, "t": 60, "b": 80},
        template="simple_white",
    )
    return figure.to_html(full_html=False, include_plotlyjs=False)


def chart_page(spec: ChartSpec, table: TotalsTable) -> str:
    """One chart as a page of its own (a chat follow-up). plotly.js comes from the web."""
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<script src="{PLOTLY_JS}"></script></head>\n<body>{draw(spec, table)}</body></html>\n'
    )
