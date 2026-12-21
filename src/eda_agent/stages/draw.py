"""Draw: turn a totals table into a Plotly HTML div. Trusted code, no LLM, no LLM-written code.

The div goes into the report unescaped, so every piece of text (column names, group labels, the
AI's title) is HTML-escaped before the figure is built. Plotly shows `&lt;` as the character `<`,
so the reader sees the text as typed. The div does not carry plotly.js: the report loads it once.
Total and Others are not drawn: each is a sum of many groups and would tower over the real ones
(the report says Others in words under the chart). (missing) is drawn.
"""

import re
from html import escape as _escape

import plotly.graph_objects as go
from plotly.offline import get_plotlyjs_version

from eda_agent.schemas import ChartSpec, TotalsTable

COLOR = "#1f5fbf"  # the design accent (docs/design.md)
INK = "#1b1f24"
MUTED = "#5b6470"
HEIGHT = 420
SHORT_LINE = 5  # a line with this many points or fewer labels every point
PLOTLY_JS = f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"


def escape(text: str) -> str:
    """< > & only: plotly decodes those three, and would show &quot; as typed."""
    return _escape(text, quote=False)


def _measure_words(spec: ChartSpec, measure_name: str) -> str:
    """The value axis name for display: the chart title up to ' by ' or ' per ', without a
    trailing '(...)'. 'Units sold (Quantity) by Country' -> 'Units sold'. No such cut: the
    measure name. Display only: the spec and measure_name stay as they are."""
    cut = re.split(r"\s(?:by|per)\s", spec.title, maxsplit=1, flags=re.IGNORECASE)
    words = re.sub(r"\s*\([^)]*\)\s*$", "", cut[0]).strip() if len(cut) == 2 else ""
    return words or measure_name


def _number(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def _line_labels(values: list[float | None]) -> list[str]:
    """Every point on a short line; on a long one only the first, the last and the highest."""
    if len(values) <= SHORT_LINE:
        return [_number(v) for v in values]
    present = [v for v in values if v is not None]
    top = values.index(max(present)) if present else -1
    keep = {0, len(values) - 1, top}
    return [_number(v) if i in keep else "" for i, v in enumerate(values)]


def figure(spec: ChartSpec, table: TotalsTable) -> go.Figure:
    """The figure for a bar, line or histogram spec. The report turns it into HTML (`draw`) and
    the app shows it as it is. A `table` spec is never drawn."""
    if spec.type == "table":
        raise ValueError("a table spec is not drawn")
    rows = [row for row in table.rows if row.kind not in ("total", "others")]
    labels = [escape(row.label) for row in rows]
    values = [row.value for row in rows]
    if spec.type == "line":
        trace = go.Scatter(
            x=labels,
            y=values,
            mode="lines+markers+text",
            line={"color": COLOR},
            text=_line_labels(values),
            textposition="top center",
        )
    else:
        trace = go.Bar(
            x=labels,
            y=values,
            marker={"color": COLOR},
            text=[_number(v) for v in values],
            textposition="outside",
            cliponaxis=False,
        )
    if spec.time_step:
        x_title = spec.time_step.capitalize()
    else:
        x_title = spec.measure if spec.type == "histogram" else spec.by
    log = spec.log_scale
    fig = go.Figure(trace)
    fig.update_layout(
        title={"text": escape(spec.title)},
        xaxis={"title": {"text": escape(x_title)}, "type": "category"},
        yaxis={
            "title": {"text": escape(_measure_words(spec, table.measure_name))},
            "type": "log" if log else "linear",
            # a log axis cannot start at 0
            **({} if log else {"rangemode": "tozero"}),
        },
        height=HEIGHT,
        margin={"l": 70, "r": 20, "t": 60, "b": 80},
        template="simple_white",
        font={"family": 'system-ui, -apple-system, "Segoe UI", sans-serif', "color": INK},
    )
    fig.update_xaxes(tickfont={"color": MUTED}, title_font={"color": MUTED})
    fig.update_yaxes(tickfont={"color": MUTED}, title_font={"color": MUTED})
    return fig


def draw(spec: ChartSpec, table: TotalsTable) -> str:
    """A Plotly div for the figure."""
    return figure(spec, table).to_html(full_html=False, include_plotlyjs=False)


def chart_page(spec: ChartSpec, table: TotalsTable) -> str:
    """One chart as a page of its own (a chat follow-up). plotly.js comes from the web."""
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<script src="{PLOTLY_JS}"></script></head>\n<body>{draw(spec, table)}</body></html>\n'
    )
