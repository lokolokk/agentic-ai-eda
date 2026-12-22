"""Steps: every pipeline step is a plain function that runs with no graph."""

from pathlib import Path

from fakes import config

from eda_agent import steps
from eda_agent.approval import approve_all
from eda_agent.graph import run_pipeline
from eda_agent.replay import replay_sender
from eda_agent.schemas import SavedPlan

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"
REPLIES = Path(__file__).parent / "replies" / "tiny"
QUESTION = "which products sell?"


def _run_steps(run_dir: Path) -> dict:
    """Every step in order, merging what each returns, as the graph does."""
    cfg, send = config(), replay_sender(REPLIES)
    llm = {"out_dir": run_dir, "config": cfg, "send": send}
    cleaned = run_dir / "cleaned.parquet"
    state = {"csv_path": TINY, "run_dir": run_dir, "question": QUESTION}

    state |= steps.ingest_step(state, out_dir=run_dir)
    state |= steps.profile_step(state, out_dir=run_dir)
    state |= steps.rules_step(state)
    state |= steps.inspector_step(state, **llm)
    state |= steps.planner_step(state, **llm)
    state |= steps.measure_step(state)
    pending, auto = steps.sort_step(state)
    state |= steps.decisions_step(state, pending, auto, approve_all(pending))
    state |= steps.cleaner_step(state, out_dir=run_dir)
    state |= steps.chart_step(state, **llm)
    state |= steps.totals_step(state, cleaned=cleaned)
    state |= steps.insight_step(state, cleaned=cleaned, **llm)
    state |= steps.report_step(state, out_dir=run_dir)
    return state


def test_the_steps_without_a_graph_match_a_graph_run(tmp_path: Path) -> None:
    by_graph, by_hand = tmp_path / "graph", tmp_path / "steps"
    by_graph.mkdir()
    by_hand.mkdir()

    run_pipeline(
        TINY,
        by_graph,
        config=config(),
        decide=approve_all,
        question=QUESTION,
        send=replay_sender(REPLIES),
    )
    state = _run_steps(by_hand)

    for name in ("plan.json", "insights.json"):
        assert (by_hand / name).read_bytes() == (by_graph / name).read_bytes(), name
    assert state["report_path"] == by_hand / "report.html"
    # By hand on tiny.csv: I1 drops the one duplicate of 6 rows, F3 stays dismissed.
    saved = SavedPlan.model_validate_json((by_hand / "plan.json").read_text(encoding="utf-8"))
    assert [(p.operation.issue_id, p.decision.approved) for p in saved.operations] == [
        ("I1", True),
        ("F3", False),
    ]
    assert state["cleaned_profile"].rows == 5


def test_a_follow_up_folder_gets_the_outputs_and_the_run_stays_untouched(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    state = _run_steps(run_dir)
    before = {p.name: p.read_bytes() for p in run_dir.iterdir()}
    out = run_dir / "followups" / "1"
    out.mkdir(parents=True)

    llm = {"out_dir": out, "config": config(), "send": replay_sender(REPLIES)}
    cleaned = run_dir / "cleaned.parquet"
    state |= steps.chart_step(state, **llm)
    state |= steps.totals_step(state, cleaned=cleaned)
    state |= steps.insight_step(state, cleaned=cleaned, **llm)
    state |= steps.report_step(state, out_dir=out)

    assert sorted(p.name for p in out.iterdir()) == [
        "insights.json",
        "llm_log.jsonl",
        "report.html",
    ]
    assert {p.name: p.read_bytes() for p in run_dir.iterdir() if p.is_file()} == before


def test_an_attempt_folder_is_cleaned_from_the_same_input(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    state = _run_steps(run_dir)
    before = {p.name: p.read_bytes() for p in run_dir.iterdir()}
    out = run_dir / "attempt_2"
    out.mkdir()

    state |= steps.cleaner_step(state, out_dir=out)

    assert state["cleaned_profile"].rows == 5
    assert sorted(p.name for p in out.iterdir()) == [
        "cleaned.csv",
        "cleaned.parquet",
        "cleaned_rows.parquet",
        "cleaning_log.json",
        "plan.json",
        "profile_clean.json",
    ]
    assert {p.name: p.read_bytes() for p in run_dir.iterdir() if p.is_file()} == before
