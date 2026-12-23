"""Re-clean answered fix by fix (user, 2026-12-23): each new fix gets a Yes / No, and each fix the
new plan left out gets a "Keep this fix?". The terminal keeps its single Redo? [y/n].

tiny.csv: 6 rows, one a copy of another; the first run drops the copy (5 rows: MUG 6, LANTERN -2
with no customer, no name 4, HOLDER 12, MUG 4 with no customer). Hand counts of what is left after
a re-clean from those 6 input rows: keep the copy drop and add the customer drop = 3; only the
customer drop = 4; neither = 6.
"""

import json
from pathlib import Path

import pytest
from fakes import FakeSend
from streamlit.testing.v1 import AppTest
from test_chat import Chat, write
from test_chat_reclean import (
    CHART_REPLY,
    INSPECTOR,
    NEW_PLAN,
    NO_CUSTOMER,
    RECLEAN,
    asked,
    op,
    planner,
    rows_of,
)

from eda_agent import steps
from eda_agent.graph import chat_resume
from eda_agent.schemas import Decision, Impact, Operation, PlannedOperation, SavedPlan
from eda_agent.stages.report import TEMPLATES

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


@pytest.fixture(autouse=True)
def _show_every_group(no_masking: None) -> None:
    """Toy tables: see test_mask.py for the hiding rule."""


def say(issue_id: str, approved: bool) -> Decision:
    return Decision(issue_id=issue_id, approved=approved, source="you")


def paused_chat(tmp_path: Path, plan: str, *more: str) -> tuple[Chat, object]:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, plan, *more))
    return chat, asked(chat.say("which customers will leave?"))


def test_a_left_out_fix_comes_with_its_old_count_under_a_new_id(tmp_path: Path) -> None:
    _, ask = paused_chat(tmp_path, planner(NO_CUSTOMER))

    assert [(p.issue_id, p.operation.op, p.impact.count) for p in ask.keep] == [
        ("K1", "drop_duplicates", 1)
    ]
    assert [p.issue_id for p in ask.pending] == ["I2"] and ask.stays == []


def test_a_fix_still_in_the_plan_is_listed_as_staying(tmp_path: Path) -> None:
    _, ask = paused_chat(tmp_path, NEW_PLAN)

    assert ask.stays == ["drop duplicate rows"] and ask.keep == []


@pytest.mark.parametrize(
    ("keep", "new", "left"), [(True, True, 3), (False, True, 4), (False, False, 6)]
)
def test_each_answer_decides_its_own_fix(tmp_path: Path, keep: bool, new: bool, left: int) -> None:
    chat, _ = paused_chat(tmp_path, planner(NO_CUSTOMER), CHART_REPLY, write())

    state = chat_resume(chat.graph, chat.thread, [say("I2", new), say("K1", keep)])

    assert len(rows_of(tmp_path / "attempt_1" / "cleaned.parquet")) == left
    assert state["cleaning"].rows_after == left
    saved = json.loads((tmp_path / "attempt_1" / "plan.json").read_text("utf-8"))["operations"]
    assert ("K1" in [o["operation"]["issue_id"] for o in saved]) == keep


def test_answers_that_change_nothing_spend_no_calls(tmp_path: Path) -> None:
    chat, _ = paused_chat(tmp_path, planner(NO_CUSTOMER))

    state = chat_resume(chat.graph, chat.thread, [say("I2", False), say("K1", True)])

    assert "Nothing was redone" in state["reply"] and state["attempt"] is None
    assert not (tmp_path / "attempt_1").exists() and len(chat.send.calls) == 3


def test_every_card_needs_an_answer(tmp_path: Path) -> None:
    chat, _ = paused_chat(tmp_path, planner(NO_CUSTOMER))

    with pytest.raises(ValueError, match="K1 has no answer"):
        chat_resume(chat.graph, chat.thread, [say("I2", True)])


def test_the_terminals_yes_still_leaves_the_fix_out(tmp_path: Path) -> None:
    chat, _ = paused_chat(tmp_path, planner(NO_CUSTOMER), CHART_REPLY, write())

    state = chat_resume(chat.graph, chat.thread, True)

    assert state["cleaning"].rows_after == 4


def left_out(old: list[tuple[str, dict]], changed: list[dict]) -> list[str]:
    """`_left_out` on a saved plan whose lines all ran and are all gone from the new plan."""
    lines = []
    for issue_id, fields in old:
        operation = Operation(**op(issue_id, **fields))
        lines.append(
            PlannedOperation(
                operation=operation,
                impact=Impact(issue_id=issue_id, count=1, unit="rows", pct=1),
                decision=say(issue_id, True),
            )
        )
    kept = steps._left_out(
        [line.operation for line in lines],
        [Operation(**op(f"I{n}", **fields)) for n, fields in enumerate(changed, start=1)],
        SavedPlan(question=None, operations=lines),
    )
    return [f"{p.operation.op} {p.operation.operator}{p.operation.value}" for p in kept]


def test_another_row_filter_on_the_same_column_does_not_replace_the_old_one() -> None:
    returns = {"name": "drop_rows_where", "column": "Quantity", "operator": "<", "value": "0"}
    zeros = returns | {"operator": "=="}

    assert left_out([("F3", returns)], [zeros]) == ["drop_rows_where <0"]


def test_a_new_fill_replaces_the_old_fill_of_that_column() -> None:
    mean = {"name": "fill_missing", "column": "UnitPrice", "method": "mean"}

    assert left_out([("I1", mean)], [mean | {"method": "median"}]) == []


def test_a_replaced_fix_says_that_no_leaves_neither() -> None:
    html = TEMPLATES.get_template("parts/redo_head.html.j2").render(
        stays=[], also=[], replaced=["fill missing UnitPrice with mean"]
    )

    assert "If you say No to the new one, neither runs." in html


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def app_at_redo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "chat_reclean"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state["csv_path"] = ROOT / "tests" / "fixtures" / "tiny.csv"
    at.run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Send answers").click().run()
    return at.chat_input[0].set_value("which customers will leave?").run()


def test_the_app_asks_card_by_card_with_nothing_picked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = app_at_redo(tmp_path, monkeypatch)
    page = "\n".join(str(e.proto.body) for e in at.get("html"))

    assert [(r.label, r.value) for r in at.radio] == [("Apply this fix?", None)]
    assert "Drop rows where CustomerID is missing" in page
    assert "Stays the same" in page and "drop duplicate rows" in page

    at = button(at, "Yes, redo the cleaning").click().run()

    assert [e.value for e in at.error] == ["Answer every fix first."]
    assert not list((tmp_path / "runs").glob("*/attempt_1"))


def test_the_apps_yes_on_a_card_redoes_the_cleaning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = app_at_redo(tmp_path, monkeypatch)
    at.radio[0].set_value("Yes")

    at = button(at, "Yes, redo the cleaning").click().run()

    assert not at.exception
    assert list((tmp_path / "runs").glob("*/attempt_1/report.html"))


def test_the_apps_no_on_the_only_card_redoes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = app_at_redo(tmp_path, monkeypatch)
    at.radio[0].set_value("No")

    at = button(at, "Yes, redo the cleaning").click().run()

    assert any("Nothing was redone" in t.value for t in at.text)
    assert not list((tmp_path / "runs").glob("*/attempt_1"))
