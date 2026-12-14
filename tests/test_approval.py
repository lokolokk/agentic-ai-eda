"""Approval rules: code decides what runs by itself and what waits for the user."""

import pytest

from eda_agent.approval import (
    approve_all,
    check_answers,
    describe_impact,
    parse_answer,
    sort_operations,
)
from eda_agent.schemas import (
    CleaningPlan,
    Decision,
    DismissedIssue,
    Impact,
    InspectorResult,
    Operation,
    RankedIssue,
)


def op(issue_id: str, name: str, column: str = "", **fields: object) -> Operation:
    base = {
        "issue_id": issue_id,
        "op": name,
        "column": column,
        "operator": "",
        "value": "",
        "method": "",
        "target_type": "",
        "mapping": [],
        "reason": "because",
    }
    return Operation.model_validate({**base, **fields})


def impact(issue_id: str, *, lossless: bool, count: int = 5) -> Impact:
    return Impact(issue_id=issue_id, count=count, unit="rows", pct=1.0, lossless=lossless)


INSPECTED = InspectorResult(
    issues=[
        RankedIssue(
            id="I1",
            flag_id="F1",
            kind="duplicate",
            column="",
            severity="HIGH",
            explanation="inflates totals",
        ),
        RankedIssue(
            id="I2",
            flag_id="F2",
            kind="whitespace",
            column="Description",
            severity="LOW",
            explanation="spaces",
        ),
    ],
    dismissed=[
        DismissedIssue(flag_id="F3", reason="returns"),
        DismissedIssue(flag_id="F4", reason="padding is harmless"),
    ],
    column_meanings=[],
)
PLAN = CleaningPlan(
    operations=[
        op("I1", "drop_duplicates"),
        op("I2", "trim_whitespace", "Description"),
        op("F3", "drop_rows_where", "Quantity", operator="<", value="0"),
        op("F4", "trim_whitespace", "Country"),
    ]
)
IMPACTS = [
    impact("I1", lossless=False),
    impact("I2", lossless=True),
    impact("F3", lossless=False),
    impact("F4", lossless=True),
]


def test_a_lossless_operation_for_a_kept_issue_runs_by_itself() -> None:
    _, auto = sort_operations(PLAN, IMPACTS, INSPECTED)

    assert auto == [Decision(issue_id="I2", approved=True, source="auto")]


def test_destructive_operations_and_dismissed_issues_wait_for_the_user() -> None:
    pending, _ = sort_operations(PLAN, IMPACTS, INSPECTED)

    # F4 is lossless, but its issue was dismissed: restoring it is still the user's call.
    assert [(p.issue_id, p.restore) for p in pending] == [
        ("I1", False),
        ("F3", True),
        ("F4", True),
    ]


def test_a_pending_operation_carries_what_the_prompt_shows() -> None:
    pending, _ = sort_operations(PLAN, IMPACTS, INSPECTED)
    kept, dismissed, _ = pending

    assert (kept.severity, kept.explanation) == ("HIGH", "inflates totals")
    assert kept.operation.op == "drop_duplicates" and kept.impact.count == 5
    assert (dismissed.severity, dismissed.explanation) == ("", "returns")


def test_nothing_pending_when_everything_is_lossless_and_kept() -> None:
    plan = CleaningPlan(operations=[PLAN.operations[1]])

    pending, auto = sort_operations(plan, [IMPACTS[1]], INSPECTED)

    assert pending == [] and [d.issue_id for d in auto] == ["I2"]


def test_yes_approves_what_was_proposed_and_restores_nothing() -> None:
    pending, _ = sort_operations(PLAN, IMPACTS, INSPECTED)

    decisions = approve_all(pending)

    assert [(d.issue_id, d.approved, d.source) for d in decisions] == [
        ("I1", True, "--yes"),
        ("F3", False, "--yes"),
        ("F4", False, "--yes"),
    ]


def test_every_pending_operation_needs_exactly_one_answer() -> None:
    pending, _ = sort_operations(PLAN, IMPACTS, INSPECTED)
    answers = approve_all(pending)

    check_answers(pending, answers)  # fine
    with pytest.raises(ValueError, match="F3"):
        check_answers(pending, answers[:1] + answers[2:])
    with pytest.raises(ValueError, match="I9"):
        check_answers(pending, [*answers, Decision(issue_id="I9", approved=True)])
    with pytest.raises(ValueError, match="I1"):
        check_answers(pending, [*answers, answers[0]])


@pytest.mark.parametrize(
    ("typed", "approved", "note"),
    [
        ("y", True, ""),
        ("Y", True, ""),
        ("yes", True, ""),
        ("  n  ", False, ""),
        ("no", False, ""),
        ("n not sure", False, "not sure"),
        ("n: returns are real", False, "returns are real"),
        ("YES, looks right", True, "looks right"),
    ],
)
def test_an_answer_starts_with_y_or_n_and_the_rest_is_the_note(
    typed: str, approved: bool, note: str
) -> None:
    assert parse_answer(typed) == (approved, note)


@pytest.mark.parametrize("typed", ["", "   ", "maybe", "nope", "yep", "?", "1"])
def test_anything_else_is_not_an_answer(typed: str) -> None:
    assert parse_answer(typed) is None


def test_answers_cannot_claim_to_be_auto_decisions() -> None:
    pending, _ = sort_operations(PLAN, IMPACTS, INSPECTED)
    answers = approve_all(pending)
    answers[0] = answers[0].model_copy(update={"source": "auto"})

    with pytest.raises(ValueError, match="I1.*auto"):
        check_answers(pending, answers)


def test_the_size_line_says_how_many_values_a_type_change_turns_into_missing() -> None:
    lossy = Impact(issue_id="I1", count=5000, unit="cells", pct=100.0, lost=1)
    heavy = Impact(issue_id="I2", count=5, unit="cells", pct=0.1, lost=2)
    clean = Impact(issue_id="I3", count=5000, unit="cells", pct=100.0)

    assert describe_impact(lossy) == "5000 cells (100.00%), 1 value becomes missing (0.02%)"
    assert describe_impact(heavy).endswith("2 values become missing (40.00%)")
    assert describe_impact(clean) == "5000 cells (100.00%)"
