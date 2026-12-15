"""Report: render the profile and the cleaning plan as one HTML file, and save plan.json."""

from collections.abc import Sequence
from pathlib import Path

from jinja2 import Environment, PackageLoader

from eda_agent.approval import describe, describe_impact, describe_lost
from eda_agent.schemas import (
    ChartSpec,
    Claim,
    CleaningLog,
    CleaningPlan,
    Decision,
    Impact,
    InsightResult,
    InspectorResult,
    PlannedOperation,
    Profile,
    SavedInsights,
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
    cleaning: CleaningLog | None = None,
    cleaned_profile: Profile | None = None,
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
        cleaning_rows=_cleaning_rows(cleaning) if cleaning else [],
        cleaning=cleaning,
        compared=_compared(profile, cleaned_profile) if cleaned_profile else [],
        left=_left(cleaning, cleaned_profile) if cleaning and cleaned_profile else [],
        charts=charts,
        claims=claims,
    )
    path.write_text(html, encoding="utf-8")
    return path


def _cleaning_rows(log: CleaningLog) -> list[dict]:
    """One line per operation that ran: what, planned, actual, and how it ended."""
    rows = []
    for o in log.operations:
        if o.status == "undone":
            result = f"undone: {o.check.problem}"
        else:
            result = "⚠ more than planned" if o.more_than_planned else "✓ applied"
            if o.lost:
                result += f", {describe_lost(o.lost, past=True)}"
        rows.append(
            {
                "issue": o.issue_id,
                "what": o.description,
                "planned": f"{o.planned} {o.unit}",
                "actual": f"{o.actual} {o.unit}",
                "result": result,
                "undone": o.status == "undone",
            }
        )
    return rows


def _compared(before: Profile, after: Profile) -> list[dict]:
    """Missing and distinct per column, before and after. Cleaning never adds or drops columns."""
    now = {column.name: column for column in after.columns}
    rows = []
    for old in before.columns:
        new = now[old.name]
        rows.append(
            {
                "name": old.name,
                "missing": f"{old.nulls:,} → {new.nulls:,}",
                "distinct": f"{old.distinct:,} → {new.distinct:,}",
            }
        )
    return rows


def _left(log: CleaningLog, after: Profile) -> list[str]:
    """What the cleaned data still holds that cleaning could not catch."""
    left = []
    if after.duplicate_rows:
        left.append(f"{after.duplicate_rows:,} duplicate rows")
    for o in log.operations:
        if o.status == "applied" and o.lost:
            left.append(f"{describe_lost(o.lost, past=True)} in the convert of {o.column}")
    return left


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


def save_insights(run_dir: Path, question: str | None, charts: int, result: InsightResult) -> Path:
    """Save the tables and every checked claim, kept and dropped (rule 10)."""
    saved = SavedInsights(
        question=question,
        charts=charts,
        tables=result.tables,
        claims=result.checked,
        cannot_answer=result.cannot_answer,
    )
    path = run_dir / "insights.json"
    path.write_text(saved.model_dump_json(indent=2), encoding="utf-8")
    return path
