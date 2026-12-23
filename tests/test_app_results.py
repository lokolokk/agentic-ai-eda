"""The results (T26): the answer card with its three numbers, in the app and in report.html.
Expected values are counted by hand: the sample has 5,000 rows, 79 duplicates and 12 rows with
UnitPrice 0 (4,909 left), 948 kept rows have a padded Description, and the saved replies hold five
claims of which the one about Norway is wrong."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from eda_agent.stages.report import TEMPLATES, numbers_view

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
SAMPLE_NUMBERS = [
    ("Rows", "5,000 → 4,909"),
    ("Cells changed", "948"),
    ("Claims", "4 checked, 1 dropped"),
]


def cards(numbers: list[tuple[str, str]]) -> list[str]:
    return [f"<dt>{label}</dt><dd>{value}</dd>" for label, value in numbers]


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def page(at: AppTest) -> str:
    return "\n".join(str(e.proto.body) for e in at.get("html"))


def done(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: str = "sample") -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / replies))
    at = AppTest.from_file(APP, default_timeout=120).run()
    button(at, "Use the sample file").click().run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    return button(at, "Send answers").click().run()


def test_nothing_known_means_no_numbers() -> None:
    assert numbers_view(None, None, None) == []
    html = TEMPLATES.get_template("parts/answer.html.j2").render(insights=False, numbers=[])
    assert "<dl" not in html


def test_the_app_and_the_report_show_the_three_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = done(tmp_path, monkeypatch)
    report = next((tmp_path / "runs").glob("*/report.html")).read_text("utf-8")

    assert not at.exception
    for card in cards(SAMPLE_NUMBERS):
        assert card in page(at)
        assert card in report


def test_the_report_keeps_the_numbers_after_add_to_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = done(tmp_path, monkeypatch, "chat_sample")
    at.chat_input[0].set_value("units per day in the UK").run()
    at = button(at, "Add to report").click().run()
    report = next((tmp_path / "runs").glob("*/report.html")).read_text("utf-8")

    assert "<h2>Follow-ups</h2>" in report
    assert "<dt>Cells changed</dt><dd>948</dd>" in report


def test_after_a_re_clean_the_numbers_are_the_new_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # tiny.csv: 6 rows. The first run drops one duplicate; the re-clean also drops the two rows
    # with no CustomerID, which leaves 3 (.claude/skills/verify, step 3d).
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "chat_reclean"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state["csv_path"] = ROOT / "tests" / "fixtures" / "tiny.csv"
    at.run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Send answers").click().run()
    at.chat_input[0].set_value("which customers will leave?").run()
    at.radio[0].set_value("Yes")
    at = button(at, "Yes, redo the cleaning").click().run()
    report = next((tmp_path / "runs").glob("*/attempt_1/report.html")).read_text("utf-8")

    assert "<dt>Rows</dt><dd>6 → 3</dd>" in page(at)
    assert "<dt>Rows</dt><dd>6 → 3</dd>" in report
