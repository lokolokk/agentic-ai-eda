"""After a re-clean the top of the page shows the newest cleaning: its results and its files.
`tiny.csv` has 6 rows; the first cleaning leaves 5, the re-clean leaves 3 (/verify step 3d)."""

from pathlib import Path

import pytest
import streamlit
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
TINY = ROOT / "tests" / "fixtures" / "tiny.csv"


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def page(at: AppTest) -> str:
    return "\n".join(str(e.proto.body) for e in at.get("html"))


def texts(at: AppTest) -> str:
    return "\n".join(t.value for t in at.text)


def redo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str) -> tuple[AppTest, dict]:
    """Run tiny.csv, ask the re-clean question, answer it. Returns what the downloads now give."""
    files: dict[str, bytes] = {}
    monkeypatch.setattr(
        streamlit, "download_button", lambda label, data, **k: files.update({k["file_name"]: data})
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "chat_reclean"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state["csv_path"] = TINY
    at.run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Send answers").click().run()
    at.chat_input[0].set_value("which customers will leave?")
    at = at.run()
    at.radio[0].set_value("Yes")  # the one new fix's card; "No, keep what I have" ignores it
    return button(at, answer).click().run(), files


def test_a_re_clean_replaces_the_results_and_the_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at, files = redo(tmp_path, monkeypatch, "Yes, redo the cleaning")

    assert not at.exception
    assert "6 rows → 3 rows" in page(at) and "6 rows → 5 rows" not in page(at)
    run = next(Path("runs").iterdir())
    assert files["cleaned.csv"] == (run / "attempt_1" / "cleaned.csv").read_bytes()
    assert files["report.html"] == (run / "attempt_1" / "report.html").read_bytes()
    assert "attempt_1/report.html" in texts(at)
    assert "These are the re-cleaned results." in texts(at)
    assert "The new results are at the top of the page." in texts(at)


def test_saying_no_keeps_the_first_results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    at, files = redo(tmp_path, monkeypatch, "No, keep what I have")

    run = next(Path("runs").iterdir())
    assert "6 rows → 5 rows" in page(at)
    assert files["cleaned.csv"] == (run / "cleaned.csv").read_bytes()
    assert "re-cleaned results" not in texts(at)
