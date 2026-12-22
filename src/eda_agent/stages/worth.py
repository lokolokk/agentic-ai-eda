"""Worth showing (ADR-0018): does this chart say enough for its form? Plain code, no LLM.

It reads the full totals table (not Qwen's masked copy) and changes only how the chart is drawn:
the spec Qwen picked, its title, `measure_name` and the claim check stay as they are, and the note
is made at draw time, never saved. Total and Others are not groups. (missing) is a drawn point on a
line, but not a group.
"""

import re

from eda_agent.schemas import ChartSpec, TotalsRow, TotalsTable

MIN_POINTS = 5  # a line over time needs this many points to show a trend
TREND = "It can't show a trend."
LOG_NOTE = "Drawn on a straight axis from 0: bar lengths on a log scale would mislead."


def measure_words(spec: ChartSpec, measure_name: str) -> str:
    """The value axis name for display: the chart title up to ' by ' or ' per ', without a
    trailing '(...)'. 'Units sold (Quantity) by Country' -> 'Units sold'. No such cut: the
    measure name. Display only: the spec and measure_name stay as they are."""
    cut = re.split(r"\s(?:by|per)\s", spec.title, maxsplit=1, flags=re.IGNORECASE)
    words = re.sub(r"\s*\([^)]*\)\s*$", "", cut[0]).strip() if len(cut) == 2 else ""
    return words or measure_name


def number(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def drawn(table: TotalsTable) -> list[TotalsRow]:
    """The rows a chart draws: Total and Others never are."""
    return [row for row in table.rows if row.kind not in ("total", "others")]


def worth(spec: ChartSpec, table: TotalsTable) -> tuple[str, str]:
    """(form, note). form is 'line', 'bar', 'text' (one line of words, no chart) or 'table'.
    The note is '' when the chart is fine as it is."""
    if spec.type == "table":
        return "table", ""
    if spec.type != "line":
        form = "bar"
        if spec.type == "bar" and _one_group(table):
            only = next(row for row in table.rows if row.kind == "group")
            what = spec.time_step or spec.by
            value = number(only.value)
            words = measure_words(spec, table.measure_name)
            return "text", f"Only one {what} in the data: {only.label}. {words}: {value}."
        if spec.log_scale and spec.type in ("bar", "histogram"):
            return form, LOG_NOTE
        return form, ""
    points = len(drawn(table))
    if not points or points >= MIN_POINTS:
        return "line", ""
    step = spec.time_step
    if points == 1:
        return "bar", f"Only 1 {step} of data, so there is nothing to compare. {TREND}"
    return "bar", f"Only {points} {step}s of data, so this compares the {step}s. {TREND}"


def _one_group(table: TotalsTable) -> bool:
    """Exactly one real group and nothing else: no (missing) row and no Others row (Others means
    more groups exist). Hidden-from-Qwen groups are rows of the full table, so they count."""
    kinds = [row.kind for row in table.rows if row.kind != "total"]
    return kinds == ["group"]
