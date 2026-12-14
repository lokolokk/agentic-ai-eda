"""Graph: the steps run in order, the approval step pauses, and state holds no secrets."""

import warnings
from pathlib import Path

import duckdb
import pytest
from fakes import KEY, FakeSend, config
from langgraph.types import Command

from eda_agent.approval import approve_all
from eda_agent.graph import build_graph, run_pipeline
from eda_agent.llm import LLMError
from eda_agent.replay import replay_sender
from eda_agent.schemas import (
    CleaningLog,
    CleaningPlan,
    ColumnProfile,
    Decision,
    Impact,
    InspectorResult,
    Operation,
    Pending,
    Profile,
    SavedPlan,
)
from eda_agent.stages.ingest import IngestError

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"
REPLIES = Path(__file__).parent / "replies" / "tiny"


class Counting:
    """The replay sender, counting how many times Qwen would have been called."""

    def __init__(self) -> None:
        self.inner = replay_sender(REPLIES)
        self.calls = 0

    def __call__(self, messages: list[dict], name: str, schema: dict):
        self.calls += 1
        return self.inner(messages, name, schema)


def test_run_pipeline_writes_the_run_files(tmp_path: Path) -> None:
    report_path = run_pipeline(TINY, tmp_path, config=config(), decide=approve_all, send=Counting())

    assert report_path == tmp_path / "report.html"
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "cleaned.csv",
        "cleaned.parquet",
        "cleaning_log.json",
        "data.parquet",
        "llm_log.jsonl",
        "plan.json",
        "profile.json",
        "profile_clean.json",
        "report.html",
    ]


def test_steps_run_in_order_and_pause_for_approval(tmp_path: Path) -> None:
    graph = build_graph(config(), Counting())
    run = {"configurable": {"thread_id": "t"}}
    start = {"csv_path": TINY, "run_dir": tmp_path, "question": None}

    first = [name for u in graph.stream(start, run, stream_mode="updates") for name in u]
    answers = [d.model_dump() for d in approve_all(_pending(graph, run))]
    second = [
        name
        for u in graph.stream(Command(resume=answers), run, stream_mode="updates")
        for name in u
    ]

    assert first == [
        "ingest",
        "profiler",
        "rules",
        "inspector",
        "planner",
        "measure",
        "__interrupt__",
    ]
    assert second == ["approve", "cleaner", "chart", "insight", "report"]


def _pending(graph, run) -> list[Pending]:
    [interrupt] = graph.get_state(run).tasks[0].interrupts
    return [Pending.model_validate(p) for p in interrupt.value]


def test_qwen_is_called_once_per_agent_across_the_pause(tmp_path: Path) -> None:
    # ADR-0004: the approval step only pauses, so resuming never repeats a paid call.
    send = Counting()

    run_pipeline(TINY, tmp_path, config=config(), decide=approve_all, send=send)

    assert send.calls == 2


def test_pending_operations_are_what_the_user_is_asked(tmp_path: Path) -> None:
    asked: list[Pending] = []

    def decide(pending: list[Pending]) -> list[Decision]:
        asked.extend(pending)
        return approve_all(pending)

    run_pipeline(TINY, tmp_path, config=config(), decide=decide, send=Counting())

    assert [(p.issue_id, p.operation.op, p.impact.count, p.restore) for p in asked] == [
        ("I1", "drop_duplicates", 1, False),
        ("F3", "drop_rows_where", 1, True),
    ]


def test_state_after_a_run_holds_real_objects_and_no_secrets(tmp_path: Path) -> None:
    graph = build_graph(config(), Counting())
    run = {"configurable": {"thread_id": "t"}}
    start = {"csv_path": TINY, "run_dir": tmp_path, "question": "which products sell?"}

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # an unlisted class would warn, or come back as a dict
        graph.invoke(start, run)
        pending = _pending(graph, run)
        graph.invoke(Command(resume=[d.model_dump() for d in approve_all(pending)]), run)
        state = graph.get_state(run).values

    assert set(state) == {
        "csv_path",
        "run_dir",
        "question",
        "parquet_path",
        "profile",
        "flags",
        "inspected",
        "plan",
        "impacts",
        "decisions",
        "cleaning",
        "cleaned_profile",
        "charts",
        "claims",
        "report_path",
    }
    assert state["parquet_path"] == tmp_path / "data.parquet"
    assert isinstance(state["profile"], Profile) and state["profile"].rows == 6
    assert isinstance(state["profile"].columns[0], ColumnProfile)
    assert isinstance(state["inspected"], InspectorResult)
    assert isinstance(state["plan"], CleaningPlan)
    assert isinstance(state["plan"].operations[0], Operation)
    assert isinstance(state["impacts"][0], Impact)
    assert isinstance(state["decisions"][0], Decision)
    assert state["question"] == "which products sell?"
    assert KEY not in repr(state)


