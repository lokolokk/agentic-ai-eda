"""Report: render the profile and the cleaning plan as one HTML file, and save plan.json."""

from collections.abc import Sequence
from pathlib import Path

from jinja2 import Environment, PackageLoader

from eda_agent.approval import describe, describe_impact
from eda_agent.schemas import (
    ChartSpec,
    Claim,
    CleaningPlan,
    Decision,
    Impact,
    InspectorResult,
    PlannedOperation,
    Profile,
    SavedPlan,
)

# autoescape=True, not select_autoescape: that one ignores files ending in .j2.
TEMPLATES = Environment(loader=PackageLoader("eda_agent"), autoescape=True)


def _how(decision: Decision, *, was_dismissed: bool) -> str:
    if decision.approved:
        return "restored and approved" if was_dismissed else "approved"
    return "stays dismissed" if was_dismissed else "not approved"


def _by(decision: Decision) -> str:
    return "code, lossless" if decision.source == "auto" else decision.source


def report(
    profile: Profile,
    run_dir: Path,
    *,
    question: str | None = None,
    inspected: InspectorResult | None = None,
    plan: CleaningPlan | None = None,
    impacts: Sequence[Impact] = (),
    decisions: Sequence[Decision] = (),
    charts: Sequence[ChartSpec] = (),
    claims: Sequence[Claim] = (),
) -> Path:
    dismissed = {d.flag_id for d in inspected.dismissed} if inspected else set()
    size = {i.issue_id: describe_impact(i) for i in impacts}
    decided = {d.issue_id: d for d in decisions}
    rows = [
        {
            "issue": op.issue_id,
            "what": describe(op),
            "size": size.get(op.issue_id, ""),
            "how": _how(decided[op.issue_id], was_dismissed=op.issue_id in dismissed),
            "by": _by(decided[op.issue_id]),
            "note": decided[op.issue_id].note,
        }
        for op in (plan.operations if plan else [])
        if op.issue_id in decided
    ]
    path = run_dir / "report.html"
    html = TEMPLATES.get_template("report.html.j2").render(
        profile=profile,
        question=question,
        inspected=inspected,
        rows=rows,
        skipped=plan.skipped if plan else [],
        charts=charts,
        claims=claims,
    )
    path.write_text(html, encoding="utf-8")
    return path


def write_plan(
    run_dir: Path,
    question: str | None,
    plan: CleaningPlan,
    impacts: Sequence[Impact],
    decisions: Sequence[Decision],
) -> Path:
    """Save what was proposed and decided. Always written, even with no operations."""
    found = {i.issue_id: i for i in impacts}
    decided = {d.issue_id: d for d in decisions}
    saved = SavedPlan(
        question=question,
        operations=[
            PlannedOperation(operation=op, impact=found[op.issue_id], decision=decided[op.issue_id])
            for op in plan.operations
        ],
    )
    path = run_dir / "plan.json"
    path.write_text(saved.model_dump_json(indent=2), encoding="utf-8")
    return path
