"""Report: one row per column, honest placeholders, and user text never becomes HTML."""

import json
from pathlib import Path

from eda_agent.schemas import (
    CellCheck,
    CleanedOperation,
    CleaningLog,
    CleaningPlan,
    ColumnProfile,
    Decision,
    DismissedIssue,
    Impact,
    InspectorResult,
    Operation,
    Profile,
    RankedIssue,
    SavedPlan,
    SkippedIssue,
)
from eda_agent.stages.report import report, write_plan

PROFILE = Profile(
    rows=5000,
    duplicate_rows=79,
    columns=[
        ColumnProfile(
            name="UnitPrice",
            dtype="DOUBLE",
            nulls=0,
            null_pct=0.0,
            distinct=135,
            min=0.0,
            max=607.49,
            mean=3.792314,
        ),
        ColumnProfile(
            name="<script>alert(1)</script>", dtype="VARCHAR", nulls=12, null_pct=0.24, distinct=7
        ),
    ],
)


def render(tmp_path: Path) -> str:
    path = report(PROFILE, tmp_path)
    assert path == tmp_path / "report.html"
    return path.read_text(encoding="utf-8")


def test_report_has_table_totals_and_one_row_per_column(tmp_path: Path) -> None:
    html = render(tmp_path)

    assert "5,000 rows" in html
    assert "2 columns" in html
    assert "79 duplicate rows" in html
    assert html.count('<th scope="row">') == 2
    # 0.0 is a real minimum, not a blank; the mean is rounded.
    assert "<td>0.0</td><td>607.49</td><td>3.79</td>" in html
    assert "<td></td><td></td><td></td>" in html


def test_unbuilt_sections_say_so(tmp_path: Path) -> None:
    html = render(tmp_path)

    for section in ("Issues", "Cleaning plan", "Charts", "Insights"):
        assert f"<h2>{section}</h2>" in html
    assert html.count("Not built yet") == 2
    assert "No issues found." in html
    assert "No operations proposed." in html


def test_column_names_are_shown_as_text(tmp_path: Path) -> None:
    html = render(tmp_path)

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def operation(issue_id: str, op: str, column: str = "", **fields: object) -> Operation:
    base = {
        "issue_id": issue_id,
        "op": op,
        "column": column,
        "operator": "",
        "value": "",
        "method": "",
        "target_type": "",
        "mapping": [],
        "reason": "because",
    }
    return Operation.model_validate({**base, **fields})


INSPECTED = InspectorResult(
    issues=[
        RankedIssue(
            id="I1",
            flag_id="F1",
            kind="duplicate",
            column="",
            severity="HIGH",
            explanation="Repeated rows count some sales twice.",
        ),
        RankedIssue(
            id="I2",
            flag_id="F3",
            kind="whitespace",
            column="Description",
            severity="LOW",
            explanation="Extra <b>spaces</b> split one product in two.",
        ),
    ],
    dismissed=[DismissedIssue(flag_id="F4", reason="A negative quantity is a return.")],
    column_meanings=[],
)
PLAN = CleaningPlan(
    operations=[
        operation("I1", "drop_duplicates"),
        operation("I2", "trim_whitespace", "Description"),
        operation("F4", "drop_rows_where", "Quantity", operator="<", value="0"),
    ]
)
IMPACTS = [
    Impact(issue_id="I1", count=79, unit="rows", pct=1.58),
    Impact(issue_id="I2", count=962, unit="cells", pct=19.24, lossless=True),
    Impact(issue_id="F4", count=72, unit="rows", pct=1.44),
]
YES = [
    Decision(issue_id="I1", approved=True, source="--yes"),
    Decision(issue_id="I2", approved=True, source="auto"),
    Decision(issue_id="F4", approved=False, source="--yes"),
]


def render_plan(tmp_path: Path, decisions: list[Decision], question: str | None = None) -> str:
    path = report(
        PROFILE,
        tmp_path,
        question=question,
        inspected=INSPECTED,
        plan=PLAN,
        impacts=IMPACTS,
        decisions=decisions,
    )
    return path.read_text(encoding="utf-8")


def test_issues_show_their_label_and_dismissed_ones_show_the_reason(tmp_path: Path) -> None:
    html = render_plan(tmp_path, YES)

    assert (
        "<td>I1</td><td>HIGH</td><td>(whole table)</td><td>duplicate</td>"
        "<td>Repeated rows count some sales twice.</td>"
    ) in html
    assert "<td>I2</td><td>LOW</td><td>Description</td><td>whitespace</td>" in html
    assert "F4: A negative quantity is a return." in html
    assert "Not built yet (milestone 3)" not in html


