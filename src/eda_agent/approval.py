"""Approval rules, shared by the CLI, the app and the eval: what runs alone, what waits.

Plain code, no LLM. Code decides which operations are lossless; Qwen never does (ADR-0013).
"""

import re

from eda_agent.schemas import CleaningPlan, Decision, Impact, InspectorResult, Pending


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
