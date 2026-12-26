"""Checkpoint B (paid): one scripted chat on the sample, recorded for the free replay test.

Run by hand: uv run --env-file <env> pytest -m live tests/test_live_chat.py

The pipeline's first reply of each agent is replayed from tests/replies/recorded/sample (free, and
it stops with "stale" if a prompt changed since). Everything else is saved with its fingerprint
into tests/replies/recorded/sample_chat/: the router's picks, the chat's insight writes, and a
re-clean's inspector, planner, chart and insight calls. A reply already saved there that still
fits what is asked is kept; only the rest is asked of real Qwen. The run folder is
kept in runs/checkpoint_b/ (not committed) so the files can be read by hand.
"""

import json
import shutil
from pathlib import Path

import pytest

from eda_agent.approval import approve_all
from eda_agent.config import load_config
from eda_agent.graph import (
    build_chat_graph,
    chat_message,
    chat_resume,
    chat_start,
    run_pipeline_state,
)
from eda_agent.llm import Answer, Sender, qwen_sender
from eda_agent.replay import fingerprint, replay_sender

pytestmark = pytest.mark.live

ROOT = Path(__file__).parent
RECORDED = ROOT / "replies" / "recorded"
SAMPLE = ROOT.parent / "samples" / "online_retail_5k.csv"
KEPT = ("inspector", "planner", "chart", "insight_ask", "insight_write")
# What the user types, and the tool a good router should pick for it.
MESSAGES = (
    ("which countries buy the most?", "chart"),
    ("which customers bought on more than one invoice?", "sql"),
    ("which customers will leave?", "reclean"),
)


def pipeline_then_record(real: Sender, old: Path, chat: Path, fresh: Path) -> Sender:
    """Each agent's first call replays the saved pipeline reply. A later call gets the reply saved
    for it in `chat` if the fingerprint is the same, else Qwen is asked. All are saved in `fresh`
    under their own numbers (the numbers count per agent across the whole run)."""
    replay = replay_sender(old)
    used: dict[str, int] = {}
    fresh.mkdir(parents=True, exist_ok=True)

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        used[name] = used.get(name, 0) + 1
        number = used[name]
        if number == 1 and name in KEPT:
            answer = replay(messages, name, schema)  # raises "stale" if a prompt changed
        else:
            saved = chat / f"{name}.{number}.json"
            mark = saved.with_suffix(".sha256")
            asked = fingerprint(messages, schema)
            if mark.is_file() and mark.read_text(encoding="utf-8").strip() == asked:
                answer = Answer(saved.read_text(encoding="utf-8"), None, None, "stop")
            else:
                answer = real(messages, name, schema)
        path = fresh / f"{name}.{number}.json"
        path.write_text(answer.text or "", encoding="utf-8")
        path.with_suffix(".sha256").write_text(fingerprint(messages, schema), encoding="utf-8")
        return answer

    return send


def test_record_one_chat_on_the_sample(tmp_path: Path) -> None:
    config = load_config()
    fresh = tmp_path / "replies"  # the old recording is replaced only if the run succeeds
    run_dir = Path("runs") / "checkpoint_b"
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True)
    send = pipeline_then_record(
        qwen_sender(config), RECORDED / "sample", RECORDED / "sample_chat", fresh
    )

    state = run_pipeline_state(SAMPLE, run_dir, config=config, decide=approve_all, send=send)
    graph = build_chat_graph(config, send)
    start: dict | None = chat_start(state)
    summary = []
    for message, _ in MESSAGES:
        result = chat_message(graph, "checkpoint_b", message, start=start)
        start = None
        asked = None
        while "__interrupt__" in result:
            asked = result["__interrupt__"][0].value
            result = chat_resume(graph, "checkpoint_b", True)
        folder = result["followup"] or result["attempt"]
        summary.append(
            {
                "typed": message,
                "tool": result["history"][-1].tool,
                "reply": result["reply"],
                "folder": folder.as_posix() if folder else None,
                "redo_asked": asked,
            }
        )
    (run_dir / "checkpoint_b.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    shutil.rmtree(run_dir / "replies", ignore_errors=True)
    shutil.copytree(fresh, run_dir / "replies")  # kept whatever happens: the calls were paid for
    assert [s["tool"] for s in summary] == [tool for _, tool in MESSAGES]
    shutil.rmtree(RECORDED / "sample_chat", ignore_errors=True)
    shutil.copytree(fresh, RECORDED / "sample_chat")