def test_each_operation_shows_its_size_and_how_it_was_decided(tmp_path: Path) -> None:
    html = render_plan(tmp_path, YES)

    assert (
        "<td>I1</td><td>drop duplicate rows</td><td>79 rows (1.58%)</td>"
        "<td>approved</td><td>--yes</td><td></td>"
    ) in html
    assert (
        "<td>I2</td><td>trim spaces in Description</td><td>962 cells (19.24%)</td>"
        "<td>approved</td><td>code, lossless</td>"
    ) in html
    assert (
        "<td>F4</td><td>drop rows where Quantity &lt; 0</td><td>72 rows (1.44%)</td>"
        "<td>stays dismissed</td><td>--yes</td>"
    ) in html


def test_a_restored_issue_shows_your_note(tmp_path: Path) -> None:
    mine = [
        YES[0],
        YES[1],
        Decision(issue_id="F4", approved=True, note="returns <script> are real", source="you"),
    ]

    html = render_plan(tmp_path, mine, question="which <i>countries</i> buy the most?")

    assert (
        "<td>restored and approved</td><td>you</td><td>returns &lt;script&gt; are real</td>"
    ) in html
    assert "which &lt;i&gt;countries&lt;/i&gt; buy the most?" in html
    assert "answered after cleaning" in html
    assert "<script>" not in html and "<i>" not in html


def test_a_no_from_you_shows_not_approved_and_the_note(tmp_path: Path) -> None:
    mine = [
        Decision(issue_id="I1", approved=False, note="keep them", source="you"),
        *YES[1:],
    ]

    html = render_plan(tmp_path, mine)

    assert "<td>not approved</td><td>you</td><td>keep them</td>" in html


def test_without_a_question_the_report_does_not_mention_one(tmp_path: Path) -> None:
    assert "Your question" not in render_plan(tmp_path, YES)


def test_plan_json_holds_operations_with_size_decision_and_note(tmp_path: Path) -> None:
    mine = [YES[0], YES[1], Decision(issue_id="F4", approved=True, note="ok", source="you")]

    path = write_plan(tmp_path, "which countries?", PLAN, IMPACTS, mine)

    assert path == tmp_path / "plan.json"
    saved = SavedPlan.model_validate_json(path.read_text(encoding="utf-8"))
    assert saved.question == "which countries?"
    assert [
        (o.operation.issue_id, o.impact.count, o.decision.approved) for o in saved.operations
    ] == [
        ("I1", 79, True),
        ("I2", 962, True),
        ("F4", 72, True),
    ]
    assert json.loads(path.read_text(encoding="utf-8"))["operations"][2]["decision"] == {
        "issue_id": "F4",
        "approved": True,
        "note": "ok",
        "source": "you",
    }


def test_plan_json_is_written_even_when_nothing_is_proposed(tmp_path: Path) -> None:
    path = write_plan(tmp_path, None, CleaningPlan(), [], [])

    assert json.loads(path.read_text(encoding="utf-8")) == {"question": None, "operations": []}


def test_issues_with_no_fix_show_the_planner_reason(tmp_path: Path) -> None:
    plan = PLAN.model_copy(
        update={
            "skipped": [
                SkippedIssue(issue_id="I9", reason="An id: never invent one."),
                SkippedIssue(issue_id="I8", reason="Needs <b>a human</b>."),
            ]
        }
    )

    path = report(PROFILE, tmp_path, inspected=INSPECTED, plan=plan, impacts=IMPACTS, decisions=YES)

    html = path.read_text(encoding="utf-8")
    assert "<h3>No fix proposed</h3>" in html
    assert "<li>I9: An id: never invent one.</li>" in html
    assert "<li>I8: Needs &lt;b&gt;a human&lt;/b&gt;.</li>" in html


def test_no_fix_heading_is_left_out_when_every_issue_has_one(tmp_path: Path) -> None:
    assert "No fix proposed" not in render_plan(tmp_path, YES)


# --- the Cleaning section (T7) ---


def cleaned_op(issue: str, what: str, planned: int, actual: int, **fields: object):
    unit = "rows" if "rows" in what else "cells"
    return CleanedOperation(
        issue_id=issue,
        description=what,
        unit=unit,
        planned=planned,
        actual=actual,
        check=fields.pop("check", CellCheck()),
        **fields,
    )


