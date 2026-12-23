"""The "Redo?" question sits under the message that asked for it, not under the answer before it."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
TINY = ROOT / "tests" / "fixtures" / "tiny.csv"
ASKED = "<h3>which customers will leave?</h3>"


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def headings(at: AppTest) -> int:
    return sum(ASKED in str(e.proto.body) for e in at.get("html"))


def test_the_redo_question_has_its_own_heading_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "chat_reclean"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state["csv_path"] = TINY
    at.run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Approve fixes").click().run()
    at.chat_input[0].set_value("which customers will leave?")
    at = at.run()

    assert headings(at) == 1  # waiting for yes or no
    at = button(at, "No, keep what I have").click().run()
    assert headings(at) == 1  # answered: the turn's own heading, not a second one
