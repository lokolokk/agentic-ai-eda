"""Pressing Run scrolls the page to the station map, which the preview pushes below the screen."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def scrolls(at: AppTest) -> list[str]:
    return [b for e in at.get("html") if "scrollIntoView" in (b := str(e.proto.body))]


def test_pressing_run_scrolls_to_the_station_map_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "sample"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    button(at, "Use the sample file").click().run()
    assert not scrolls(at)

    at = button(at, "Run").click().run()
    assert len(scrolls(at)) == 1 and ".stations" in scrolls(at)[0]

    at.run()  # any later rerun leaves the page where the reader is
    assert not scrolls(at)
