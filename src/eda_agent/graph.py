"""LangGraph wiring only. The work lives in stages/ and agents/."""

from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from eda_agent.agents.chart import chart
from eda_agent.agents.insight import insight
from eda_agent.agents.inspector import inspector
from eda_agent.agents.planner import planner
from eda_agent.schemas import ChartSpec, Claim, CleaningPlan, Issue, Profile
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import profile
from eda_agent.stages.report import report


class PipelineState(TypedDict):
    """Paths and small summaries only, never the rows (ADR-0004)."""

    csv_path: Path
    run_dir: Path
    parquet_path: Path
    profile: Profile
    issues: list[Issue]
    plan: CleaningPlan
    charts: list[ChartSpec]
    claims: list[Claim]
    report_path: Path


def build_graph() -> CompiledStateGraph:
    # A node may not share its name with a state key, hence "profiler".
    steps = {
        "ingest": lambda s: {"parquet_path": ingest(s["csv_path"], s["run_dir"])},
        "profiler": lambda s: {"profile": profile(s["parquet_path"], s["run_dir"])},
        "inspector": lambda s: {"issues": inspector(s["profile"])},
        "planner": lambda s: {"plan": planner(s["issues"])},
        "chart": lambda s: {"charts": chart(s["profile"])},
        "insight": lambda s: {"claims": insight(s["profile"])},
        "report": lambda s: {
            "report_path": report(
                s["profile"],
                s["run_dir"],
                issues=s["issues"],
                plan=s["plan"],
                charts=s["charts"],
                claims=s["claims"],
            )
        },
    }
    builder = StateGraph(PipelineState)
    for name, step in steps.items():
        builder.add_node(name, step)
    order = [START, *steps, END]
    for before, after in zip(order, order[1:], strict=False):
        builder.add_edge(before, after)
    return builder.compile()


def run_pipeline(csv_path: Path, run_dir: Path) -> Path:
    """Run every step on one CSV. Returns the report path."""
    return build_graph().invoke({"csv_path": csv_path, "run_dir": run_dir})["report_path"]
