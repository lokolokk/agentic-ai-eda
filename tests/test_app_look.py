"""The new look's frame (T23): the top bar with the file name, the numbered steps, the app-only
style file and the fonts the app serves itself. Expected values are written by hand."""

import re
import tomllib
from pathlib import Path

import pytest
import streamlit
from streamlit.testing.v1 import AppTest

from eda_agent.stages.report import TEMPLATES
from eda_agent.stages.stations import stations

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


def start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "sample"))
    return AppTest.from_file(APP, default_timeout=120).run()


def top_bar(at: AppTest) -> str:
    (body,) = [e.proto.body for e in at.get("html") if 'class="topbar"' in str(e.proto.body)]
    return body


def test_the_top_bar_names_the_file_the_user_picked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = start(tmp_path, monkeypatch)
    assert "Agentic EDA" in top_bar(at) and 'class="file"' not in top_bar(at)

    next(b for b in at.button if b.label == "Use the sample file").click().run()

    assert '<span class="file">online_retail_5k.csv</span>' in top_bar(at)


class Upload:
    name, file_id = "<b>mine</b>.csv", "one"

    def getvalue(self) -> bytes:
        return b"a\n1\n"


def test_an_uploaded_files_own_name_is_shown_as_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: Upload())

    at = start(tmp_path, monkeypatch)

    assert "&lt;b&gt;mine&lt;/b&gt;.csv" in top_bar(at) and "<b>" not in top_bar(at)


def test_only_the_waiting_step_says_it_waits() -> None:
    template = TEMPLATES.get_template("parts/stations.html.j2")
    up_to_plan = ["ingest", "profiler", "rules", "inspector", "planner", "measure"]

    waiting = template.render(stations=stations(up_to_plan, waiting=True))
    running = template.render(stations=stations(up_to_plan))

    assert 'station waiting">Approve<small>Waiting for you</small></span>' in waiting
    assert waiting.count("Waiting for you") == 1
    assert "Waiting for you" not in running


def test_every_rule_in_the_app_style_file_sits_under_a_container_key() -> None:
    css = re.sub(r"/\*.*?\*/", "", (ROOT / "app" / "style.css").read_text("utf-8"), flags=re.S)
    preludes = [p.strip() for p in re.findall(r"([^{}]+)\{", css)]
    selectors = [s.strip() for p in preludes if not p.startswith("@") for s in p.split(",")]

    assert selectors and [s for s in selectors if ".st-key-" not in s] == []


def test_the_app_serves_its_own_fonts() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text("utf-8"))
    faces = config["theme"]["fontFaces"]

    assert config["server"]["enableStaticServing"] is True
    assert {f["family"] for f in faces} == {"Space Grotesk", "Geist", "Geist Mono"}
    for face in faces:
        assert face["url"].startswith("app/static/")  # no font comes from the internet
        assert (ROOT / "app" / "static" / Path(face["url"]).name).is_file()
