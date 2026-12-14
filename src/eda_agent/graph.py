"""LangGraph wiring only. The work lives in stages/ and agents/.

Config and the Qwen sender reach the nodes by closure, never through state: state is
checkpointed, and the key must not be stored with it (ADR-0004).
"""

import inspect
from collections.abc import Callable
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel

from eda_agent import schemas
from eda_agent.agents.chart import chart
from eda_agent.agents.insight import insight
from eda_agent.agents.inspector import inspect_profile
from eda_agent.agents.planner import plan_operations
from eda_agent.approval import check_answers, sort_operations
from eda_agent.config import Config
from eda_agent.llm import Sender, qwen_sender
from eda_agent.schemas import (
    ChartSpec,
    Claim,
    CleaningLog,
    CleaningPlan,
    Decision,
    Flag,
    Impact,
    InspectorResult,
    Pending,
    Profile,
    SavedPlan,
)
from eda_agent.stages.clean import clean
from eda_agent.stages.impact import measure
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import profile
from eda_agent.stages.report import report, write_plan
from eda_agent.stages.rules import flag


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
    claims: list[Claim]
    report_path: Path


def _saved_types() -> list[tuple[str, str]]:
    """Every model in schemas.py, so the checkpointer rebuilds real objects, not dicts."""
    return [
        (schemas.__name__, name)
        for name, cls in inspect.getmembers(schemas, inspect.isclass)
        if issubclass(cls, BaseModel) and cls.__module__ == schemas.__name__
    ]


def build_graph(config: Config, send: Sender | None = None) -> CompiledStateGraph:
    send = send or qwen_sender(config)

    def log(state: PipelineState) -> Path:
        return state["run_dir"] / "llm_log.jsonl"

    def approve(state: PipelineState) -> dict:
        """Only pauses (ADR-0004): no LLM call may sit above `interrupt`, it would run twice."""
        pending, auto = sort_operations(state["plan"], state["impacts"], state["inspected"])
        answers: list[Decision] = []
        if pending:
            raw = interrupt([p.model_dump(mode="json") for p in pending])
            answers = [Decision.model_validate(a) for a in raw]
            check_answers(pending, answers)
        by_id = {d.issue_id: d for d in [*auto, *answers]}
        return {"decisions": [by_id[op.issue_id] for op in state["plan"].operations]}

    def cleaner(state: PipelineState) -> dict:
        """Save plan.json, then clean from what was saved: that file is the contract."""
        run_dir = state["run_dir"]
        path = write_plan(
            run_dir, state["question"], state["plan"], state["impacts"], state["decisions"]
        )
        saved = SavedPlan.model_validate_json(path.read_text(encoding="utf-8"))
        log = clean(state["parquet_path"], saved, run_dir)
        return {
            "cleaning": log,
            "cleaned_profile": profile(run_dir / "cleaned.parquet", run_dir, "profile_clean.json"),
        }

    def report_step(state: PipelineState) -> dict:
        return {
            "report_path": report(
                state["profile"],
                state["run_dir"],
                question=state["question"],
                inspected=state["inspected"],
                plan=state["plan"],
                impacts=state["impacts"],
                decisions=state["decisions"],
                charts=state["charts"],
                claims=state["claims"],
                cleaning=state["cleaning"],
                cleaned_profile=state["cleaned_profile"],
            )
        }

    # A node may not share its name with a state key, hence "profiler" and "inspector".
    steps: dict[str, Callable[[PipelineState], dict]] = {
        "ingest": lambda s: {"parquet_path": ingest(s["csv_path"], s["run_dir"])},
        "profiler": lambda s: {"profile": profile(s["parquet_path"], s["run_dir"])},
        "rules": lambda s: {"flags": flag(s["profile"])},
        "inspector": lambda s: {
            "inspected": inspect_profile(
                s["profile"], s["flags"], s["question"], config=config, log_path=log(s), send=send
            )
        },
        "planner": lambda s: {
            "plan": plan_operations(
                s["profile"],
                s["flags"],
                s["inspected"],
                s["question"],
                config=config,
                log_path=log(s),
                send=send,
            )
        },
        "measure": lambda s: {"impacts": measure(s["parquet_path"], s["plan"])},
        "approve": approve,
        "cleaner": cleaner,
        "chart": lambda s: {"charts": chart(s["profile"])},
        "insight": lambda s: {"claims": insight(s["profile"])},
        "report": report_step,
    }
    builder = StateGraph(PipelineState)
    for name, step in steps.items():
        builder.add_node(name, step)
    order = [START, *steps, END]
    for before, after in zip(order, order[1:], strict=False):
        builder.add_edge(before, after)
    serde = JsonPlusSerializer(allowed_msgpack_modules=_saved_types())
    return builder.compile(checkpointer=InMemorySaver(serde=serde))


def run_pipeline(
    csv_path: Path,
    run_dir: Path,
    *,
    config: Config,
    decide: Callable[[list[Pending]], list[Decision]],
    question: str | None = None,
    send: Sender | None = None,
) -> Path:
    """Run every step on one CSV. `decide` answers the operations that wait for the user."""
    graph = build_graph(config, send)
    run = {"configurable": {"thread_id": run_dir.name}}  # the run folder name is unique
    state = graph.invoke({"csv_path": csv_path, "run_dir": run_dir, "question": question}, run)
    while "__interrupt__" in state:
        pending = [Pending.model_validate(p) for p in state["__interrupt__"][0].value]
        answers = [d.model_dump() for d in decide(pending)]
        state = graph.invoke(Command(resume=answers), run)
    return state["report_path"]
