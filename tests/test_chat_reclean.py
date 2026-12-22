"""The Re-clean tool in the chat graph (T9, plan rule 9). Qwen is faked throughout.

tiny.csv: 6 input rows, one a copy of another. The first run (test_chat.pipeline_state) drops the
copy, so 5 rows are left: MUG 6 (customer 17850), LANTERN -2 (none), no name 4 (13047), HOLDER 12
(13047), MUG 4 (none). The re-clean asks for a new step, dropping rows with no CustomerID, and
no longer plans "drop Quantity < 0". Hand count of what is left: 3 rows (MUG 6, no name 4,
HOLDER 12), 22 units.
"""

import json
import warnings
from pathlib import Path

import duckdb
import pytest
from fakes import KEY, FakeSend
from test_chat import CANT, CHART, Chat, files, pick, write

from eda_agent import llm
from eda_agent.graph import chat_resume
from eda_agent.llm import TooManySteps
from eda_agent.schemas import Redo, RedoAsk, SavedPlan

REPLIES = Path(__file__).parent / "replies" / "tiny"
RECLEAN = pick("reclean", reason="a customer question cannot use rows with no CustomerID")
INSPECTOR = (REPLIES / "inspector.1.json").read_text("utf-8")
CHART_REPLY = (REPLIES / "chart.1.json").read_text("utf-8")
SAME_PLAN = (REPLIES / "planner.1.json").read_text("utf-8")  # what the first run planned


def op(issue_id: str, name: str, column: str = "", **fields: str) -> dict:
    base = {
        "issue_id": issue_id, "op": name, "column": column, "operator": "", "value": "",
        "method": "", "target_type": "", "mapping": [], "reason": "because",
    }  # fmt: skip
    return base | fields


def planner(*operations: dict) -> str:
    """A planner reply: these operations, and every other issue and flag skipped."""
    done = {o["issue_id"] for o in operations}
    skipped = [
        {"issue_id": i, "reason": "leave it"} for i in ("I1", "I2", "I3", "F3") if i not in done
    ]
    return json.dumps({"operations": list(operations), "skipped": skipped})


DUPES = op("I1", "drop_duplicates")
NO_CUSTOMER = op("I2", "drop_rows_where", "CustomerID", operator="is_missing")
NEW_PLAN = planner(DUPES, NO_CUSTOMER)


@pytest.fixture(autouse=True)
def _show_every_group(no_masking: None) -> None:
    """Toy tables: see test_mask.py for the hiding rule."""


def asked(state: dict) -> RedoAsk:
    [pause] = state["__interrupt__"]
    return RedoAsk.model_validate(pause.value)


def redo_yes(tmp_path: Path, extra: tuple[str, ...] = ()) -> tuple[Chat, dict]:
    """A chat that asked for a re-clean and was answered y."""
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN, CHART_REPLY, write(), *extra))
    chat.say("which customers will leave?")
    return chat, chat_resume(chat.graph, chat.thread, True)


def rows_of(parquet: Path) -> list[tuple]:
    with duckdb.connect() as con:
        return con.execute(
            f"SELECT Description, Quantity FROM read_parquet('{parquet.as_posix()}') "
            "ORDER BY Quantity"
        ).fetchall()


# --- the pause shows only the changes ---


def test_the_pause_lists_what_changes_and_nothing_has_run_yet(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN))

    state = chat.say("which customers will leave?")

    ask = asked(state)
    assert [(p.issue_id, p.operation.op, p.impact.count) for p in ask.pending] == [
        ("I2", "drop_rows_where", 2)
    ]
    assert ask.also_runs == []
    assert ask.dropped == []  # the first run's F3 never ran (a dismissed step, not restored)
    assert not (tmp_path / "attempt_1").exists()
    assert len(chat.send.calls) == 3  # the router, the inspector, the planner


def test_inspector_and_planner_get_the_new_message_as_the_question(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN))

    chat.say("which customers will leave?")

    for call in (1, 2):
        assert (
            "<question>which customers will leave?</question>"
            in chat.send.calls[call][1]["content"]
        )


