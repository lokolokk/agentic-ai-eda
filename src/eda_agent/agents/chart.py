"""Chart agent: Qwen orders 3 to 6 chart specs; code checks each one (ADR-0006, ADR-0015).

Qwen sees the cleaned profile, the question and the cleaning summary, never rows. A spec that
does not fit the real columns is retried with the error. Code computes the tables and draws.
"""

from pathlib import Path

from eda_agent.agents.summary import describe, shown_names, with_raw_names
from eda_agent.config import Config
from eda_agent.llm import Sender, ask, load_prompt
from eda_agent.schemas import ChartReply, ChartSpec, Profile
from eda_agent.stages.tables import check_spec

MIN_CHARTS, MAX_CHARTS = 3, 6


def order_charts(
    cleaned_profile: Profile,
    question: str | None,
    notes: list[str],
    *,
    config: Config,
    log_path: Path,
    send: Sender | None = None,
) -> list[ChartSpec]:
    """`notes` come from `cleaning_notes`. Returns specs that use the real column names."""
    raw = {shown: name for name, shown in shown_names(cleaned_profile).items()}
    reply = ask(
        load_prompt("chart_v1"),
        describe(cleaned_profile, [], question, notes=notes),
        ChartReply,
        config=config,
        log_path=log_path,
        check=lambda r: _check(r, cleaned_profile, raw),
        send=send,
    )
    return [with_raw_names(s, raw, cleaned_profile) for s in reply.charts]


def _check(reply: ChartReply, profile: Profile, raw: dict[str, str]) -> None:
    if not MIN_CHARTS <= len(reply.charts) <= MAX_CHARTS:
        raise ValueError(f"give {MIN_CHARTS} to {MAX_CHARTS} charts, not {len(reply.charts)}")
    problems = []
    for number, spec in enumerate(reply.charts, start=1):
        if spec.type == "table":
            problems.append(
                f"chart {number}: type table is not a chart; use bar, line or histogram"
            )
        elif problem := check_spec(with_raw_names(spec, raw, profile), profile):
            problems.append(f"chart {number}: {problem}")
    if problems:
        raise ValueError("\n".join(f"- {p}" for p in problems))


def chart(profile: Profile) -> list[ChartSpec]:
    """Stub until the graph is wired (T6), which replaces it with `order_charts`."""
    return []
