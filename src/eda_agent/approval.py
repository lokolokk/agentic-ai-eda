"""Approval rules, shared by the CLI, the app and the eval: what runs alone, what waits.

Plain code, no LLM. Code decides which operations are lossless; Qwen never does (ADR-0013).
"""

import re
from collections.abc import Collection
from decimal import Decimal
from typing import NamedTuple

from eda_agent.schemas import (
    CONDITION_OPERATIONS,
    CleaningPlan,
    Decision,
    Impact,
    InspectorResult,
    Operation,
    Pending,
    PlannedOperation,
    RedoAsk,
    code_fix,
)


def describe(operation: Operation) -> str:
    """The operation in plain words, for a prompt."""
    column = operation.column
    match operation.op:
        case "drop_duplicates":
            return "drop duplicate rows"
        case "drop_rows_where":
            if operation.operator == "is_missing":
                return f"drop rows where {column} is missing"
            return f"drop rows where {column} {operation.operator} {operation.value}"
        case "empty_cells_where":
            return f"empty {column} cells where {column} {operation.operator} {operation.value}"
        case "trim_whitespace":
            return f"trim spaces in {column}"
        case "blank_to_missing":
            return f"turn blank {column} values into missing"
        case "parse_type":
            return f"convert {column} to {operation.target_type}"
        case "fill_missing":
            how = operation.value if operation.method == "fixed" else operation.method
            return f"fill missing {column} with {how}"
        case "merge_categories":
            return f"merge {len(operation.mapping)} spellings in {column}"
        case "cap_outliers":
            return f"cap outliers in {column} ({operation.method})"


def describe_impact(impact: Impact) -> str:
    """How much an operation touches: '79 rows (1.58%)', plus a detail like 'limits 1 to 9'.

    A type change that cannot convert some values adds '1 value becomes missing (0.02%)'.
    """
    size = f"{impact.count} {impact.unit} ({impact.pct:.2f}%)"
    if impact.detail:
        size = f"{size}, {impact.detail}"
    if impact.lost:
        # The share is of the cells being converted, so "40%" says how much of the column is lost.
        share = 100 * impact.lost / impact.count
        size = f"{size}, {describe_lost(impact.lost, past=False)} ({share:.2f}%)"
    return size


def action_text(p: Pending) -> str:
    """What a waiting operation does and how much it touches, as one line."""
    action = describe(p.operation)
    if p.operation.op == "drop_duplicates":
        action = f"drop {p.impact.count} duplicate rows"
    return f"{action}   -> {describe_impact(p.impact)}"


_VERBS = {
    "drop_duplicates": "remove",
    "drop_rows_where": "remove",
    "empty_cells_where": "empty",
    "trim_whitespace": "trim",
    "blank_to_missing": "blank",
    "parse_type": "convert",
    "fill_missing": "fill",
    "merge_categories": "merge",
    "cap_outliers": "cap",
}


def fix_title(operation: Operation, impact: Impact) -> str:
    """The app's heading for one fix: 'Drop 79 duplicate rows'."""
    words = describe(operation)
    if operation.op == "drop_duplicates":
        words = f"drop {impact.count} duplicate row{'' if impact.count == 1 else 's'}"
    return words[0].upper() + words[1:]  # not capitalize(): that would lower the column names


def impact_line(operation: Operation, impact: Impact, *, by_itself: bool = False) -> str:
    """'Would remove 79 rows (1.58%)' before the answer; 'Will ...' for a fix nobody is asked."""
    size = describe_impact(impact)
    if impact.count == 1:
        size = size.replace(f"1 {impact.unit} ", f"1 {impact.unit.removesuffix('s')} ", 1)
    return f"{'Will' if by_itself else 'Would'} {_VERBS[operation.op]} {size}"


def runs_alone(
    plan: CleaningPlan, impacts: list[Impact], inspected: InspectorResult
) -> list[tuple[str, str]]:
    """(title, what it touches) for each fix that needs no answer, in plan order."""
    _, auto = sort_operations(plan, impacts, inspected)
    wanted = {d.issue_id for d in auto}
    by_id = {i.issue_id: i for i in impacts}
    return [
        (fix_title(o, by_id[o.issue_id]), impact_line(o, by_id[o.issue_id], by_itself=True))
        for o in plan.operations
        if o.issue_id in wanted
    ]


def redo_lines(ask: RedoAsk) -> list[str]:
    """What `y` would change, in code's words: the steps to approve, the ones that run alone, and
    the ones no longer planned (the rows they dropped before are kept)."""
    lines = ["This needs different cleaning:"]
    lines += [f"  new: {describe(p.operation)} -> {describe_impact(p.impact)}" for p in ask.pending]
    lines += [f"  also, by itself: {describe(op)}" for op in ask.also_runs]
    lines += [f"  no longer planned: {describe(op)}" for op in ask.dropped]
    return lines


def describe_lost(lost: int, *, past: bool) -> str:
    """'1 value becomes missing' before the answer, '2 values became missing' after it."""
    if past:
        return f"{lost} {'value became' if lost == 1 else 'values became'} missing"
    return f"{lost} {'value becomes' if lost == 1 else 'values become'} missing"