# --- y: clean from the input into attempt_1 ---


def test_yes_cleans_the_input_again_into_a_new_folder(tmp_path: Path) -> None:
    chat, state = redo_yes(tmp_path)

    attempt = tmp_path / "attempt_1"
    assert "__interrupt__" not in state and state["attempt"] == attempt
    assert sorted(p.name for p in attempt.iterdir()) == [
        "cleaned.csv", "cleaned.parquet", "cleaned_rows.parquet", "cleaning_log.json",
        "insights.json", "llm_log.jsonl",
        "plan.json", "profile_clean.json", "report.html",
    ]  # fmt: skip
    assert rows_of(attempt / "cleaned.parquet") == [(None, 4), ("MUG", 6), ("HOLDER", 12)]
    assert sum(q for _, q in rows_of(attempt / "cleaned.parquet")) == 22


def test_the_first_run_is_never_touched(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN, CHART_REPLY, write()))
    before = files(tmp_path)
    chat.say("which customers will leave?")

    chat_resume(chat.graph, chat.thread, True)

    after = files(tmp_path)
    assert {k: v for k, v in after.items() if k != "llm_log.jsonl"} == {
        k: v for k, v in before.items() if k != "llm_log.jsonl"
    }


def test_the_new_plan_keeps_the_old_answer_and_records_the_new_one(tmp_path: Path) -> None:
    redo_yes(tmp_path)

    saved = SavedPlan.model_validate_json((tmp_path / "attempt_1" / "plan.json").read_text("utf-8"))

    assert saved.question == "which customers will leave?"
    assert [
        (o.operation.issue_id, o.decision.approved, o.decision.source) for o in saved.operations
    ] == [
        ("I1", True, "--yes"),  # asked in the first run, carried over
        ("I2", True, "you"),
    ]


def test_the_attempt_has_its_own_checked_answer(tmp_path: Path) -> None:
    redo_yes(tmp_path)

    insights = json.loads((tmp_path / "attempt_1" / "insights.json").read_text("utf-8"))

    assert insights["question"] == "which customers will leave?"
    assert [(c["claim"]["group"], c["kept"]) for c in insights["claims"]] == [("HOLDER", True)]
    assert [(r["label"], r["value"]) for r in insights["tables"][0]["rows"]] == [
        ("HOLDER", 12), ("MUG", 6), ("(missing)", 4), ("Total", 22),
    ]  # fmt: skip


def test_the_chat_now_reads_the_new_cleaning(tmp_path: Path) -> None:
    chat, state = redo_yes(tmp_path, extra=(CHART, write()))

    assert state["cleaned"] == tmp_path / "attempt_1" / "cleaned.parquet"
    assert state["question"] == "which customers will leave?"
    assert [o.issue_id for o in state["plan"].operations] == ["I1", "I2"]
    assert [d.issue_id for d in state["decisions"]] == ["I1", "I2"]
    assert state["cleaning"].rows_after == 3 and state["cleaned_profile"].rows == 3
    after = chat.say("units by product", first=False)  # a chart message on the new data
    first = (tmp_path / "followups" / "1" / "insights.json").read_text("utf-8")
    assert after["followup"] == tmp_path / "followups" / "1"
    assert '"value": 22' in first and '"value": 24' not in first


def test_five_calls_in_all_and_both_halves_count_toward_one_message(tmp_path: Path) -> None:
    chat, _ = redo_yes(tmp_path)

    # router, inspector, planner, chart, one insight write: well inside the cap of 8
    assert len(chat.send.calls) == 5 and llm.MAX_CALLS == 8


def test_the_pause_does_not_make_qwen_run_twice(tmp_path: Path) -> None:
    chat, _ = redo_yes(tmp_path)

    systems = [call[0]["content"] for call in chat.send.calls]
    for agent in ("Router", "Inspector", "Planner"):
        assert sum(f"You are the {agent}" in text for text in systems) == 1


