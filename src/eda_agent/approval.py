"""Approval rules, shared by the CLI, the app and the eval: what runs alone, what waits.

Plain code, no LLM. Code decides which operations are lossless; Qwen never does (ADR-0013).
"""

import re

from eda_agent.schemas import CleaningPlan, Decision, Impact, InspectorResult, Operation, Pending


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


def describe_lost(lost: int, *, past: bool) -> str:
    """'1 value becomes missing' before the answer, '2 values became missing' after it."""
    if past:
        return f"{lost} {'value became' if lost == 1 else 'values became'} missing"
    return f"{lost} {'value becomes' if lost == 1 else 'values become'} missing"


def sort_operations(
    plan: CleaningPlan, impacts: list[Impact], inspected: InspectorResult
) -> tuple[list[Pending], list[Decision]]:
    """Split the plan into (operations waiting for the user, decisions made by code).

    An operation runs by itself only if it is lossless AND its issue was kept. The operation
    for a dismissed issue always waits: approving it also restores the issue.
    """
    by_impact = {i.issue_id: i for i in impacts}
    kept = {i.id: i for i in inspected.issues}
    dismissed = {d.flag_id: d.reason for d in inspected.dismissed}
    pending: list[Pending] = []
    auto: list[Decision] = []
    for operation in plan.operations:
        found = by_impact[operation.issue_id]
        issue = kept.get(operation.issue_id)
        if issue is not None and found.lossless:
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


def approve_all(pending: list[Pending]) -> list[Decision]:
    """What `--yes` does: approve what was proposed, restore nothing."""
    return [Decision(issue_id=p.issue_id, approved=not p.restore, source="--yes") for p in pending]


_ANSWER = re.compile(r"(yes|no|y|n)(?![a-z])[\s:,;.\-]*(.*)", re.IGNORECASE | re.DOTALL)


def parse_answer(text: str) -> tuple[bool, str] | None:
    """Read what the user typed: y/yes or n/no, then an optional note. None means ask again.

    `y`, `yes returns look fine` and `n: not sure` work. An empty line or `maybe` never counts:
    a destructive operation is never approved by default.
    """
    found = _ANSWER.fullmatch(text.strip())
    if found is None:
        return None
    return found.group(1).lower().startswith("y"), found.group(2).strip()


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
