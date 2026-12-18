"""Router agent: Qwen picks one tool for each chat message; code checks the pick (ADR-0016).

It sees the cleaned profile (hiding small groups, ADR-0009), what cleaning did, the user's first
question, the last MAX_HISTORY messages with the tool each got, and the new message. It never
sees rows, and never a number code found: not a table, not a dropped claim's `found` text.
"""

from pathlib import Path

from eda_agent.agents.summary import describe, shown_names, shown_profile, with_raw_names
from eda_agent.config import Config
from eda_agent.llm import Sender, ask, load_prompt
from eda_agent.schemas import ChartSpec, Profile, RouterReply, Turn
from eda_agent.shared import VALUE_MAX, clean
from eda_agent.stages.mask import mask_profile
from eda_agent.stages.tables import check_spec

MAX_HISTORY = 5
MESSAGE_MAX = 300  # longest typed message kept
DETAIL_MAX = 400  # longest line from Qwen or a query kept


def route(
    cleaned_profile: Profile,
    question: str | None,
    notes: list[str],
    history: list[Turn],
    message: str,
    *,
    config: Config,
    log_path: Path,
    send: Sender | None = None,
    failed: tuple[str, str] | None = None,
) -> RouterReply:
    """`notes` come from `cleaning_notes`; `history` is the earlier turns, oldest first. A chart
    pick comes back with the file's own column names. `failed` is a query that did not run and the
    line `run_sql` gave for it: the retry shows both (the line is safe: no cell value)."""
    raw = {shown: name for name, shown in shown_names(cleaned_profile).items()}
    named = shown_profile(cleaned_profile)
    earlier = [
        f"earlier <message>{clean(turn.typed, MESSAGE_MAX)}</message> → {turn.tool}: {turn.detail}"
        for turn in history[-MAX_HISTORY:]
    ]
    data = describe(mask_profile(cleaned_profile), [], question, notes=notes + earlier)
    data += f"\n<message>{clean(message, MESSAGE_MAX)}</message>"
    if failed:
        query, problem = failed
        data += (
            f"\n<sql_failed>your query <v>{clean(query, DETAIL_MAX)}</v> did not run: "
            f"{clean(problem, DETAIL_MAX)}</sql_failed>"
        )
    picked = ask(
        load_prompt("router_v1"),
        data,
        RouterReply,
        config=config,
        log_path=log_path,
        check=lambda r: _check(r, named),
        send=send,
    )
    if picked.chart:
        mapped = with_raw_names(picked.chart[0], raw, cleaned_profile)
        picked = picked.model_copy(update={"chart": [mapped]})
    return picked


def _check(reply: RouterReply, named: Profile) -> None:
    if reply.tool != "chart":
        return
    spec = reply.chart[0]
    if spec.type == "table":
        raise ValueError("chart: type table is not a chart; use bar, line or histogram")
    if problem := check_spec(spec, named):
        raise ValueError(f"chart: {problem}")


def remember(message: str, picked: RouterReply, cleaned_profile: Profile) -> Turn:
    """What to keep of a message for the next ones. `picked` has the file's own column names."""
    if picked.tool == "chart":
        detail = _chart_words(picked.chart[0], shown_names(cleaned_profile))
    elif picked.tool == "sql":
        detail = clean(picked.sql, DETAIL_MAX)
    else:
        detail = clean(picked.reason, DETAIL_MAX)
    return Turn(typed=clean(message, MESSAGE_MAX), tool=picked.tool, detail=detail)


def _chart_words(spec: ChartSpec, names: dict[str, str]) -> str:
    """The chart form as one line, in code's words. Names and values are marked as data."""

    def col(name: str) -> str:
        return f"<col>{names.get(name, clean(name, 60))}</col>"

    what = col(spec.measure) if spec.measure else "rows"
    if spec.times:
        what += f" × {col(spec.times)}"
    if spec.type == "histogram":
        words = f"rows by {what}"
    else:
        words = "count of rows" if spec.total == "count" else f"{spec.total} of {what}"
        step = f"{spec.time_step} of " if spec.time_step else ""
        words += f" by {step}{col(spec.by)}"
        if spec.type == "bar":
            words += f", top {spec.top}"
    if spec.filter_column:
        value = f"<v>{clean(spec.value, VALUE_MAX)}</v>"
        words += f", only where {col(spec.filter_column)} {spec.operator} {value}"
    return f"{spec.type}: {words}"
