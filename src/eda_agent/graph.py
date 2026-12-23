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
from eda_agent.approval import check_answers
from eda_agent.config import Config
from eda_agent.llm import CallLimit, Sender, qwen_sender
from eda_agent.schemas import Decision, Pending
from eda_agent.steps import ChatState, PipelineState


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


def build_chat_graph(config: Config, send: Sender | None = None) -> CompiledStateGraph:
    """One chat message is one run: router, then one tool, then the end (ADR-0016).

    The conditional edge maps the router's pick to a node name, and the tool nodes have plain
    edges to END; a node may not mix the two kinds
    (https://docs.langchain.com/oss/python/langgraph/graph-api#edges). The memory is the
    checkpointer's: a thread keeps the keys a new input does not mention
    (https://docs.langchain.com/oss/python/langgraph/checkpointers#threads).

    Build one graph for each chat and never share it between browser sessions (not through
    `st.cache_resource`): the call count and the saved state both live in the graph, so a shared
    graph would let one chat's message reset another's count (tests/test_chat_two.py).
    """
    counted = CallLimit(send or qwen_sender(config))

    def redo_ask(state: ChatState) -> dict:
        """Only pauses (ADR-0004): no Qwen call and no file may come above `interrupt`, because the
        node runs again from its first line when it resumes."""
        answer = interrupt(state["redo"].ask.model_dump(mode="json"))
        redo = state["redo"]
        if not isinstance(answer, list):  # the terminal's y/n
            return {"redo": redo.model_copy(update={"yes": answer is True})}
        answers = [Decision.model_validate(a) for a in answer]  # the app's cards
        check_answers([*redo.ask.pending, *redo.ask.keep], answers)
        redo = redo.model_copy(update={"answers": answers})
        return {"redo": redo.model_copy(update={"yes": not steps.redo_changes_nothing(redo)})}

    def router(state: ChatState) -> dict:
        counted.reset()  # every message starts here: each gets the full MAX_CALLS
        return steps.route_step(state, config=config, send=counted)

    # Node names may not share a name with a state key, hence "router" and the *_tool names.
    builder = StateGraph(ChatState)
    builder.add_node("router", router)
    builder.add_node("chart_tool", lambda s: steps.chart_tool_step(s, config=config, send=counted))
    builder.add_node("sql_tool", lambda s: steps.sql_tool_step(s, config=config, send=counted))
    builder.add_node("cant_do_tool", steps.cant_do_step)
    # Re-clean: plan, then the pause (a node of its own: ADR-0004), then the work.
    builder.add_node(
        "reclean_plan", lambda s: steps.reclean_plan_step(s, config=config, send=counted)
    )
    builder.add_node("redo_ask", redo_ask)
    builder.add_node(
        "reclean_run", lambda s: steps.reclean_run_step(s, config=config, send=counted)
    )
    builder.add_node("redo_skip", steps.redo_skip_step)
    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        lambda s: s["picked"].tool,
        {
            "chart": "chart_tool",
            "cant_do": "cant_do_tool",
            "sql": "sql_tool",
            "reclean": "reclean_plan",
        },
    )
    # Only conditional edges leave these two; the others have plain edges to END.
    builder.add_conditional_edges(
        "reclean_plan",
        lambda s: "redo_skip" if s["redo"].ask.empty else "redo_ask",
        {"redo_skip": "redo_skip", "redo_ask": "redo_ask"},
    )
    builder.add_conditional_edges(
        "redo_ask",
        lambda s: "reclean_run" if s["redo"].yes else "redo_skip",
        {"reclean_run": "reclean_run", "redo_skip": "redo_skip"},
    )
    for tool in ("chart_tool", "sql_tool", "cant_do_tool", "reclean_run", "redo_skip"):
        builder.add_edge(tool, END)
    serde = JsonPlusSerializer(allowed_msgpack_modules=_saved_types())
    return builder.compile(checkpointer=InMemorySaver(serde=serde))


def chat_start(state: dict) -> dict:
    """The chat's starting state, from a finished pipeline run's state."""
    keys = ("run_dir", "question", "profile", "inspected", "plan", "decisions", "cleaning")
    start = {key: state[key] for key in (*keys, "cleaned_profile")}
    return start | {"cleaned": state["run_dir"] / "cleaned.parquet", "history": []}


def chat_message(
    graph: CompiledStateGraph, thread_id: str, message: str, *, start: dict | None = None
) -> dict:
    """Run one message and return the state. `start` goes with a chat's first message only.

    A thread keeps its last state, so what belongs to one message is cleared here: a Can't do
    must not show the chart of the message before. A Re-clean stops at "Redo?": the state comes
    back with `__interrupt__`, and `chat_resume` answers it.
    """
    fresh = {
        "message": message, "picked": None, "followup": None, "reply": "", "redo": None,
        "attempt": None,
    }  # fmt: skip
    return graph.invoke((start or {}) | fresh, {"configurable": {"thread_id": thread_id}})


def chat_resume(graph: CompiledStateGraph, thread_id: str, answer: bool | list[Decision]) -> dict:
    """Answer the "Redo?" pause of the message that stopped there, and return the state: y/n, or
    one decision for each card. Not a new message: nothing is cleared, and the call count goes on
    from before the pause."""
    if isinstance(answer, list):
        answer = [d.model_dump(mode="json") for d in answer]
    return graph.invoke(Command(resume=answer), {"configurable": {"thread_id": thread_id}})


def chat_state(graph: CompiledStateGraph, thread_id: str) -> dict:
    """The chat's latest state (what `add` reads). Empty before the first message."""
    return graph.get_state({"configurable": {"thread_id": thread_id}}).values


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
    state = run_pipeline_state(
        csv_path, run_dir, config=config, decide=decide, question=question, send=send
    )
    return state["report_path"]


def run_pipeline_state(
    csv_path: Path,
    run_dir: Path,
    *,
    config: Config,
    decide: Callable[[list[Pending]], list[Decision]],
    question: str | None = None,
    send: Sender | None = None,
) -> dict:
    """`run_pipeline`, but returns the finished state: a chat starts from it (`chat_start`)."""
    graph = build_graph(config, send)
    run = {"configurable": {"thread_id": run_dir.name}}  # the run folder name is unique
    state = graph.invoke({"csv_path": csv_path, "run_dir": run_dir, "question": question}, run)
    while "__interrupt__" in state:
        pending = [Pending.model_validate(p) for p in state["__interrupt__"][0].value]
        answers = [d.model_dump() for d in decide(pending)]
        state = graph.invoke(Command(resume=answers), run)
    return state
