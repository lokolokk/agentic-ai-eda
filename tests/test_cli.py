"""CLI: one command turns a CSV into a run folder, and failures are one readable line."""

import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from eda_agent import cli
from eda_agent.schemas import Profile

SAMPLE = Path(__file__).parents[1] / "samples" / "online_retail_5k.csv"
TINY = Path(__file__).parent / "fixtures" / "tiny.csv"


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def freeze_clock(monkeypatch: pytest.MonkeyPatch) -> Path:
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)
    return Path("runs") / "2026-12-07_143005"


def test_sample_runs_end_to_end(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run_dir = freeze_clock(monkeypatch)

    assert cli.main([str(SAMPLE)]) == 0

    assert capsys.readouterr().out == "Report: runs/2026-12-07_143005/report.html\n"
    assert sorted(p.name for p in run_dir.iterdir()) == [
        "data.parquet",
        "profile.json",
        "report.html",
    ]
    # Expected numbers come from samples/README.md.
    profile = Profile.model_validate_json((run_dir / "profile.json").read_text(encoding="utf-8"))
    nulls = {c.name: c.nulls for c in profile.columns}
    assert (profile.rows, profile.duplicate_rows) == (5000, 79)
    assert (nulls["CustomerID"], nulls["Description"]) == (1205, 12)


def test_bad_input_prints_one_line_and_leaves_no_run_folder(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["nope.csv"]) == 1

    assert capsys.readouterr().err == "Error: file not found: nope.csv\n"
    assert list(Path("runs").iterdir()) == []


def test_an_existing_run_folder_is_never_overwritten(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run_dir = freeze_clock(monkeypatch)
    run_dir.mkdir(parents=True)
    (run_dir / "report.html").write_text("old", encoding="utf-8")

    assert cli.main([str(TINY)]) == 1

    assert capsys.readouterr().err == ("Error: run folder already exists: runs/2026-12-07_143005\n")
    assert (run_dir / "report.html").read_text(encoding="utf-8") == "old"
    assert [p.name for p in run_dir.iterdir()] == ["report.html"]


def test_python_dash_m_works() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "eda_agent", "--help"], capture_output=True, text=True
    )

    assert result.returncode == 0
    assert "eda-agent" in result.stdout
