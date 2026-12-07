"""Report: one row per column, honest placeholders, and user text never becomes HTML."""

from pathlib import Path

from eda_agent.schemas import ColumnProfile, Profile
from eda_agent.stages.report import report

PROFILE = Profile(
    rows=5000,
    duplicate_rows=79,
    columns=[
        ColumnProfile(
            name="UnitPrice",
            dtype="DOUBLE",
            nulls=0,
            null_pct=0.0,
            distinct=135,
            min=0.0,
            max=607.49,
            mean=3.792314,
        ),
        ColumnProfile(
            name="<script>alert(1)</script>", dtype="VARCHAR", nulls=12, null_pct=0.24, distinct=7
        ),
    ],
)


def render(tmp_path: Path) -> str:
    path = report(PROFILE, tmp_path)
    assert path == tmp_path / "report.html"
    return path.read_text(encoding="utf-8")


def test_report_has_table_totals_and_one_row_per_column(tmp_path: Path) -> None:
    html = render(tmp_path)

    assert "5,000 rows" in html
    assert "2 columns" in html
    assert "79 duplicate rows" in html
    assert html.count('<th scope="row">') == 2
    # 0.0 is a real minimum, not a blank; the mean is rounded.
    assert "<td>0.0</td><td>607.49</td><td>3.79</td>" in html
    assert "<td></td><td></td><td></td>" in html


def test_unbuilt_sections_say_so(tmp_path: Path) -> None:
    html = render(tmp_path)

    for section in ("Issues", "Cleaning plan", "Charts", "Insights"):
        assert f"<h2>{section}</h2>" in html
    assert html.count("Not built yet") == 4


def test_column_names_are_shown_as_text(tmp_path: Path) -> None:
    html = render(tmp_path)

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