def test_the_decisions_record_how_each_operation_was_decided(tmp_path: Path) -> None:
    graph = build_graph(config(), Counting())
    run = {"configurable": {"thread_id": "t"}}

    graph.invoke({"csv_path": TINY, "run_dir": tmp_path, "question": None}, run)
    pending = _pending(graph, run)
    graph.invoke(Command(resume=[d.model_dump() for d in approve_all(pending)]), run)

    decisions = graph.get_state(run).values["decisions"]
    assert [(d.issue_id, d.approved, d.source) for d in decisions] == [
        ("I1", True, "--yes"),
        ("F3", False, "--yes"),
    ]


def test_nothing_pending_means_no_pause(tmp_path: Path) -> None:
    planner = (
        '{"operations": [], "skipped": ['
        '{"issue_id": "I1", "reason": "r"}, {"issue_id": "I2", "reason": "r"},'
        '{"issue_id": "I3", "reason": "r"}, {"issue_id": "F3", "reason": "r"}]}'
    )
    inspector = (REPLIES / "inspector.1.json").read_text(encoding="utf-8")

    def decide(pending: list[Pending]) -> list[Decision]:
        raise AssertionError("nothing should be asked")

    path = run_pipeline(
        TINY, tmp_path, config=config(), decide=decide, send=FakeSend(inspector, planner)
    )

    assert path == tmp_path / "report.html"


def test_wrong_answers_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="F3 has no answer"):
        run_pipeline(
            TINY,
            tmp_path,
            config=config(),
            decide=lambda pending: approve_all(pending)[:1],
            send=Counting(),
        )


def test_a_qwen_failure_comes_out_as_the_same_error(tmp_path: Path) -> None:
    with pytest.raises(LLMError, match=r"\(inspector\)"):
        run_pipeline(
            TINY,
            tmp_path,
            config=config(),
            decide=approve_all,
            send=FakeSend("x", "x", "x"),
        )


def test_a_bad_input_still_raises_ingest_error(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="file not found"):
        run_pipeline(
            tmp_path / "nope.csv", tmp_path, config=config(), decide=approve_all, send=Counting()
        )


def test_the_approved_operations_are_applied_to_a_copy(tmp_path: Path) -> None:
    # tiny.csv has 6 rows with 1 duplicate; I1 (drop duplicates) is approved, F3 is not.
    graph = build_graph(config(), Counting())
    run = {"configurable": {"thread_id": "t"}}

    graph.invoke({"csv_path": TINY, "run_dir": tmp_path, "question": None}, run)
    pending = _pending(graph, run)
    graph.invoke(Command(resume=[d.model_dump() for d in approve_all(pending)]), run)

    state = graph.get_state(run).values
    count = "SELECT count(*) FROM '{}'"
    assert duckdb.sql(count.format((tmp_path / "data.parquet").as_posix())).fetchall() == [(6,)]
    assert duckdb.sql(count.format((tmp_path / "cleaned.parquet").as_posix())).fetchall() == [(5,)]
    assert (state["cleaning"].rows_before, state["cleaning"].rows_after) == (6, 5)
    assert [(o.issue_id, o.status) for o in state["cleaning"].operations] == [("I1", "applied")]
    assert isinstance(state["cleaned_profile"], Profile) and state["cleaned_profile"].rows == 5
    # profile.json still describes the input; profile_clean.json describes the cleaned data.
    assert Profile.model_validate_json((tmp_path / "profile.json").read_text("utf-8")).rows == 6
    clean_json = (tmp_path / "profile_clean.json").read_text("utf-8")
    assert Profile.model_validate_json(clean_json).rows == 5


def test_plan_json_is_written_before_cleaning_and_is_what_cleaning_reads(tmp_path: Path) -> None:
    run_pipeline(TINY, tmp_path, config=config(), decide=approve_all, send=Counting())

    saved = SavedPlan.model_validate_json((tmp_path / "plan.json").read_text(encoding="utf-8"))
    log = CleaningLog.model_validate_json((tmp_path / "cleaning_log.json").read_text("utf-8"))

    approved = [p.operation.issue_id for p in saved.operations if p.decision.approved]
    assert [o.issue_id for o in log.operations] == approved
