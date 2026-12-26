"""Recorded replies: real Qwen answers, replayed for free (re-record with `pytest -m live`).

Which operations Qwen chose comes from the recording, which is input. The sizes are hand counts:
tiny has 6 rows, 1 repeated, and 4 CustomerID cells that are filled in; the sample has 5000 rows,
79 repeated, 962 Description cells with extra spaces, 5000 - 1205 = 3795 filled CustomerID cells and
12 cells with a zero UnitPrice (see samples/README.md).
"""

import shutil
from pathlib import Path

import pytest
from fakes import config

from eda_agent import cli
from eda_agent.approval import approve_all
from eda_agent.graph import run_pipeline
from eda_agent.llm import LLMError
from eda_agent.replay import replay_sender
from eda_agent.schemas import SavedPlan

ROOT = Path(__file__).parent
RECORDED = ROOT / "replies" / "recorded"
TINY = ROOT / "fixtures" / "tiny.csv"
SAMPLE = ROOT.parent / "samples" / "online_retail_5k.csv"

# (operation, column) -> (cells or rows, percent of all rows, who decided)
EXPECTED = {
    "tiny": {
        ("drop_duplicates", ""): (1, 16.67, "--yes"),
        ("parse_type", "CustomerID"): (4, 66.67, "auto"),
    },
    "sample": {
        ("trim_whitespace", "Description"): (962, 19.24, "auto"),
        ("drop_duplicates", ""): (79, 1.58, "--yes"),
        ("parse_type", "CustomerID"): (3795, 75.9, "auto"),
        ("empty_cells_where", "UnitPrice"): (12, 0.24, "--yes"),
    },
}


def run(name: str, csv: Path, run_dir: Path) -> SavedPlan:
    run_dir.mkdir()
    run_pipeline(
        csv, run_dir, config=config(), decide=approve_all, send=replay_sender(RECORDED / name)
    )
    return SavedPlan.model_validate_json((run_dir / "plan.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_every_recorded_reply_has_a_fingerprint(name: str) -> None:
    replies = sorted((RECORDED / name).glob("*.json"))

    assert replies  # nothing recorded yet would make this test vacuous
    assert all(r.with_suffix(".sha256").is_file() for r in replies)


@pytest.mark.parametrize(("name", "csv"), [("tiny", TINY), ("sample", SAMPLE)])
def test_recorded_replies_make_a_plan_with_the_hand_counted_sizes(
    name: str, csv: Path, tmp_path: Path
) -> None:
    saved = run(name, csv, tmp_path / "run")

    got = {
        (o.operation.op, o.operation.column): (o.impact.count, o.impact.pct, o.decision.source)
        for o in saved.operations
    }
    assert got == EXPECTED[name]
    assert all(o.decision.approved for o in saved.operations)


def test_a_changed_csv_makes_the_recording_stale(tmp_path: Path) -> None:
    longer = tmp_path / "tiny_plus_one.csv"
    longer.write_text(
        TINY.read_text(encoding="utf-8") + "536370,MUG,1,2010-12-03 08:00:00,2.5,99999\n",
        encoding="utf-8",
    )

    with pytest.raises(LLMError, match="saved reply is stale"):
        run("tiny", longer, tmp_path / "run")


def test_the_cli_replays_the_recorded_sample(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(RECORDED / "sample"))
    shutil.rmtree("runs", ignore_errors=True)

    assert cli.main([str(SAMPLE), "--yes"]) == 0

    assert "Report: runs/" in capsys.readouterr().out
