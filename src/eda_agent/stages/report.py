"""Report: render the profile and the cleaning plan as one HTML file, and save plan.json."""

import os
from collections.abc import Sequence
from pathlib import Path

from jinja2 import Environment, PackageLoader
from plotly.offline import get_plotlyjs_version

from eda_agent.approval import describe, describe_impact, describe_lost
from eda_agent.schemas import (
    CheckedClaim,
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
    TotalsTable,
    code_fix,
)
from eda_agent.stages.before_after import before_after
from eda_agent.stages.check import show
from eda_agent.stages.draw import PLOTLY_JS, draw
from eda_agent.stages.mask import HIDDEN
from eda_agent.stages.trail import trail
from eda_agent.stages.worth import worth

# autoescape=True, not select_autoescape: that one ignores files ending in .j2.
TEMPLATES = Environment(loader=PackageLoader("eda_agent"), autoescape=True)


def _how(decision: Decision, *, was_dismissed: bool) -> str:
    if decision.approved:
        return "restored and approved" if was_dismissed else "approved"
    return "stays dismissed" if was_dismissed else "not approved"


def _by(decision: Decision) -> str:
    if decision.source != "auto":
        return decision.source
    return "code, always" if code_fix(decision.issue_id) else "code, lossless"


def numbers_view(
    cleaning: CleaningLog | None, insights: SavedInsights | None, cells_changed: int | None
) -> list[tuple[str, str]]:
    """The answer card's numbers, as (label, value). Each is left out if it is not known."""
    numbers = []
    if cleaning:
        numbers.append(("Rows", f"{cleaning.rows_before:,} → {cleaning.rows_after:,}"))
    if cells_changed is not None:
        numbers.append(("Cells changed", f"{cells_changed:,}"))
    if insights:
        kept = sum(c.kept for c in insights.claims)
        numbers.append(("Claims", f"{kept} checked, {len(insights.claims) - kept} dropped"))
    return numbers


def _cells_changed(run_dir: Path) -> int | None:
    """Counted from the cleaned files, as Before and after counts them. A re-clean's `attempt_<n>/`
    has no data.parquet: the input stays with the first run."""
    if not (run_dir / "cleaned_rows.parquet").is_file():
        return None
    data = run_dir / "data.parquet"
    if not data.is_file():
        data = run_dir.parent / "data.parquet"
    return before_after(run_dir, 0, data=data).changed_cells


def report(
    profile: Profile,
    run_dir: Path,
    *,
    question: str | None = None,
    inspected: InspectorResult | None = None,
    plan: CleaningPlan | None = None,
    impacts: Sequence[Impact] = (),
    decisions: Sequence[Decision] = (),
    insights: SavedInsights | None = None,
    cleaning: CleaningLog | None = None,
    cleaned_profile: Profile | None = None,
    followups: Sequence[Path] = (),
) -> Path:
    """`followups` are follow-up folders (chat answers the user added), shown in this order."""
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
    shown = [_followup_view(folder, run_dir) for folder in followups]
    view = results_view(question, inspected, plan, decisions, cleaning, insights)
    view["numbers"] = numbers_view(cleaning, insights, _cells_changed(run_dir))
    if any(f["div"] for f in shown):
        view["plotly_js"] = (
            PLOTLY_JS  # a follow-up chart needs plotly.js even if the report has none
        )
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
        followups=shown,
        **view,
    )
    path.write_text(html, encoding="utf-8")
    return path


def results_view(
    question: str | None,
    inspected: InspectorResult | None,
    plan: CleaningPlan | None,
    decisions: Sequence[Decision],
    cleaning: CleaningLog | None,
    insights: SavedInsights | None,
) -> dict:
    """What the answer, trail, chart and dropped-claim parts show. The report and the app both
    draw from this one view (plan rule 15)."""
    view = _insights_view(question, inspected, plan, decisions, cleaning, insights)
    view["trail"] = trail(
        question=question,
        inspected=inspected,
        plan=plan,
        decisions=decisions,
        cleaning=cleaning,
        insights=insights,
    )
    return view