LOG = CleaningLog(
    rows_before=5000,
    rows_after=4909,
    operations=[
        cleaned_op("I2", "trim spaces in Description", 962, 962),
        cleaned_op("I1", "drop duplicate rows", 79, 79),
        cleaned_op("I5", "drop rows where Quantity < 0", 1, 3, more_than_planned=True),
        cleaned_op(
            "I6",
            "convert Quantity to integer",
            4900,
            4900,
            column="Quantity",
            lost=2,
        ),
        cleaned_op(
            "I7",
            "trim spaces in <b>Country</b>",
            10,
            12,
            status="undone",
            check=CellCheck(in_scope=False, problem="changed other columns (Quantity: 4) <script>"),
        ),
    ],
)
CLEANED = Profile(
    rows=4909,
    duplicate_rows=0,
    columns=[
        ColumnProfile(name="UnitPrice", dtype="DOUBLE", nulls=0, null_pct=0.0, distinct=130),
        ColumnProfile(
            name="<script>alert(1)</script>", dtype="VARCHAR", nulls=0, null_pct=0.0, distinct=7
        ),
    ],
)


def render_cleaning(tmp_path: Path, log: CleaningLog = LOG, cleaned: Profile = CLEANED) -> str:
    path = report(PROFILE, tmp_path, cleaning=log, cleaned_profile=cleaned)
    return path.read_text(encoding="utf-8")


def test_the_cleaning_section_shows_planned_and_actual_for_each_operation(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert "<h2>Cleaning</h2>" in html
    assert "5,000 rows → 4,909 rows" in html
    assert (
        "<td>I2</td><td>trim spaces in Description</td><td>962 cells</td><td>962 cells</td>"
        "<td>✓ applied</td>"
    ) in html
    assert "<td>I1</td><td>drop duplicate rows</td><td>79 rows</td><td>79 rows</td>" in html


def test_more_than_planned_is_marked_but_stays_applied(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert (
        "<td>I5</td><td>drop rows where Quantity &lt; 0</td><td>1 rows</td><td>3 rows</td>"
        "<td>⚠ more than planned</td>"
    ) in html


def test_an_undone_operation_shows_the_reason_in_red(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert '<tr class="undone">' in html
    assert "undone: changed other columns (Quantity: 4) &lt;script&gt;" in html
    assert "<b>Country</b>" not in html and "<script>" not in html.replace(
        "<script>alert(1)</script>", ""
    )


def test_a_convert_says_how_many_values_became_missing(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert "<td>✓ applied, 2 values became missing</td>" in html


def test_the_before_and_after_table_shows_missing_and_distinct_per_column(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert '<th scope="row">UnitPrice</th><td>0 → 0</td><td>135 → 130</td>' in html
    assert (
        '<th scope="row">&lt;script&gt;alert(1)&lt;/script&gt;</th><td>12 → 0</td><td>7 → 7</td>'
    ) in html


def test_what_is_left_after_cleaning_is_listed(tmp_path: Path) -> None:
    left = CLEANED.model_copy(update={"duplicate_rows": 3})

    html = render_cleaning(tmp_path, cleaned=left)

    assert "<h3>Left after cleaning</h3>" in html
    assert "3 duplicate rows" in html
    assert "2 values became missing in the convert of Quantity" in html


def test_a_column_name_with_to_in_it_is_named_whole(tmp_path: Path) -> None:
    log = CleaningLog(
        rows_before=5000,
        rows_after=5000,
        operations=[
            cleaned_op("I1", "convert Ship to to integer", 10, 10, column="Ship to", lost=1),
        ],
    )

    html = render_cleaning(tmp_path, log=log)

    assert "1 value became missing in the convert of Ship to" in html
    assert "convert of Ship<" not in html


def test_nothing_is_left_when_cleaning_is_complete(tmp_path: Path) -> None:
    clean_log = CleaningLog(
        rows_before=5000,
        rows_after=4909,
        operations=[cleaned_op("I1", "drop duplicate rows", 79, 79)],
    )

    html = render_cleaning(tmp_path, log=clean_log)

    assert "Left after cleaning" not in html


def test_without_cleaning_the_report_has_no_cleaning_section(tmp_path: Path) -> None:
    assert "<h2>Cleaning</h2>" not in render(tmp_path)
