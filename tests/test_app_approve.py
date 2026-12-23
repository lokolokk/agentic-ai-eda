"""The Approve screen (T25): one card per fix, in words about what would happen, and a side card
for the fixes that need no answer. Expected values are counted by hand."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from eda_agent.approval import fix_title, impact_line, runs_alone
from eda_agent.schemas import (
    CleaningPlan,
    DismissedIssue,
    Impact,
    InspectorResult,
    Operation,
    RankedIssue,
)
from eda_agent.stages.report import TEMPLATES

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


# The settings the schema asks of each operation.
NEEDED = {
    "drop_duplicates": {},
    "drop_rows_where": {"column": "c", "operator": "==", "value": "0"},
    "trim_whitespace": {"column": "c"},
    "blank_to_missing": {"column": "c"},
    "parse_type": {"column": "c", "target_type": "integer"},
    "fill_missing": {"column": "c", "method": "median"},
    "merge_categories": {"column": "c", "mapping": [{"old": "a", "new": "b"}]},
    "cap_outliers": {"column": "c", "method": "iqr"},
}


def operation(op: str, issue_id: str = "I1", **settings: object) -> Operation:
    plain = dict.fromkeys(("column", "operator", "value", "method", "target_type"), "")
    values = plain | {"mapping": []} | NEEDED[op] | settings
    return Operation(issue_id=issue_id, op=op, reason="r", **values)


def impact(count: int, unit: str, pct: float, issue_id: str = "I1", **more: object) -> Impact:
    return Impact(issue_id=issue_id, count=count, unit=unit, pct=pct, **more)


@pytest.mark.parametrize(
    ("op", "unit", "said"),
    [
        ("drop_duplicates", "rows", "Would remove 79 rows (1.58%)"),
        ("drop_rows_where", "rows", "Would remove 79 rows (1.58%)"),
        ("trim_whitespace", "cells", "Would trim 79 cells (1.58%)"),
        ("blank_to_missing", "cells", "Would blank 79 cells (1.58%)"),
        ("parse_type", "cells", "Would convert 79 cells (1.58%)"),
        ("fill_missing", "cells", "Would fill 79 cells (1.58%)"),
        ("merge_categories", "cells", "Would merge 79 cells (1.58%)"),
        ("cap_outliers", "cells", "Would cap 79 cells (1.58%)"),
    ],
)
def test_every_operation_has_its_own_words(op: str, unit: str, said: str) -> None:
    assert impact_line(operation(op), impact(79, unit, 1.58)) == said


def test_the_detail_and_the_lost_values_stay_in_the_line() -> None:
    lost = impact(4, "cells", 0.08, detail="to number", lost=1)

    assert impact_line(operation("parse_type"), lost) == (
        "Would convert 4 cells (0.08%), to number, 1 value becomes missing (25.00%)"
    )


def test_a_fix_that_runs_by_itself_says_will() -> None:
    assert impact_line(operation("trim_whitespace"), impact(2, "cells", 1), by_itself=True) == (
        "Will trim 2 cells (1.00%)"
    )


def test_a_title_keeps_the_column_names_as_they_are() -> None:
    drop = operation("drop_rows_where", column="UnitPrice", operator="==", value="0")

    assert fix_title(drop, impact(12, "rows", 1)) == "Drop rows where UnitPrice == 0"
    assert fix_title(operation("drop_duplicates"), impact(79, "rows", 1)) == (
        "Drop 79 duplicate rows"
    )


def test_only_the_fixes_nobody_is_asked_about_run_by_themselves() -> None:
    plan = CleaningPlan(
        operations=[
            operation("trim_whitespace", "I1", column="name"),
            operation("drop_duplicates", "I2"),
            operation("trim_whitespace", "F9", column="city"),
        ]
    )
    impacts = [
        impact(3, "cells", 30, "I1", lossless=True),
        impact(1, "rows", 10, "I2"),
        impact(2, "cells", 20, "F9", lossless=True),
    ]
    inspected = InspectorResult(
        column_meanings=[],
        issues=[
            RankedIssue(
                id=i, flag_id=i, kind="whitespace", column="", severity="LOW", explanation="e"
            )
            for i in ("I1", "I2")
        ],
        dismissed=[DismissedIssue(flag_id="F9", reason="fine")],
    )

    assert runs_alone(plan, impacts, inspected) == [
        ("Trim spaces in name", "Will trim 3 cells (30.00%)")
    ]
    assert runs_alone(CleaningPlan(operations=[]), [], inspected) == []


def test_markup_in_a_column_name_is_shown_as_text() -> None:
    html = TEMPLATES.get_template("parts/fix_head.html.j2").render(
        tag="High issue", title="Trim spaces in <b>x</b>", would="Would trim 1 cell"
    )

    assert "&lt;b&gt;x&lt;/b&gt;" in html and "<b>" not in html


def run_sample(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "sample"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    next(b for b in at.button if b.label == "Use the sample file").click().run()
    return next(b for b in at.button if b.label == "Run").click().run()


def test_the_sample_shows_three_cards_and_the_fix_that_runs_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = run_sample(tmp_path, monkeypatch)
    page = "\n".join(str(e.proto.body) for e in at.get("html"))

    assert not at.exception
    assert "3 fixes need your answer" in page
    assert "Would remove 79 rows (1.58%)" in page  # duplicates
    assert "Would remove 12 rows (0.24%)" in page  # UnitPrice 0
    assert "Would remove 72 rows (1.44%)" in page  # negative Quantity, set aside by the AI
    assert "High issue" in page and "Medium issue" in page
    assert page.count("AI suggests</span>") == 2
    assert page.count("AI set this aside</span>") == 1
    # Counted in DuckDB: 962 of the 5,000 Description cells have spaces around them.
    assert "Runs by itself" in page and "Will trim 962 cells" in page
    assert [r.label for r in at.radio].count("Restore and apply?") == 1
    assert all(r.value is None for r in at.radio)
    assert [b.label for b in at.button if b.label == "Send answers"] == ["Send answers"]


def test_one_row_is_not_called_rows() -> None:
    drop = operation("drop_duplicates")

    assert fix_title(drop, impact(1, "rows", 1)) == "Drop 1 duplicate row"
    assert impact_line(drop, impact(1, "rows", 16.67)) == "Would remove 1 row (16.67%)"
    assert impact_line(operation("trim_whitespace"), impact(1, "cells", 1)) == (
        "Would trim 1 cell (1.00%)"
    )
    assert impact_line(drop, impact(21, "rows", 2)) == "Would remove 21 rows (2.00%)"
