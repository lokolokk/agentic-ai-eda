"""Graph: the steps run in order and the state holds paths and summaries only."""

from pathlib import Path

import pytest

from eda_agent.graph import build_graph, run_pipeline
from eda_agent.schemas import CleaningPlan
from eda_agent.stages.ingest import IngestError

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"


def test_run_pipeline_writes_the_three_files(tmp_path: Path) -> None:
    report_path = run_pipeline(TINY, tmp_path)

    assert report_path == tmp_path / "report.html"
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "data.parquet",
        "profile.json",
        "report.html",
    ]


def test_steps_run_in_order(tmp_path: Path) -> None:
    updates = build_graph().stream({"csv_path": TINY, "run_dir": tmp_path}, stream_mode="updates")

    assert [name for update in updates for name in update] == [
        "ingest",
        "profiler",
        "inspector",
        "planner",
        "chart",
        "insight",
        "report",
    ]


def test_state_holds_paths_and_summaries_only(tmp_path: Path) -> None:
    graph = build_graph()

    state = graph.invoke({"csv_path": TINY, "run_dir": tmp_path})

    assert graph.checkpointer is None
    assert state["parquet_path"] == tmp_path / "data.parquet"
    assert state["profile"].rows == 6
    assert state["issues"] == []
    assert state["plan"] == CleaningPlan()
    assert state["charts"] == []
    assert state["claims"] == []
    assert set(state) == {
        "csv_path",
        "run_dir",
        "parquet_path",
        "profile",
        "issues",
        "plan",
        "charts",
        "claims",
        "report_path",
    }


def test_a_bad_input_still_raises_ingest_error(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="file not found"):
        run_pipeline(tmp_path / "nope.csv", tmp_path)
