"""Code always trims edge spaces and empties only-spaces cells, whatever the AI says about them.

The first cases are real failures of a paid run, cut down to the answers about one column.
"""

import json
from pathlib import Path

import duckdb
import pytest
from fakes import FakeSend, config

from eda_agent import steps
from eda_agent.approval import plan_changes, runs_alone, sort_operations
from eda_agent.schemas import (
    CleaningPlan,
    Decision,
    DismissedIssue,
    Flag,
    Impact,
    InspectorResult,
    Operation,
    PlannedOperation,
    RankedIssue,
    SkippedIssue,
)
from eda_agent.stages.always import always_fix
from eda_agent.stages.report import report
from eda_agent.stages.trail import trail

# The flags the rules raise for a column with edge spaces and only-spaces cells.
FLAGS = [
    Flag(id="F2", kind="whitespace", column="country", detail="20 padded"),
    Flag(id="F3", kind="blank", column="country", detail="20 only spaces"),
]
ONE_OF_EACH = [
    ("C1", "trim_whitespace", "country"),
    ("C2", "blank_to_missing", "country"),
]


def op(issue_id: str, name: str, column: str = "country", **fields: str) -> Operation:
    base = {"operator": "", "value": "", "method": "", "target_type": "", "mapping": []}
    return Operation(
        issue_id=issue_id, op=name, column=column, reason="because", **{**base, **fields}
    )


def issue(issue_id: str, flag_id: str, kind: str, column: str = "country") -> RankedIssue:
    return RankedIssue(
        id=issue_id,
        flag_id=flag_id,
        kind=kind,
        column=column,
        severity="LOW",
        explanation="why",
    )


def said(issues: list[RankedIssue], dismissed: tuple[str, ...] = ()) -> InspectorResult:
    return InspectorResult(
        issues=issues,
        dismissed=[DismissedIssue(flag_id=f, reason="fine") for f in dismissed],
        column_meanings=[],
    )


def planned(operations: list[Operation], skipped: tuple[str, ...] = ()) -> CleaningPlan:
    return CleaningPlan(
        operations=operations,
        skipped=[SkippedIssue(issue_id=i, reason="no") for i in skipped],
    )


def shape(plan: CleaningPlan) -> list[tuple[str, str, str]]:
    return [(o.issue_id, o.op, o.column) for o in plan.operations]


BLANK_KEPT = issue("I1", "F3", "blank")


def test_a_flag_set_aside_with_no_fix_gets_one() -> None:  # county-sales, round 12
    plan = planned([op("I1", "blank_to_missing")], skipped=("F2",))

    fixed, inspected = always_fix(plan, FLAGS, said([BLANK_KEPT], dismissed=("F2",)))

    assert shape(fixed) == ONE_OF_EACH
    assert inspected.dismissed == [] and fixed.skipped == []


def test_the_right_fix_on_a_flag_set_aside_is_taken_over() -> None:  # gapminder, round 11
    plan = planned([op("I1", "blank_to_missing"), op("F2", "trim_whitespace")])

    fixed, inspected = always_fix(plan, FLAGS, said([BLANK_KEPT], dismissed=("F2",)))

    assert shape(fixed) == ONE_OF_EACH and inspected.dismissed == []


def test_the_wrong_fix_on_a_flag_set_aside_is_replaced() -> None:  # gapminder, round 13
    plan = planned([op("F2", "blank_to_missing")], skipped=("I1",))

    fixed, inspected = always_fix(plan, FLAGS, said([BLANK_KEPT], dismissed=("F2",)))

    assert shape(fixed) == ONE_OF_EACH
    assert inspected.dismissed == [] and fixed.skipped == []


def test_a_kept_issue_the_planner_skipped_gets_its_fix() -> None:  # county-sales, round 13
    kept = [issue("I1", "F2", "whitespace"), issue("I2", "F3", "blank")]
    plan = planned([op("I1", "trim_whitespace")], skipped=("I2",))

    fixed, _ = always_fix(plan, FLAGS, said(kept))

    assert shape(fixed) == [
        ("I1", "trim_whitespace", "country"),
        ("C1", "blank_to_missing", "country"),
    ]
    assert fixed.skipped == []


