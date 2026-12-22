"""A click or a reconnect makes Streamlit stop the running script between two steps. The next run
must go on from the graph's saved state: no hang, and no step (no paid call) done twice."""

from pathlib import Path

import pytest
from langgraph.types import Command
from streamlit.testing.v1 import AppTest

from eda_agent.approval import approve_all
from eda_agent.config import Config
from eda_agent.graph import build_graph
from eda_agent.replay import replay_sender
from eda_agent.schemas import Pending

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
SAMPLE = ROOT / "samples" / "online_retail_5k.csv"


@pytest.mark.parametrize("stop_after", ["approve", "chart", "totals", "insight", "report"])
def test_a_run_stopped_between_two_steps_is_finished_by_the_next_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop_after: str
) -> None:
    monkeypatch.chdir(tmp_path)
    replay = replay_sender(ROOT / "tests" / "replies" / "sample")
    calls: list[str] = []

    def send(messages: list[dict], name: str, schema: dict):
        calls.append(name)
        return replay(messages, name, schema)

    config = Config(api_key="replay", base_url="replay", model="replay")
    graph = build_graph(config, send)
    run_dir = Path("runs") / "stopped"
    run_dir.mkdir(parents=True)
    run = {"configurable": {"thread_id": run_dir.name}}
    graph.invoke({"csv_path": SAMPLE, "run_dir": run_dir, "question": None}, run)
    paused = graph.get_state(run).tasks[0].interrupts[0].value
    answers = approve_all([Pending.model_validate(p) for p in paused])
    resume = Command(resume=[a.model_dump() for a in answers])
    for chunk in graph.stream(resume, run, stream_mode="updates", durability="sync"):
        if stop_after in chunk:
            break  # what Streamlit does to the script: the generator is left where it is

    at = AppTest.from_file(APP, default_timeout=120)
    state = {"phase": "running", "seen": [], "graph": graph, "run_dir": run_dir}
    for key, value in {**state, "config": config, "send": send}.items():
        at.session_state[key] = value
    at.run()

    assert not at.exception
    assert any("Done." in t.value for t in at.text)
    assert (run_dir / "report.html").is_file()
    assert sorted(calls) == ["chart", "insight_ask", "insight_write", "inspector", "planner"]


def test_a_crashed_step_ends_the_run_and_is_not_retried_on_the_next_click(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    calls: list[str] = []

    def send(messages: list[dict], name: str, schema: dict):
        calls.append(name)
        raise OSError("cell value SECRET")  # not an LLMError: the app did not expect it

    config = Config(api_key="replay", base_url="replay", model="replay")
    graph = build_graph(config, send)
    run_dir = Path("runs") / "crashed"
    run_dir.mkdir(parents=True)
    run = {"configurable": {"thread_id": run_dir.name}}
    for chunk in graph.stream(
        {"csv_path": SAMPLE, "run_dir": run_dir, "question": None}, run, durability="sync"
    ):
        if "rules" in chunk:
            break  # stopped just before the first Qwen step

    at = AppTest.from_file(APP, default_timeout=120)
    state = {"phase": "running", "seen": [], "graph": graph, "run_dir": run_dir}
    for key, value in {**state, "config": config, "send": send}.items():
        at.session_state[key] = value
    at.run()
    at.run()  # any later click

    assert not at.exception
    assert [e.value for e in at.error] == ["The run stopped."]
    assert [c.value for c in at.code] == ["OSError"]  # the kind only: its text can quote a cell
    assert calls == ["inspector"]
