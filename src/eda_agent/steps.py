"""The pipeline's steps as plain functions: state in, the keys to update out.

No LangGraph here, so the pipeline graph and the chat tools can both call them. Where a
step writes (`out_dir`) and which cleaned table it reads (`cleaned`) are arguments: a
follow-up or a re-clean attempt has its own folder. Config and the Qwen sender are
arguments too, never state: state is checkpointed, and the key must not be stored with it.
"""

from pathlib import Path
from typing import TypedDict

from eda_agent.agents.chart import order_charts
from eda_agent.agents.insight import write_insights
from eda_agent.agents.inspector import inspect_profile
from eda_agent.agents.planner import plan_operations
from eda_agent.agents.summary import cleaning_notes, unfixed
from eda_agent.approval import check_answers, sort_operations
from eda_agent.config import Config
from eda_agent.llm import Sender
from eda_agent.schemas import (
    ChartSpec,
    CleaningLog,
    CleaningPlan,
    Decision,
    Flag,
    Impact,
    InsightResult,
    InspectorResult,
    Pending,
    Profile,
    SavedInsights,
    SavedPlan,
    TotalsTable,
)
from eda_agent.stages.clean import clean
from eda_agent.stages.impact import measure
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import profile
from eda_agent.stages.report import report, save_insights, write_plan
from eda_agent.stages.rules import flag
from eda_agent.stages.tables import totals


class PipelineState(TypedDict):
    """Paths and small summaries only, never the rows (ADR-0004)."""

    csv_path: Path
    run_dir: Path
    question: str | None
    parquet_path: Path
    profile: Profile
    flags: list[Flag]
    inspected: InspectorResult
    plan: CleaningPlan
    impacts: list[Impact]
    decisions: list[Decision]
    cleaning: CleaningLog
    cleaned_profile: Profile
    charts: list[ChartSpec]
    tables: list[TotalsTable]  # one per chart, computed from the cleaned rows
    claims: InsightResult  # every table, the checked claims, and why a question went unanswered
    report_path: Path


def _log(out_dir: Path) -> Path:
    return out_dir / "llm_log.jsonl"


def _notes(state: PipelineState) -> list[str]:
    """What cleaning did, in code's words: the extra lines of both agents' data."""
    return cleaning_notes(
        state["profile"], state["inspected"], state["plan"], state["decisions"], state["cleaning"]
    )


def ingest_step(state: PipelineState, *, out_dir: Path) -> dict:
    return {"parquet_path": ingest(state["csv_path"], out_dir)}


def profile_step(state: PipelineState, *, out_dir: Path) -> dict:
    return {"profile": profile(state["parquet_path"], out_dir)}


def rules_step(state: PipelineState) -> dict:
    return {"flags": flag(state["profile"])}


def inspector_step(state: PipelineState, *, out_dir: Path, config: Config, send: Sender) -> dict:
    inspected = inspect_profile(
        state["profile"],
        state["flags"],
        state["question"],
        config=config,
        log_path=_log(out_dir),
        send=send,
    )
    return {"inspected": inspected}


def planner_step(state: PipelineState, *, out_dir: Path, config: Config, send: Sender) -> dict:
    plan = plan_operations(
        state["profile"],
        state["flags"],
        state["inspected"],
        state["question"],
        config=config,
        log_path=_log(out_dir),
        send=send,
    )
    return {"plan": plan}


def measure_step(state: PipelineState) -> dict:
    return {"impacts": measure(state["parquet_path"], state["plan"])}


def sort_step(state: PipelineState) -> tuple[list[Pending], list[Decision]]:
    """The operations that wait for the user, and the decisions code takes on its own."""
    return sort_operations(state["plan"], state["impacts"], state["inspected"])


def decisions_step(
    state: PipelineState, pending: list[Pending], auto: list[Decision], answers: list[Decision]
) -> dict:
    """One decision per operation, in plan order. Refuses answers that don't fit `pending`."""
    if pending:
        check_answers(pending, answers)
    by_id = {d.issue_id: d for d in [*auto, *answers]}
    return {"decisions": [by_id[op.issue_id] for op in state["plan"].operations]}


def cleaner_step(state: PipelineState, *, out_dir: Path) -> dict:
    """Save plan.json, then clean from what was saved: that file is the contract."""
    path = write_plan(
        out_dir, state["question"], state["plan"], state["impacts"], state["decisions"]
    )
    saved = SavedPlan.model_validate_json(path.read_text(encoding="utf-8"))
    log = clean(state["parquet_path"], saved, out_dir)
    return {
        "cleaning": log,
        "cleaned_profile": profile(out_dir / "cleaned.parquet", out_dir, "profile_clean.json"),
    }


def chart_step(state: PipelineState, *, out_dir: Path, config: Config, send: Sender) -> dict:
    charts = order_charts(
        state["cleaned_profile"],
        state["question"],
        _notes(state),
        config=config,
        log_path=_log(out_dir),
        send=send,
    )
    return {"charts": charts}


def totals_step(state: PipelineState, *, cleaned: Path) -> dict:
    return {"tables": [totals(cleaned, spec) for spec in state["charts"]]}


def insight_step(
    state: PipelineState, *, cleaned: Path, out_dir: Path, config: Config, send: Sender
) -> dict:
    """Qwen asks and writes; code computes every extra table and checks every claim."""
    result = write_insights(
        state["cleaned_profile"],
        state["question"],
        _notes(state),
        state["tables"],
        cleaned,
        config=config,
        log_path=_log(out_dir),
        send=send,
        unfixed=unfixed(
            state["plan"], state["decisions"], state["cleaning"], inspected=state["inspected"]
        ),
    )
    save_insights(out_dir, state["question"], len(state["tables"]), result)
    return {"claims": result}


def report_step(state: PipelineState, *, out_dir: Path) -> dict:
    """Show what insights.json holds: that file is the contract, as plan.json is."""
    saved = (out_dir / "insights.json").read_text(encoding="utf-8")
    return {
        "report_path": report(
            state["profile"],
            out_dir,
            question=state["question"],
            inspected=state["inspected"],
            plan=state["plan"],
            impacts=state["impacts"],
            decisions=state["decisions"],
            insights=SavedInsights.model_validate_json(saved),
            cleaning=state["cleaning"],
            cleaned_profile=state["cleaned_profile"],
        )
    }