def test_a_fill_on_only_spaces_cells_is_replaced() -> None:  # DeepSeek, county-sales, round 13
    kept = [issue("I3", "F3", "blank"), issue("I6", "F2", "whitespace")]
    plan = planned([op("I3", "fill_missing", method="most_common"), op("I6", "trim_whitespace")])

    fixed, _ = always_fix(plan, FLAGS, said(kept))

    assert shape(fixed) == [
        ("I6", "trim_whitespace", "country"),
        ("C1", "blank_to_missing", "country"),
    ]


def test_there_is_never_a_second_fix_of_one_kind_on_a_column() -> None:
    kept = [
        issue("I1", "F2", "whitespace"),
        issue("I2", "F3", "blank"),
        issue("I3", "", "spelling_variants"),
    ]
    # Two trims and two emptyings, one of them under an issue the Inspector added itself.
    plan = planned(
        [
            op("I1", "trim_whitespace"),
            op("I2", "blank_to_missing"),
            op("I3", "trim_whitespace"),
        ]
    )

    fixed, _ = always_fix(plan, FLAGS, said(kept))
    again, _ = always_fix(
        planned([*plan.operations, op("I4", "blank_to_missing")]), FLAGS, said(kept)
    )

    assert (
        shape(fixed)
        == shape(again)
        == [
            ("I1", "trim_whitespace", "country"),
            ("C1", "blank_to_missing", "country"),
        ]
    )


def test_other_fixes_and_other_set_aside_flags_are_left_alone() -> None:
    flags = [*FLAGS, Flag(id="F4", kind="impossible_value", column="pop", detail="3 negative")]
    plan = planned(
        [
            op("I9", "merge_categories", mapping=[{"old": "UK", "new": "United Kingdom"}]),
            op("F4", "drop_rows_where", "pop", operator="<", value="0"),
        ]
    )

    fixed, inspected = always_fix(
        plan, flags, said([issue("I9", "", "spelling_variants")], dismissed=("F4",))
    )

    assert [(o.issue_id, o.op) for o in fixed.operations] == [
        ("I9", "merge_categories"),
        ("F4", "drop_rows_where"),
        ("C1", "trim_whitespace"),
        ("C2", "blank_to_missing"),
    ]
    assert [d.flag_id for d in inspected.dismissed] == ["F4"]


def test_a_table_with_no_such_flag_gets_nothing() -> None:
    plan = planned([op("I1", "drop_duplicates", "")], skipped=("I2",))
    inspected = said([issue("I1", "F1", "duplicate", "")])

    assert always_fix(plan, [], inspected) == (plan, inspected)


def test_a_re_clean_does_not_ask_about_them_again() -> None:
    old, _ = always_fix(planned([]), FLAGS, said([BLANK_KEPT]))
    new, _ = always_fix(planned([op("F2", "trim_whitespace")]), FLAGS, said([], dismissed=("F2",)))
    impacts = [Impact(issue_id=o.issue_id, count=20, unit="cells", pct=1) for o in new.operations]
    lines = [
        {
            "operation": o,
            "impact": i,
            "decision": {"issue_id": o.issue_id, "approved": True, "source": "auto"},
        }
        for o, i in zip(old.operations, impacts, strict=True)
    ]

    changes = plan_changes([PlannedOperation.model_validate(x) for x in lines], new, impacts)

    assert changes.changed == [] and changes.dropped == []
    assert [(d.issue_id, d.source) for d in changes.kept] == [("C1", "auto"), ("C2", "auto")]


# --- from the file to the report, with a fake Qwen ---

CSV = 'name,qty\n" Ann",1\n"Bob",2\n"   ",-5\n"Cid",4\n'
INSPECTOR = json.dumps(
    {
        "column_meanings": [],
        "issues": [
            {
                "flag_id": "F2",
                "kind": "blank",
                "column": "name",
                "severity": "LOW",
                "explanation": "only spaces",
            }
        ],
        "dismissed": [
            {"flag_id": "F1", "reason": "the spaces are meant"},
            {"flag_id": "F3", "reason": "negative is a return"},
        ],
    }
)


