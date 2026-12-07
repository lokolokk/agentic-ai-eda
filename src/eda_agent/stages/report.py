"""Report: render the profile as one HTML file."""

from collections.abc import Sequence
from pathlib import Path

from jinja2 import Environment, PackageLoader

from eda_agent.schemas import ChartSpec, Claim, CleaningPlan, Issue, Profile

# autoescape=True, not select_autoescape: that one ignores files ending in .j2.
TEMPLATES = Environment(loader=PackageLoader("eda_agent"), autoescape=True)


def report(
    profile: Profile,
    run_dir: Path,
    *,
    issues: Sequence[Issue] = (),
    plan: CleaningPlan | None = None,
    charts: Sequence[ChartSpec] = (),
    claims: Sequence[Claim] = (),
) -> Path:
    path = run_dir / "report.html"
    html = TEMPLATES.get_template("report.html.j2").render(
        profile=profile, issues=issues, plan=plan, charts=charts, claims=claims
    )
    path.write_text(html, encoding="utf-8")
    return path