def test_a_message_stopped_after_yes_counts_the_calls_before_the_pause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN, CHART_REPLY, write()))
    chat.say("which customers will leave?")
    monkeypatch.setattr(llm, "MAX_CALLS", 4)  # 3 calls are spent: the chart call is the 4th, the
    # insight write the 5th

    with pytest.raises(TooManySteps):
        chat_resume(chat.graph, chat.thread, True)

    assert (
        chat.state()["cleaned"] == tmp_path / "cleaned.parquet"
    )  # the chat keeps the old cleaning


# --- n, and nothing to redo ---


def test_no_makes_no_folder_and_changes_nothing(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN))
    chat.say("which customers will leave?")

    state = chat_resume(chat.graph, chat.thread, False)

    assert not (tmp_path / "attempt_1").exists()
    assert "Nothing was redone" in state["reply"] and state["attempt"] is None
    assert state["cleaned"] == tmp_path / "cleaned.parquet"
    assert len(chat.send.calls) == 3
    assert state["history"][-1].tool == "reclean"


def test_a_plan_that_changes_nothing_does_not_pause(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, SAME_PLAN))

    state = chat.say("which countries buy the most?")

    assert "__interrupt__" not in state
    assert "already fits" in state["reply"] and state["attempt"] is None
    assert not (tmp_path / "attempt_1").exists()


def test_a_step_that_never_ran_and_is_gone_is_no_change(tmp_path: Path) -> None:
    only_dupes = planner(DUPES)  # F3 is no longer planned, but it never ran; nothing is new
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, only_dupes))

    state = chat.say("which countries buy the most?")

    assert "__interrupt__" not in state and "already fits" in state["reply"]
    assert not (tmp_path / "attempt_1").exists() and len(chat.send.calls) == 3


def test_a_step_that_ran_and_is_gone_still_asks_and_y_leaves_those_rows_in(
    tmp_path: Path,
) -> None:
    nothing = planner()  # the duplicate drop ran in the first run; now it is not planned
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, nothing, CHART_REPLY, write()))
    paused = chat.say("which countries buy the most?")

    ask = asked(paused)
    state = chat_resume(chat.graph, chat.thread, True)

    assert ask.pending == [] and ask.also_runs == []
    assert [o.op for o in ask.dropped] == ["drop_duplicates"]
    assert len(rows_of(tmp_path / "attempt_1" / "cleaned.parquet")) == 6  # the input, as it was
    assert state["cleaning"].rows_after == 6


def test_a_second_redo_compares_with_the_first_redo(tmp_path: Path) -> None:
    chat, _ = redo_yes(tmp_path, extra=(RECLEAN, INSPECTOR, NEW_PLAN))

    state = chat.say("and which will stay?", first=False)

    assert "already fits" in state["reply"]  # attempt_1 already has exactly this plan
    assert not (tmp_path / "attempt_2").exists()


def test_a_redo_after_another_gets_the_next_folder(tmp_path: Path) -> None:
    only_dupes = planner(DUPES)
    chat, _ = redo_yes(tmp_path, extra=(RECLEAN, INSPECTOR, only_dupes, CHART_REPLY, write()))
    chat.say("which countries buy the most?", first=False)

    state = chat_resume(chat.graph, chat.thread, True)

    assert state["attempt"] == tmp_path / "attempt_2"
    assert (tmp_path / "attempt_1" / "report.html").is_file()
    assert rows_of(tmp_path / "attempt_2" / "cleaned.parquet")[0] == ("LANTERN", -2)


def test_the_attempt_is_forgotten_by_the_next_message(tmp_path: Path) -> None:
    chat, _ = redo_yes(tmp_path, extra=(CANT,))

    state = chat.say("will it rain?", first=False)

    assert state["attempt"] is None and state["redo"] is None


def test_the_state_holds_real_objects_and_no_key(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN, CHART_REPLY, write()))

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # an unlisted class would warn, or come back as a dict
        chat.say("which customers will leave?")
        paused = chat.state()
        chat_resume(chat.graph, chat.thread, True)
        done = chat.state()

    assert isinstance(paused["redo"], Redo) and isinstance(done["redo"], Redo)
    assert KEY not in repr(paused) and KEY not in repr(done)