def _planner_reply() -> str:
    base = {
        "operator": "",
        "value": "",
        "method": "",
        "target_type": "",
        "mapping": [],
        "reason": "x",
    }
    return json.dumps(
        {
            "operations": [
                {
                    **base,
                    "issue_id": "I1",
                    "op": "fill_missing",
                    "column": "name",
                    "method": "most_common",
                },
                {
                    **base,
                    "issue_id": "F3",
                    "op": "drop_rows_where",
                    "column": "qty",
                    "operator": "<",
                    "value": "0",
                },
            ],
            "skipped": [{"issue_id": "F1", "reason": "meant"}],
        }
    )


@pytest.fixture
def run(tmp_path: Path) -> dict:
    csv = tmp_path / "in.csv"
    csv.write_text(CSV, encoding="utf-8")
    state: dict = {"csv_path": csv, "question": None}
    llm = {"out_dir": tmp_path, "config": config(), "send": FakeSend(INSPECTOR, _planner_reply())}
    state |= steps.ingest_step(state, out_dir=tmp_path)
    state |= steps.profile_step(state, out_dir=tmp_path)
    state |= steps.rules_step(state)
    state |= steps.inspector_step(state, **llm)
    state |= steps.planner_step(state, **llm)
    state |= steps.measure_step(state)
    return state | {"dir": tmp_path}


def test_the_fixes_run_by_themselves_and_the_negative_flag_still_waits(run: dict) -> None:
    pending, auto = sort_operations(run["plan"], run["impacts"], run["inspected"])

    assert [(p.issue_id, p.restore) for p in pending] == [("F3", True)]
    assert [(d.issue_id, d.approved, d.source) for d in auto] == [
        ("C1", True, "auto"),
        ("C2", True, "auto"),
    ]
    assert runs_alone(run["plan"], run["impacts"], run["inspected"]) == [
        ("Trim spaces in name", "Will trim 1 cell (25.00%)"),
        ("Turn blank name values into missing", "Will blank 1 cell (25.00%)"),
    ]


def test_the_cells_are_cleaned_and_the_report_says_code_did_it(run: dict) -> None:
    pending, auto = sort_operations(run["plan"], run["impacts"], run["inspected"])
    answers = [Decision(issue_id=p.issue_id, approved=False) for p in pending]
    run |= steps.decisions_step(run, pending, auto, answers)
    run |= steps.cleaner_step(run, out_dir=run["dir"])

    cleaned = duckdb.sql(f"SELECT name FROM '{(run['dir'] / 'cleaned.parquet').as_posix()}'")
    assert [r[0] for r in cleaned.fetchall()] == ["Ann", "Bob", None, "Cid"]

    made = {
        "inspected": run["inspected"],
        "plan": run["plan"],
        "decisions": run["decisions"],
        "cleaning": run["cleaning"],
    }
    html = report(run["profile"], run["dir"], impacts=run["impacts"], **made).read_text("utf-8")
    assert html.count("<td>code, always</td>") == 2
    assert "F3: negative is a return" in html and "F1:" not in html
    assert "No fix proposed" not in html

    lines = trail(question=None, insights=None, **made)
    assert [(line.tag, line.text) for line in lines[:3]] == [
        ("AI decided", "Found 1 issue and planned 1 fix"),
        ("Code checked", "Added 2 fixes for spaces that run by themselves"),
        ("You decided", "Approved 0 of 1"),
    ]
    assert lines[0].detail == ["drop rows where qty < 0"]


def test_one_code_fix_is_said_as_one() -> None:
    plan, inspected = always_fix(planned([]), FLAGS[:1], said([]))

    lines = trail(
        question=None, inspected=inspected, plan=plan, decisions=[], cleaning=None, insights=None
    )

    assert lines[1].text == "Added 1 fix for spaces that runs by itself"


def test_a_wrong_fix_under_an_issue_the_inspector_added_is_replaced_too() -> None:
    # Both flags set aside, and the Inspector raises its own issue about the same cells.
    added = issue("I1", "", "blank")
    plan = planned([op("I1", "fill_missing", method="most_common")])

    fixed, _ = always_fix(plan, FLAGS, said([added], dismissed=("F2", "F3")))

    assert shape(fixed) == ONE_OF_EACH
