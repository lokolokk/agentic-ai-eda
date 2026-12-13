"""Live: calls the real Qwen API (paid). Run by hand: uv run --env-file .env pytest -m live.

Records Qwen's replies for the tiny file and the sample into tests/replies/recorded/, with a
fingerprint each, so the default tests can replay them for free. Re-run it when a prompt, the
profile or a reply schema changes: replay says "saved reply is stale" until you do.
"""

import shutil
from pathlib import Path

import pytest

from eda_agent.approval import approve_all
from eda_agent.config import load_config
from eda_agent.graph import run_pipeline
from eda_agent.llm import qwen_sender
from eda_agent.replay import recording_sender

pytestmark = pytest.mark.live

ROOT = Path(__file__).parent
RECORDED = ROOT / "replies" / "recorded"
FILES = {
    "tiny": ROOT / "fixtures" / "tiny.csv",
    "sample": ROOT.parent / "samples" / "online_retail_5k.csv",
}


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
        send=recording_sender(qwen_sender(config), fresh),
    )

    assert (fresh / "inspector.1.json").is_file() and (fresh / "planner.1.json").is_file()
    shutil.rmtree(RECORDED / name, ignore_errors=True)
    shutil.copytree(fresh, RECORDED / name)
