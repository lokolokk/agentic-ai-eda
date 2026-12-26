"""Two faults of a real re-clean. Qwen is faked throughout.

The table: wind is below 0 on two days, exactly 0 on one and above 15 on one.
"""

import json
from pathlib import Path

import pytest
from fakes import FakeSend, config
from langgraph.types import Command
from test_chat import pick, spec
from test_chat_reclean import asked, op

from eda_agent.graph import (
    build_chat_graph,
    build_graph,
    chat_message,
    chat_resume,
    chat_start,
)
from eda_agent.schemas import Decision, Pending, SavedInsights, SavedPlan
from eda_agent.steps import is_question

CSV = "day,wind,weather\n1,-2.0,rain\n2,-1.0,sun\n3,3.0,sun\n4,20.0,rain\n5,4.0,sun\n6,0.0,fog\n"
FIRST_QUESTION = "which kind of weather has the strongest wind?"
INSTRUCTION = "clean the data again: wind above 15 cannot be right, empty those cells"


@pytest.fixture(autouse=True)
def _show_every_group(no_masking: None) -> None:
    """Toy tables: see test_mask.py for the hiding rule."""


def _issue(flag_id: str) -> dict:
    return {
        "flag_id": flag_id,
        "kind": "impossible_value",
        "column": "wind",
        "severity": "HIGH",
        "explanation": "cannot be right",
    }


INSPECTOR = json.dumps(
    {"column_meanings": [], "issues": [_issue("F1"), _issue("F2")], "dismissed": []}
)
CHARTS = json.dumps(
    {
        "charts": [
            spec(by="weather", measure=measure, total=total, title=f"{total} by weather")
            for total, measure in (("sum", "wind"), ("mean", "wind"), ("count", ""))
        ]
    }
)
ASK = json.dumps({"tables": []})


def written(question: str | None) -> str:
    why = "the tables do not say" if question else ""
    return json.dumps({"cannot_answer": why, "claims": []})


def planner(*operations: dict) -> str:
    done = {o["issue_id"] for o in operations}
    skipped = [{"issue_id": i, "reason": "leave it"} for i in ("I1", "I2") if i not in done]
    return json.dumps({"operations": list(operations), "skipped": skipped})


def wind(issue_id: str, operator: str, value: str, name: str = "empty_cells_where") -> dict:
    return op(issue_id, name, "wind", operator=operator, value=value)


class Run:
    """A finished first run with its answers, then one re-clean message."""

    def __init__(
        self,
        tmp_path: Path,
        first: list[dict],
        then: list[dict],
        *,
        said: bool = True,
        question: str | None = FIRST_QUESTION,
        message: str = INSTRUCTION,
    ) -> None:
        self.dir = tmp_path / "run"
        self.dir.mkdir()
        csv = tmp_path / "wind.csv"
        csv.write_text(CSV, encoding="utf-8")
        after = question if not is_question(message) else message
        self.send = FakeSend(
            INSPECTOR,
            planner(*first),
            CHARTS,
            ASK,
            written(question),
            pick("reclean", reason="cleaning"),
            INSPECTOR,
            planner(*then),
            CHARTS,
            written(after),
        )
        graph = build_graph(config(), self.send)
        run = {"configurable": {"thread_id": "pipeline"}}
        graph.invoke({"csv_path": csv, "run_dir": self.dir, "question": question}, run)
        [pause] = graph.get_state(run).tasks[0].interrupts
        answers = [
            Decision(issue_id=Pending.model_validate(p).issue_id, approved=said, source="you")
            for p in pause.value
        ]
        graph.invoke(Command(resume=[a.model_dump() for a in answers]), run)
        self.chat = build_chat_graph(config(), self.send)
        start = chat_start(graph.get_state(run).values)
        self.state = chat_message(self.chat, "chat", message, start=start)

    def yes(self) -> dict:
        return chat_resume(self.chat, "chat", True)

    def redone(self) -> list[tuple]:
        saved = SavedPlan.model_validate_json(
            (self.dir / "attempt_1" / "plan.json").read_text("utf-8")
        )
        return [
            (o.operation.issue_id, o.operation.operator, o.operation.value, o.decision.approved)
            for o in saved.operations
        ]


