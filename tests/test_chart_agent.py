"""Chart agent: Qwen orders 3 to 6 chart specs; code checks each one against the cleaned profile."""

import json

import pytest
from fakes import FakeSend, config

from eda_agent.agents.chart import order_charts
from eda_agent.agents.summary import cleaning_notes
from eda_agent.llm import LLMError, load_prompt
from eda_agent.schemas import (
    CellCheck,
    CleanedOperation,
    CleaningLog,
    CleaningPlan,
    ColumnMeaning,
    ColumnProfile,
    Decision,
    InspectorResult,
    Operation,
    Profile,
)


def col(name: str, dtype: str, **more) -> ColumnProfile:
    return ColumnProfile(name=name, dtype=dtype, nulls=0, null_pct=0.0, distinct=3, **more)


# The cleaned table: 4,909 rows (the input had 5,000).
PROFILE = Profile(
    rows=4909,
    duplicate_rows=0,
    columns=[
        col("Country", "VARCHAR"),
        col("Quantity", "BIGINT", min=1, max=12),
        col("UnitPrice", "DOUBLE", min=0.5, max=9.0),
        col("InvoiceDate", "TIMESTAMP", min="2010-12-01 08:26:00", max="2011-12-09 12:50:00"),
        col("a<b", "BIGINT", min=1, max=2),
    ],
)


def spec(**fields: object) -> dict:
    base = {
        "type": "bar",
        "by": "Country",
        "time_step": "",
        "measure": "Quantity",
        "times": "UnitPrice",
        "total": "sum",
        "top": 10,
        "filter_column": "",
        "operator": "",
        "value": "",
        "log_scale": False,
        "title": "Money spent (Quantity × UnitPrice) by Country",
    }
    return base | fields


def reply(*specs: dict) -> str:
    return json.dumps({"charts": list(specs)})


GOOD = reply(
    spec(),
    spec(type="line", by="InvoiceDate", time_step="month", title="Money spent per month"),
    spec(type="histogram", by="", times="", total="count", title="Rows by Quantity"),
)


def run(send: FakeSend, tmp_path, question: str | None = None, notes: list[str] | None = None):
    return order_charts(
        PROFILE, question, notes or [], config=config(), log_path=tmp_path / "log.jsonl", send=send
    )


def test_a_good_reply_gives_the_specs(tmp_path) -> None:
    specs = run(FakeSend(GOOD), tmp_path, "which countries buy the most?")
    assert [s.type for s in specs] == ["bar", "line", "histogram"]
    assert specs[0].measure == "Quantity" and specs[0].times == "UnitPrice"


@pytest.mark.parametrize(
    ("bad", "word"),
    [
        (spec(by="Nope"), "Nope"),
        (spec(measure="Country", times=""), "number"),
        (spec(type="table"), "table"),
    ],
)
def test_a_broken_spec_is_retried_with_the_error(tmp_path, bad: dict, word: str) -> None:
    send = FakeSend(reply(bad, spec(), spec()), GOOD)
    specs = run(send, tmp_path)
    assert len(specs) == 3
    assert len(send.calls) == 2
    retry = send.calls[1][-1]["content"]
    assert "chart 1" in retry and word in retry


@pytest.mark.parametrize("count", [2, 7])
def test_too_few_or_too_many_charts_are_retried(tmp_path, count: int) -> None:
    send = FakeSend(reply(*[spec()] * count), GOOD)
    assert len(run(send, tmp_path)) == 3
    assert "3 to 6" in send.calls[1][-1]["content"]


def test_three_bad_replies_stop_the_run(tmp_path) -> None:
    bad = reply(spec(by="Nope"), spec(), spec())
    with pytest.raises(LLMError):
        run(FakeSend(bad, bad, bad), tmp_path)


def test_shown_names_map_back_to_the_real_column(tmp_path) -> None:
    # the shown name of "a<b" is "a‹b" (angle brackets are swapped), so Qwen writes that
    send = FakeSend(reply(spec(by="a‹b", measure="a‹b", times="", total="mean"), spec(), spec()))
    first = run(send, tmp_path)[0]
    assert (first.by, first.measure) == ("a<b", "a<b")


def test_qwen_sees_the_cleaned_profile_notes_and_question_but_no_rows(tmp_path) -> None:
    send = FakeSend(GOOD)
    run(
        send, tmp_path, "which countries buy the most?", notes=["cleaning: 5,000 rows → 4,909 rows"]
    )
    system, user = send.calls[0]
    assert system["content"] == load_prompt("chart_v1").text
    text = user["content"]
    assert text.startswith("<data>") and "table: 4,909 rows" in text
    assert "5,000 rows → 4,909 rows" in text
    assert "<question>which countries buy the most?</question>" in text
    assert "<col>Country</col>" in text


# --- the cleaning summary both agents read ---


def op(issue_id: str, name: str, column: str) -> Operation:
    return Operation.model_validate(
        {
            "issue_id": issue_id,
            "op": name,
            "column": column,
            "operator": "",
            "value": "",
            "method": "",
            "target_type": "",
            "mapping": [],
            "reason": "because <x>",
        }
    )


def test_cleaning_notes_list_applied_undone_and_not_approved() -> None:
    plan = CleaningPlan(
        operations=[
            op("I1", "drop_duplicates", ""),
            op("I2", "trim_whitespace", "Country"),
            op("I3", "blank_to_missing", "Quantity"),
        ]
    )
    decisions = [
        Decision(issue_id="I1", approved=True),
        Decision(issue_id="I2", approved=True),
        Decision(issue_id="I3", approved=False),
    ]
    scope = CellCheck(changed_cells={}, in_scope=True)
    cleaning = CleaningLog(
        rows_before=5000,
        rows_after=4909,
        operations=[
            CleanedOperation(
                issue_id="I1",
                description="drop 91 duplicate rows",
                unit="rows",
                planned=91,
                actual=91,
                check=scope,
            ),
            CleanedOperation(
                issue_id="I2",
                description="trim Country",
                column="Country",
                unit="cells",
                planned=5,
                actual=9,
                status="undone",
                check=CellCheck(problem="touched Quantity"),
            ),
        ],
    )
    inspected = InspectorResult(
        issues=[], dismissed=[], column_meanings=[ColumnMeaning(column="Country", meaning="where")]
    )
    notes = "\n".join(cleaning_notes(PROFILE, inspected, plan, decisions, cleaning))
    assert "5,000 rows → 4,909 rows" in notes
    assert "applied I1: drop 91 duplicate rows" in notes
    assert "undone I2" in notes and "touched Quantity" in notes
    assert "not approved I3" in notes and "<col>Quantity</col>" in notes
    assert "meaning of <col>Country</col>: where" in notes
    assert "because" not in notes  # Qwen's reasons are not passed on


def test_a_retry_message_never_echoes_a_raw_column_name(tmp_path) -> None:
    # "a<b" is shown as "a‹b": the error about it must use the shown name
    profile = Profile(rows=3, duplicate_rows=0, columns=[col("a<b", "VARCHAR"), col("n", "BIGINT")])
    bad = reply(*[spec(by="a‹b", measure="a‹b", times="", total="sum")] * 3)
    good = reply(*[spec(by="a‹b", measure="n", times="", total="sum")] * 3)
    send = FakeSend(bad, good)
    order_charts(profile, None, [], config=config(), log_path=tmp_path / "log.jsonl", send=send)
    retry = send.calls[1][-1]["content"]
    assert "a‹b" in retry and "a<b" not in retry
