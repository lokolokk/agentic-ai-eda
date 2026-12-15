"""Live: calls the real Qwen API (paid). Run by hand: uv run --env-file .env pytest -m live.

Records Qwen's replies for the tiny file and the sample into tests/replies/recorded/, with a
fingerprint each, so the default tests can replay them for free. Re-run it when a prompt, the
profile or a reply schema changes: replay says "saved reply is stale" until you do.

An agent that already has a saved reply is not asked again (milestone 5 added the chart and
insight agents without paying for the inspector and planner twice). To re-record one, delete its
`<agent>.1.json` and `.sha256` from `tests/replies/recorded/<name>/`.
"""

import shutil
from pathlib import Path

import pytest

from eda_agent.approval import approve_all
from eda_agent.config import load_config
from eda_agent.graph import run_pipeline
from eda_agent.llm import Sender, qwen_sender
from eda_agent.replay import recording_sender, replay_sender

pytestmark = pytest.mark.live

ROOT = Path(__file__).parent
RECORDED = ROOT / "replies" / "recorded"
FILES = {
    "tiny": ROOT / "fixtures" / "tiny.csv",
    "sample": ROOT.parent / "samples" / "online_retail_5k.csv",
}


AGENTS = ("inspector", "planner", "chart", "insight_ask", "insight_write")


def keep_saved_replies(real: Sender, old: Path, fresh: Path) -> Sender:
    """Replay an agent's saved reply when there is one; ask Qwen (and record) for the rest."""
    kept = {a for a in AGENTS if (old / f"{a}.1.json").is_file()}
    replay, record = replay_sender(old), recording_sender(real, fresh)
    for agent in kept:
        for path in old.glob(f"{agent}.*"):
            fresh.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, fresh / path.name)  # the .json and the .sha256 fingerprint

    def send(messages: list[dict], name: str, schema: dict):
        return (replay if name in kept else record)(messages, name, schema)

    return send


@pytest.mark.parametrize("name", sorted(FILES))
def test_record_the_replies(name: str, tmp_path: Path) -> None:
    config = load_config()
    fresh = tmp_path / "replies"  # the old recording is replaced only if the run succeeds
    (tmp_path / "run").mkdir()

    run_pipeline(
        FILES[name],
        tmp_path / "run",
        config=config,
        decide=approve_all,
        send=keep_saved_replies(qwen_sender(config), RECORDED / name, fresh),
    )

    assert all((fresh / f"{agent}.1.json").is_file() for agent in AGENTS)
    shutil.rmtree(RECORDED / name, ignore_errors=True)
    shutil.copytree(fresh, RECORDED / name)