BELOW = wind("I1", "<", "-0.0001")  # what the first run planned
BELOW_AGAIN = wind("I1", "<", "0")  # the same two days, written another way
ABOVE = wind("I2", ">", "15")


def cards(state: dict) -> tuple[list, list]:
    ask = asked(state)
    return [p.issue_id for p in ask.pending], [p.operation.value for p in ask.keep]


def test_the_same_rows_written_another_way_keep_the_old_yes(tmp_path: Path) -> None:
    run = Run(tmp_path, [BELOW], [BELOW_AGAIN, ABOVE])

    ask = asked(run.state)
    assert [(p.issue_id, p.operation.operator) for p in ask.pending] == [("I2", ">")]
    assert ask.dropped == [] and ask.keep == []
    assert ask.stays == ["empty wind cells where wind < 0"]  # the new plan's wording
    run.yes()
    assert run.redone() == [("I1", "<", "0", True), ("I2", ">", "15", True)]


@pytest.mark.parametrize(
    "then",
    [
        wind("I1", "<=", "0"),  # one row more: the day with 0
        wind("I1", "<", "0", "drop_rows_where"),  # the same rows, another fix
    ],
)
def test_other_rows_or_another_fix_are_asked_again(tmp_path: Path, then: dict) -> None:
    run = Run(tmp_path, [BELOW], [then])

    assert cards(run.state)[0] == ["I1"]
    assert [o.value for o in asked(run.state).dropped] == ["-0.0001"]


def test_an_old_no_is_asked_again(tmp_path: Path) -> None:
    run = Run(tmp_path, [BELOW], [BELOW_AGAIN], said=False)

    assert cards(run.state) == (["I1"], [])


def test_two_conditions_that_hit_no_row_are_not_the_same(tmp_path: Path) -> None:
    run = Run(tmp_path, [wind("I1", "<", "-100")], [wind("I1", "<", "-200")])

    assert cards(run.state) == (["I1"], ["-100"])


def test_one_old_yes_covers_only_one_new_condition(tmp_path: Path) -> None:
    run = Run(tmp_path, [BELOW], [BELOW_AGAIN, wind("I2", "<=", "-1")])

    assert cards(run.state) == (["I2"], [])


def test_an_instruction_keeps_the_first_question(tmp_path: Path) -> None:
    run = Run(tmp_path, [BELOW], [BELOW_AGAIN, ABOVE])
    for call in (6, 7):  # the Inspector and the Planner still see the message
        assert f"<question>{INSTRUCTION}</question>" in run.send.calls[call][1]["content"]

    state = run.yes()

    attempt = run.dir / "attempt_1"
    saved = SavedInsights.model_validate_json((attempt / "insights.json").read_text("utf-8"))
    assert saved.question == state["question"] == FIRST_QUESTION
    assert FIRST_QUESTION in (attempt / "report.html").read_text("utf-8")
    for call in (8, 9):  # the chart and the insight agent
        assert f"<question>{FIRST_QUESTION}</question>" in run.send.calls[call][1]["content"]


def test_a_question_becomes_the_new_question(tmp_path: Path) -> None:
    run = Run(tmp_path, [BELOW], [ABOVE], message="Which weather is windiest without it?")

    state = run.yes()

    assert state["question"] == "Which weather is windiest without it?"


def test_an_instruction_with_no_first_question_leaves_none(tmp_path: Path) -> None:
    run = Run(tmp_path, [BELOW], [BELOW_AGAIN, ABOVE], question=None)

    state = run.yes()

    assert state["question"] is None


@pytest.mark.parametrize(
    "message",
    [
        "which day is windiest?",
        "wind by weather?",
        "  WHAT is left",
        "How many rows",
        "show the wind",
        "list the days",
        "Compare sun and rain",
        "Can you chart it",
        "what's the windiest day",
        "Is it sunny",
    ],
)
def test_a_question(message: str) -> None:
    assert is_question(message)


@pytest.mark.parametrize(
    "message",
    [INSTRUCTION, "empty wind above 15", "drop the rows that show fog", "Whichever", "", "   "],
)
def test_an_instruction(message: str) -> None:
    assert not is_question(message)
