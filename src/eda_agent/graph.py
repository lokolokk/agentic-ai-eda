"""LangGraph wiring only. The steps live in steps.py; only the approval pause is here.

Config and the Qwen sender reach the nodes by closure, never through state: state is
checkpointed, and the key must not be stored with it (ADR-0004).
"""

import inspect
from collections.abc import Callable
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel

from eda_agent import schemas, steps
from eda_agent.config import Config
from eda_agent.llm import Sender, qwen_sender
from eda_agent.schemas import Decision, Pending
from eda_agent.steps import PipelineState


def _saved_types() -> list[tuple[str, str]]:
    """Every model in schemas.py, so the checkpointer rebuilds real objects, not dicts."""
    return [
        (schemas.__name__, name)
        for name, cls in inspect.getmembers(schemas, inspect.isclass)
        if issubclass(cls, BaseModel) and cls.__module__ == schemas.__name__
    ]


def build_graph(config: Config, send: Sender | None = None) -> CompiledStateGraph:
    send = send or qwen_sender(config)

    def approve(state: PipelineState) -> dict:
        """Only pauses (ADR-0004): no LLM call may sit above `interrupt`, it would run twice."""
        pending, auto = steps.sort_step(state)
        answers: list[Decision] = []
        if pending:
            raw = interrupt([p.model_dump(mode="json") for p in pending])
            answers = [Decision.model_validate(a) for a in raw]
        return steps.decisions_step(state, pending, auto, answers)

    def llm(s: PipelineState) -> dict:
        return {"out_dir": s["run_dir"], "config": config, "send": send}

    def cleaned(s: PipelineState) -> Path:
        return s["run_dir"] / "cleaned.parquet"

    # A node may not share its name with a state key, hence "profiler" and "inspector".
    nodes: dict[str, Callable[[PipelineState], dict]] = {
        "ingest": lambda s: steps.ingest_step(s, out_dir=s["run_dir"]),
        "profiler": lambda s: steps.profile_step(s, out_dir=s["run_dir"]),
        "rules": steps.rules_step,
        "inspector": lambda s: steps.inspector_step(s, **llm(s)),
        "planner": lambda s: steps.planner_step(s, **llm(s)),
        "measure": steps.measure_step,
        "approve": approve,
        "cleaner": lambda s: steps.cleaner_step(s, out_dir=s["run_dir"]),
        "chart": lambda s: steps.chart_step(s, **llm(s)),
        "totals": lambda s: steps.totals_step(s, cleaned=cleaned(s)),
        "insight": lambda s: steps.insight_step(s, cleaned=cleaned(s), **llm(s)),
        "report": lambda s: steps.report_step(s, out_dir=s["run_dir"]),
    }
    builder = StateGraph(PipelineState)
    for name, node in nodes.items():
        builder.add_node(name, node)
    order = [START, *nodes, END]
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
