"""Plan diff for a re-clean (plan rule 9): what keeps its answer, what must be asked, what is gone.

Plain code on made-up plans. Expected values are written by hand. The medians in the fill tests
are plain DuckDB on the sample's cleaned rows: Quantity's median is 3 over all 4,909 rows and 6
once the 1,193 rows with no CustomerID are dropped.
"""

from test_approval import op

from eda_agent.approval import plan_changes
from eda_agent.schemas import CleaningPlan, Decision, Impact, Operation, PlannedOperation


def impact(
    issue_id: str, count: int = 5, *, fill: float | None = None, low: float | None = None,
    high: float | None = None,
) -> Impact:  # fmt: skip
    return Impact(
        issue_id=issue_id, count=count, unit="rows", pct=1.0, fill_value=fill, cap_low=low,
        cap_high=high,
    )  # fmt: skip


def said(issue_id: str, yes: bool = True, note: str = "", source: str = "you") -> Decision:
    return Decision(issue_id=issue_id, approved=yes, note=note, source=source)  # type: ignore[arg-type]


def numbered(operation: Operation, issue_id: str) -> Operation:
    """The same operation under another id, as a new Inspector run would rank it."""
    return operation.model_copy(update={"issue_id": issue_id})


def before(*lines: tuple[Operation, Impact, Decision]) -> list[PlannedOperation]:
    return [PlannedOperation(operation=o, impact=i, decision=d) for o, i, d in lines]


def after(*lines: tuple[Operation, Impact]) -> tuple[CleaningPlan, list[Impact]]:
    return CleaningPlan(operations=[o for o, _ in lines]), [i for _, i in lines]


DROP = op("I1", "drop_rows_where", "Quantity", operator="<", value="0")
DUPES = op("I2", "drop_duplicates")
TRIM = op("I3", "trim_whitespace", "Description")


def old_run() -> list[PlannedOperation]:
    return before(
        (DROP, impact("I1", 40), said("I1", note="returns are not sales")),
        (DUPES, impact("I2", 79), said("I2", source="--yes")),
        (TRIM, impact("I3", 12), said("I3", source="auto")),
    )


# --- the four cases from the todo ---


def test_the_same_plan_asks_nothing_and_keeps_every_decision() -> None:
    plan, impacts = after((DROP, impact("I1", 40)), (DUPES, impact("I2", 79)), (TRIM, impact("I3")))

    changes = plan_changes(old_run(), plan, impacts)

    assert changes.changed == [] and changes.dropped == []
    assert [d.issue_id for d in changes.kept] == ["I1", "I2", "I3"]


def test_a_new_drop_rows_must_be_asked_and_the_rest_keeps_its_answer() -> None:
    new = op("I4", "drop_rows_where", "CustomerID", operator="is_missing")
    plan, impacts = after(
        (DROP, impact("I1", 40)),
        (DUPES, impact("I2", 79)),
        (TRIM, impact("I3")),
        (new, impact("I4", 1193)),
    )

    changes = plan_changes(old_run(), plan, impacts)

    assert changes.changed == [new] and changes.dropped == []
    assert [d.issue_id for d in changes.kept] == ["I1", "I2", "I3"]


def test_a_changed_fixed_fill_value_is_asked_again_and_the_old_one_is_dropped() -> None:
    old = op("I1", "fill_missing", "Quantity", method="fixed", value="5")
    new = op("I1", "fill_missing", "Quantity", method="fixed", value="7")
    plan, impacts = after((new, impact("I1", fill=7)))

    changes = plan_changes(
        before((old, impact("I1", fill=5), said("I1"))), plan, impacts
    )  # fmt: skip

    assert (changes.kept, changes.changed, changes.dropped) == ([], [new], [old])


def test_an_operation_that_is_gone_is_listed_and_nothing_is_asked() -> None:
    plan, impacts = after((DROP, impact("I1", 40)), (TRIM, impact("I3", 12)))

    changes = plan_changes(old_run(), plan, impacts)

    assert changes.changed == [] and changes.dropped == [DUPES]
    assert [d.issue_id for d in changes.kept] == ["I1", "I3"]


# --- matching is on what the operation does ---


def test_new_ids_and_new_reasons_still_match() -> None:
    # The Inspector ran again, so issues were ranked again and Qwen worded its reasons again.
    again = op("I1", "trim_whitespace", "Description", reason="stray spaces")
    plan, impacts = after((again, impact("I1")))

    changes = plan_changes(before((TRIM, impact("I3"), said("I3", source="auto"))), plan, impacts)

    assert changes.changed == [] and changes.dropped == []
    assert changes.kept == [said("I1", source="auto")]  # the answer now has the new id


