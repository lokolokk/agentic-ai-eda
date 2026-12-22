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
    SavedInsights,
    SavedPlan,
)
from eda_agent.stages.ingest import IngestError

pytestmark = pytest.mark.usefixtures("no_masking")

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
        "cleaned_rows.parquet",
        "cleaning_log.json",
        "data.parquet",
        "insights.json",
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
    assert second == ["approve", "cleaner", "chart", "totals", "insight", "report"]


def _pending(graph, run) -> list[Pending]:
    [interrupt] = graph.get_state(run).tasks[0].interrupts
    return [Pending.model_validate(p) for p in interrupt.value]


def test_qwen_is_called_once_per_agent_across_the_pause(tmp_path: Path) -> None:
    # ADR-0004: the approval step only pauses, so resuming never repeats a paid call.
    send = Counting()

    run_pipeline(TINY, tmp_path, config=config(), decide=approve_all, send=send)

    assert send.calls == 5  # inspector, planner, chart, insight ask, insight write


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
        "tables",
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
    inspector, *later = [
        (REPLIES / f"{name}.1.json").read_text(encoding="utf-8")
        for name in ("inspector", "chart", "insight_ask", "insight_write")
    ]
    send = FakeSend(inspector, planner, *later)

    def decide(pending: list[Pending]) -> list[Decision]:
        raise AssertionError("nothing should be asked")

    path = run_pipeline(TINY, tmp_path, config=config(), decide=decide, send=send)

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


class Spying(Counting):
    """Counting, and keeping the text each agent was sent."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: dict[str, str] = {}

    def __call__(self, messages: list[dict], name: str, schema: dict):
        self.seen.setdefault(name, "\n".join(str(m["content"]) for m in messages))
        return super().__call__(messages, name, schema)


def _final_state(tmp_path: Path, question: str | None = None, send=None) -> dict:
    graph = build_graph(config(), send or Counting())
    run = {"configurable": {"thread_id": "t"}}
    graph.invoke({"csv_path": TINY, "run_dir": tmp_path, "question": question}, run)
    pending = _pending(graph, run)
    graph.invoke(Command(resume=[d.model_dump() for d in approve_all(pending)]), run)
    return graph.get_state(run).values


def _rows(table) -> list[tuple[str, float | None]]:
    return [(r.label, r.value) for r in table.rows]


# tiny.csv after cleaning has 5 rows (the repeated MUG row is dropped):
#   MUG 6 and 4, LANTERN -2, no name 4, HOLDER 12; on 2010-12-01 two rows, on 2010-12-02 three.


def test_the_charts_are_computed_from_the_cleaned_rows(tmp_path: Path) -> None:
    state = _final_state(tmp_path)

    assert [c.type for c in state["charts"]] == ["bar", "line", "histogram"]
    bar, line, histogram = state["tables"]
    # MUG is 10, not 16: the repeated row (6) was dropped before the totals.
    assert _rows(bar) == [
        ("HOLDER", 12),
        ("MUG", 10),
        ("LANTERN", -2),
        ("(missing)", 4),
        ("Total", 24),
    ]
    assert _rows(line) == [("2010-12-01", 2), ("2010-12-02", 3)]
    assert sum(r.value for r in histogram.rows) == 5


def test_the_insight_step_adds_the_table_it_asked_for_and_checks_every_claim(
    tmp_path: Path,
) -> None:
    state = _final_state(tmp_path, question="which products sell?")

    result = state["claims"]
    assert len(result.tables) == 4  # the three charts, then the one the insight agent asked for
    assert _rows(result.tables[3]) == [
        ("MUG", 2),
        ("HOLDER", 1),
        ("LANTERN", 1),
        ("(missing)", 1),
        ("Total", 5),
    ]
    kept = [(c.claim.kind, c.claim.group, c.claim.answer) for c in result.checked if c.kept]
    assert kept == [("top", "HOLDER", True), ("share", "HOLDER", False), ("total", "MUG", False)]
    [dropped] = [c for c in result.checked if not c.kept]
    assert dropped.claim.group == "LANTERN"  # it wrote 3 units; the table says -2
    assert "-2" in dropped.found


def test_without_a_question_no_claim_is_the_answer(tmp_path: Path) -> None:
    state = _final_state(tmp_path)

    assert not any(c.claim.answer for c in state["claims"].checked)


def test_both_agents_read_the_cleaned_profile_and_the_cleaning_summary(tmp_path: Path) -> None:
    send = Spying()

    _final_state(tmp_path, send=send)

    for name in ("chart", "insight_ask", "insight_write"):
        text = send.seen[name]
        assert "5 rows, 0 duplicate rows" in text  # the cleaned table, not the input
        assert "6 rows, 1 duplicate rows" not in text
        assert "6 rows → 5 rows" in text  # what cleaning did


def test_insights_json_holds_the_tables_and_every_claim(tmp_path: Path) -> None:
    run_pipeline(
        TINY,
        tmp_path,
        config=config(),
        decide=approve_all,
        send=Counting(),
        question="which products sell?",
    )

    saved = SavedInsights.model_validate_json((tmp_path / "insights.json").read_text("utf-8"))
    assert (saved.question, saved.charts, len(saved.tables)) == ("which products sell?", 3, 4)
    assert [(c.claim.group, c.kept) for c in saved.claims] == [
        ("HOLDER", True),
        ("HOLDER", True),
        ("MUG", True),
        ("LANTERN", False),
    ]
    assert saved.cannot_answer == ""
