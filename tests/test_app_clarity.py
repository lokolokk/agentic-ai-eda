"""Two things a click test found confusing: the upload box kept the old file's name after "Use the
sample file", and a fix that ran without asking was never named."""

from pathlib import Path

import pytest
import streamlit
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "sample"))
    return AppTest.from_file(APP, default_timeout=120)


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_using_the_sample_empties_the_upload_box(
    app: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys: list[str | None] = []
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: keys.append(k.get("key")))
    at = app.run()
    before = keys[-1]

    button(at, "Use the sample file").click().run()

    assert keys[-1] != before  # a widget with a new key starts empty
    assert Path(at.session_state["csv_path"]).name == "online_retail_5k.csv"


def test_the_trail_names_the_fix_that_ran_without_asking(app: AppTest) -> None:
    at = app.run()
    button(at, "Use the sample file").click().run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Approve fixes").click().run()

    page = "\n".join(str(e.proto.body) for e in at.get("html"))
    assert "1 ran without asking: it loses nothing" in page
    report = next(Path("runs").glob("*/report.html")).read_text(encoding="utf-8")
    assert "1 ran without asking: it loses nothing" in report