def test_a_no_stays_a_no_with_its_note() -> None:
    plan, impacts = after((numbered(DROP, "I9"), impact("I9", 40)))
    old = before((DROP, impact("I1", 40), said("I1", yes=False, note="keep the returns")))

    changes = plan_changes(old, plan, impacts)

    assert changes.kept == [said("I9", yes=False, note="keep the returns")]
    assert changes.changed == []


def test_a_different_column_or_setting_is_a_different_operation() -> None:
    other_column = op("I1", "trim_whitespace", "Country")
    other_limit = op("I2", "drop_rows_where", "Quantity", operator="<", value="-5")
    plan, impacts = after((other_column, impact("I1")), (other_limit, impact("I2")))

    changes = plan_changes(old_run(), plan, impacts)

    assert changes.changed == [other_column, other_limit]
    assert changes.kept == [] and changes.dropped == [DROP, DUPES, TRIM]


def test_two_identical_operations_match_one_old_operation_once() -> None:
    first, twin = numbered(TRIM, "I1"), numbered(TRIM, "I2")
    plan, impacts = after((first, impact("I1")), (twin, impact("I2")))

    changes = plan_changes(before((TRIM, impact("I3"), said("I3"))), plan, impacts)

    assert [d.issue_id for d in changes.kept] == ["I1"]
    assert changes.changed == [twin]


def test_merge_pairs_in_another_order_are_asked_again() -> None:
    uk = {"old": "UK", "new": "United Kingdom"}
    eire = {"old": "EIRE", "new": "Ireland"}
    first = op("I1", "merge_categories", "Country", mapping=[uk, eire])
    second = op("I1", "merge_categories", "Country", mapping=[eire, uk])
    plan, impacts = after((second, impact("I1")))

    changes = plan_changes(before((first, impact("I1"), said("I1"))), plan, impacts)

    assert changes.changed == [second] and changes.dropped == [first]  # the safe side


# --- the number code would write, not only the words (user decision, 2026-12-18) ---


def test_a_median_fill_that_would_write_another_number_is_asked_again() -> None:
    fill = op("I1", "fill_missing", "Quantity", method="median")
    plan, impacts = after(
        (fill, impact("I1", fill=6))
    )  # after dropping the rows with no CustomerID

    changes = plan_changes(before((fill, impact("I1", fill=3), said("I1"))), plan, impacts)

    assert (changes.kept, changes.changed, changes.dropped) == ([], [fill], [fill])


def test_a_median_fill_that_writes_the_same_number_keeps_its_answer() -> None:
    fill = op("I1", "fill_missing", "Quantity", method="median")
    plan, impacts = after((fill, impact("I1", count=900, fill=3)))  # fewer rows, same median

    changes = plan_changes(
        before((fill, impact("I1", count=1200, fill=3), said("I1"))), plan, impacts
    )

    assert changes.kept == [said("I1")] and changes.changed == [] and changes.dropped == []


def test_new_cap_limits_are_asked_again() -> None:
    cap = op("I1", "cap_outliers", "Quantity", method="iqr")
    plan, impacts = after((cap, impact("I1", low=-17.0, high=31.0)))

    changes = plan_changes(
        before((cap, impact("I1", low=-16.0, high=30.0), said("I1"))), plan, impacts
    )

    assert changes.changed == [cap] and changes.kept == []


def test_the_same_cap_limits_keep_their_answer() -> None:
    cap = op("I1", "cap_outliers", "Quantity", method="iqr")
    plan, impacts = after((cap, impact("I1", 30, low=-16.0, high=30.0)))

    changes = plan_changes(
        before((cap, impact("I1", 50, low=-16.0, high=30.0), said("I1"))), plan, impacts
    )

    assert changes.kept == [said("I1")] and changes.changed == []


# --- the edges ---


def test_with_no_old_plan_every_operation_is_new() -> None:
    plan, impacts = after((DROP, impact("I1")), (TRIM, impact("I2")))

    changes = plan_changes([], plan, impacts)

    assert (changes.kept, changes.changed, changes.dropped) == ([], [DROP, TRIM], [])


def test_with_an_empty_new_plan_every_old_operation_is_dropped() -> None:
    changes = plan_changes(old_run(), CleaningPlan(), [])

    assert (changes.kept, changes.changed, changes.dropped) == ([], [], [DROP, DUPES, TRIM])


def test_every_list_follows_its_plan_order() -> None:
    plan, impacts = after(
        (numbered(TRIM, "I1"), impact("I1")),
        (numbered(DROP, "I2"), impact("I2")),
        (numbered(DUPES, "I3"), impact("I3")),
    )

    changes = plan_changes(old_run(), plan, impacts)

    assert [d.issue_id for d in changes.kept] == ["I1", "I2", "I3"]
    assert [d.source for d in changes.kept] == ["auto", "you", "--yes"]