def sort_operations(
    plan: CleaningPlan, impacts: list[Impact], inspected: InspectorResult
) -> tuple[list[Pending], list[Decision]]:
    """Split the plan into (operations waiting for the user, decisions made by code).

    An operation runs by itself if code added it (`stages/always.py`), or if it is lossless AND
    its issue was kept. The operation for a dismissed issue always waits: approving it also
    restores the issue.
    """
    by_impact = {i.issue_id: i for i in impacts}
    kept = {i.id: i for i in inspected.issues}
    dismissed = {d.flag_id: d.reason for d in inspected.dismissed}
    pending: list[Pending] = []
    auto: list[Decision] = []
    for operation in plan.operations:
        found = by_impact[operation.issue_id]
        issue = kept.get(operation.issue_id)
        if code_fix(operation.issue_id) or (issue is not None and found.lossless):
            auto.append(Decision(issue_id=operation.issue_id, approved=True, source="auto"))
            continue
        pending.append(
            Pending(
                issue_id=operation.issue_id,
                operation=operation,
                impact=found,
                severity=issue.severity if issue else "",
                explanation=issue.explanation if issue else dismissed[operation.issue_id],
                restore=issue is None,
            )
        )
    return pending, auto


class PlanChanges(NamedTuple):
    """What a re-clean changed against the plan the user already answered (plan rule 9)."""

    kept: list[Decision]  # old answers, re-keyed to the new plan's ids, in the new plan's order
    changed: list[Operation]  # new operations and changed ones, in the new plan's order
    dropped: list[Operation]  # old operations the new plan no longer has, in the old order


def plan_changes(
    old: list[PlannedOperation],
    new_plan: CleaningPlan,
    new_impacts: list[Impact],
    numbers: Collection[str] = (),
) -> PlanChanges:
    """Compare a new plan with the old `plan.json` lines. Plain code, no LLM.

    An operation keeps its answer when it does the same thing: same kind, column and settings, and
    code would write the same numbers (a fill value or cap limits that code computes from the data
    can change when the data changes; the user approved the number, so a new number is asked
    again). Ids and reasons are ignored: a new Inspector run ranks issues and words reasons anew.
    Counts of rows do not matter either. Anything else is `changed`, and the old one is `dropped`.
    The pairs of a merge compare in order; asking again is the safe side. Matching is one to one.
    `numbers` names the number columns: a condition on one compares its value as a number.

    This does not say which changed operations wait for the user: `sort_operations` does that
    (lossless ones run alone; it needs the new impacts and the new Inspector result).
    """
    left = [(_key(line.operation, line.impact, numbers), line) for line in old]
    by_id = {i.issue_id: i for i in new_impacts}
    kept: list[Decision] = []
    changed: list[Operation] = []
    for operation in new_plan.operations:
        key = _key(operation, by_id.get(operation.issue_id), numbers)
        found = next((n for n, (k, _) in enumerate(left) if k == key), None)
        if found is None:
            changed.append(operation)
            continue
        _, line = left.pop(found)
        kept.append(line.decision.model_copy(update={"issue_id": operation.issue_id}))
    return PlanChanges(kept, changed, [line.operation for _, line in left])


def _key(operation: Operation, impact: Impact | None, numbers: Collection[str]) -> tuple:
    """What an operation does: its settings, and the numbers code computed for it."""
    value: str | Decimal = operation.value
    # On a number column "0" and "0.0" are one condition; in text they are two values. Decimal,
    # not float: two long whole numbers must not become one.
    if operation.op in CONDITION_OPERATIONS and operation.column in numbers and value:
        value = Decimal(value)
    computed = (impact.fill_value, impact.cap_low, impact.cap_high) if impact else None
    return (
        operation.op,
        operation.column,
        operation.operator,
        value,
        operation.method,
        operation.target_type,
        tuple((pair.old, pair.new) for pair in operation.mapping),
        computed,
    )


def approve_all(pending: list[Pending]) -> list[Decision]:
    """What `--yes` does: approve what was proposed, restore nothing."""
    return [Decision(issue_id=p.issue_id, approved=not p.restore, source="--yes") for p in pending]


# The answer word ends the text or is followed by a separator: `y/n` is not an answer.
_ANSWER = re.compile(r"(yes|no|y|n)(?:\Z|[\s:,;.\-]+(.*))", re.IGNORECASE | re.DOTALL)
_BARE = {"y", "n", "yes", "no"}


def parse_answer(text: str) -> tuple[bool, str] | None:
    """Read what the user typed: y/yes or n/no, then an optional note. None means ask again.

    `y`, `yes returns look fine` and `n: not sure` work. An empty line or `maybe` never counts:
    a destructive operation is never approved by default. Neither does an answer that says both
    (`y/n`, `y n`, `yes or no`): it is the prompt's hint typed back, not a choice.
    """
    found = _ANSWER.fullmatch(text.strip())
    if found is None:
        return None
    note = (found.group(2) or "").strip()
    if note.lstrip("/ ").lower() in _BARE | {"or no", "or n"}:
        return None
    return found.group(1).lower().startswith("y"), note


def check_answers(pending: list[Pending], answers: list[Decision]) -> None:
    """Every pending operation needs exactly one answer. Answers come from outside the graph."""
    wanted = [p.issue_id for p in pending]
    given = [a.issue_id for a in answers]
    problems = [
        f"{a.issue_id} is marked auto: only code decides that"
        for a in answers
        if a.source == "auto"
    ]
    problems += [f"{i} has no answer" for i in wanted if i not in given]
    problems += [f"{i} is not waiting for an answer" for i in sorted(set(given) - set(wanted))]
    problems += [
        f"{i} is answered twice"
        for i in sorted(set(wanted) & {g for g in given if given.count(g) > 1})
    ]
    if problems:
        raise ValueError("; ".join(problems))