def _insights_view(
    question: str | None,
    inspected: InspectorResult | None,
    plan: CleaningPlan | None,
    decisions: Sequence[Decision],
    cleaning: CleaningLog | None,
    insights: SavedInsights | None,
) -> dict:
    """What the top of the report, the charts and the dropped list show, from insights.json."""
    if insights is None:
        return {"insights": False}
    claims = insights.claims
    answer = next((c for c in claims if c.claim.answer), None)
    views = [(c, _claim_view(c, insights)) for c in claims if not c.claim.answer]
    charts = []
    for n, t in enumerate(insights.tables[: insights.charts], start=1):
        charts.append(
            {
                "n": n,
                "title": t.spec.title,
                **_worth_view(t),
                "table": t,
                "claims": [v for c, v in views if c.kept and v["chart"] == n],
                "lost": [v for c, v in views if not c.kept and v["chart"] == n],
                "rest": _rest_line(t),
            }
        )
    return {
        "insights": True,
        "banners": _banners(inspected, plan, decisions, cleaning),
        "answer": _claim_view(answer, insights) if answer and answer.kept else None,
        "cannot_answer": insights.cannot_answer if question else "",
        "lost_answer": _claim_view(answer, insights) if answer and not answer.kept else None,
        "any_kept": any(c.kept and not c.claim.answer for c in claims),
        "more": [v for c, v in views if c.kept and not v["chart"]],
        "charts": charts,
        "dropped": [v for c, v in views if not c.kept and not v["chart"]],
        "plotly_js": f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"
        if insights.charts
        else "",
    }


def _followup_view(folder: Path, report_dir: Path) -> dict:
    """One added chat answer, plain: the question, the checked claims, its chart (a Chart answer
    only: a SQL answer's table is one Total row, which is never drawn) and a link to its rows."""
    saved = SavedInsights.model_validate_json(
        (folder / "insights.json").read_text(encoding="utf-8")
    )
    table = saved.tables[0]
    drawn = table.spec.type != "table" and bool(table.rows)
    rows = folder / "result.csv"
    kept = sorted((c for c in saved.claims if c.kept), key=lambda c: not c.claim.answer)
    lost = [c for c in saved.claims if not c.kept]
    hidden = sum(c.found == HIDDEN for c in lost)
    return {
        "question": saved.question or "",
        "claims": [{"text": c.claim.text, "notes": c.notes} for c in kept],
        "unconfirmed": len(lost) - hidden,
        "hidden": hidden,
        "note": "" if kept else saved.cannot_answer or "No checked answer.",
        "rows_note": saved.rows_note,
        **_worth_view(table, key="worth", draw_it=drawn),
        "table": table,
        "csv": Path(os.path.relpath(rows, report_dir)).as_posix() if rows.is_file() else "",
    }


def _worth_view(table: TotalsTable, key: str = "note", draw_it: bool | None = None) -> dict:
    """The chart's div and its worth-showing note, drawn as `worth` says (ADR-0018)."""
    if draw_it is None:
        draw_it = bool(table.rows)
    form, note = worth(table.spec, table) if draw_it else ("", "")
    div = draw(table.spec, table, form) if draw_it and form != "text" else ""
    return {"div": div, key: note, "form": form}


def _rest_line(table: TotalsTable) -> str:
    """The groups left out of a chart, in words: a bar for them would look like the biggest one."""
    rest = next((r for r in table.rows if r.kind == "others"), None)
    if rest is None:
        return ""
    line = f"All other values of {table.spec.by} together: {show(rest.value)}"
    total = next((r for r in table.rows if r.kind == "total"), None)
    # A share of a negative total reads as nonsense ("-990, 99% of the total"), so it is left out.
    if total and total.value and total.value > 0 and rest.value is not None and rest.value >= 0:
        line += f" ({show(100 * rest.value / total.value)}% of the total)"
    return line


def _claim_view(item: CheckedClaim, insights: SavedInsights) -> dict:
    """A claim with where its number comes from: its chart, or its table shown under it."""
    number = int(item.claim.table.removeprefix("T"))  # ids were checked when the claim was written
    table = insights.tables[number - 1]
    from_chart = number <= insights.charts
    return {
        "text": item.claim.text,
        "found": item.found,
        "notes": item.notes,
        "chart": number if from_chart else 0,
        "extra": None
        if from_chart
        else {
            "title": table.spec.title,
            "measure": table.measure_name,
            "rows": [(r.label, show(r.value)) for r in table.rows],
        },
    }


def _banners(
    inspected: InspectorResult | None,
    plan: CleaningPlan | None,
    decisions: Sequence[Decision],
    cleaning: CleaningLog | None,
) -> list[str]:
    """One line for each whole-table fix (no column) that was meant to run and did not.

    A fix the Inspector dismissed and that stayed dismissed is not a warning.
    """
    dismissed = {d.flag_id for d in inspected.dismissed} if inspected else set()
    approved = {d.issue_id: d.approved for d in decisions}
    undone = (
        {o.issue_id for o in cleaning.operations if o.status == "undone"} if cleaning else set()
    )
    lines = []
    for op in plan.operations if plan else []:
        if op.column:
            continue  # a fix on a column gives that column's claims their own note
        if op.issue_id in undone:
            status = "undone"
        elif not approved.get(op.issue_id, False) and op.issue_id not in dismissed:
            status = "not approved"
        else:
            continue
        lines.append(
            f"⚠ {describe(op)} was {status}, so the numbers below still include "
            "what it would have changed."
        )
    return lines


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


followup_view = _followup_view  # the one view of a chat answer, for the report and the app
