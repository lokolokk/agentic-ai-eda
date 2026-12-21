"""Report layout (T16): claims sit under their chart, claims with no chart keep their own lists,
and the trail shows its tags. New scenarios only; see test_report.py for the older ones."""

from pathlib import Path

from test_report import ANSWER, DAY, SHARE, SMALL, checked, insights

from eda_agent.schemas import ColumnProfile, Profile
from eda_agent.stages.report import report

PROFILE = Profile(rows=5, duplicate_rows=0, columns=[ColumnProfile(
    name="a", dtype="BIGINT", nulls=0, null_pct=0.0, distinct=2)])  # fmt: skip


def page(tmp_path: Path, saved, **more: object) -> str:
    return report(PROFILE, tmp_path, question=saved.question, insights=saved, **more).read_text(
        "utf-8"
    )


def test_a_dropped_claim_with_no_chart_keeps_the_dropped_claims_section(tmp_path: Path) -> None:
    lost = checked("total", "T3", "France", "France has 9 rows.", kept=False, found="found 4")
    html = page(tmp_path, insights(SHARE, lost))
    assert "<h2>Dropped claims</h2>" in html
    assert "France has 9 rows." in html.split("<h2>Dropped claims</h2>")[1]
    assert "✗ Dropped: France has 9 rows." not in html  # no chart to sit under


def test_a_kept_claim_with_no_chart_is_listed_under_more_findings(tmp_path: Path) -> None:
    html = page(tmp_path, insights(SMALL))
    assert "<h2>More findings</h2>" in html
    assert "<li>✓ France has 4 rows." in html


def test_no_more_findings_heading_when_every_claim_has_a_chart(tmp_path: Path) -> None:
    assert "More findings" not in page(tmp_path, insights(SHARE, DAY))


def test_each_claim_appears_once_under_its_own_chart(tmp_path: Path) -> None:
    html = page(tmp_path, insights(SHARE, DAY, question="q"))
    assert html.count("France is 66.67% of all 165 units.") == 1
    assert html.count("On 2011-03-07 there were 3 rows.") == 1
    assert html.index('id="chart-1"') < html.index("France is 66.67%") < html.index('id="chart-2"')
    assert html.index('id="chart-2"') < html.index("On 2011-03-07")


def test_the_answer_stays_one_line_at_the_top_with_its_chart_link(tmp_path: Path) -> None:
    html = page(tmp_path, insights(ANSWER, SHARE, question="which countries buy the most?"))
    assert html.count("France sold the most") == 1
    assert '<a href="#chart-1">chart 1</a>' in html


def test_the_report_carries_the_lab_class_and_scoped_css(tmp_path: Path) -> None:
    html = page(tmp_path, insights(SHARE))
    assert '<div class="lab">' in html
    style = html.split("<style>")[1].split("</style>")[0]
    rules = [
        ln.strip() for ln in style.splitlines() if "{" in ln and not ln.strip().startswith("/*")
    ]
    assert rules and all(r.startswith(".lab") for r in rules)  # nothing unscoped (ADR-0019)


def test_the_trail_shows_in_the_report_with_its_tags(tmp_path: Path) -> None:
    html = page(tmp_path, insights(SHARE, question="q"))
    assert "<h2>How this was made</h2>" in html
    assert "Picked 2 charts" in html and "Code checked" in html and "AI decided" in html


def test_trail_text_from_qwen_is_escaped(tmp_path: Path) -> None:
    evil = checked("total", "T1", "France", "<script>x</script>", kept=False, found="<b>y</b>")
    html = page(tmp_path, insights(SHARE, evil))
    assert "<script>x" not in html.replace('<script src="', "")
    assert "&lt;script&gt;x" in html
