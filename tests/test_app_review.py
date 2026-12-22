"""Fixes from the final review of Phase 4: the upload, the network, long cells, temp copies and a
failed "Add to report"."""

import tomllib
from pathlib import Path

import pytest
import streamlit
from streamlit.testing.v1 import AppTest

import eda_agent.steps
from eda_agent.schemas import InsightResult
from eda_agent.stages.report import save_insights
from eda_agent.stages.sql import sql_table

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


class Upload:
    """What st.file_uploader returns, for the parts the app uses. AppTest cannot upload."""

    def __init__(self, file_id: str, text: str) -> None:
        self.name, self.file_id, self.data = "my.csv", file_id, text.encode()
        self.size = len(self.data)

    def getvalue(self) -> bytes:
        return self.data


def start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: str) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / replies))
    return AppTest.from_file(APP, default_timeout=120).run()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_the_same_file_added_again_is_picked_up_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chosen: list[Upload | None] = [Upload("first", "a\n1\n")]
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: chosen[0])
    at = start(tmp_path, monkeypatch, "sample")
    button(at, "Use the sample file").click().run()

    chosen[0] = Upload("second", "a\n2\n")  # same name, same size
    at.run()

    assert Path(at.session_state["csv_path"]).read_text() == "a\n2\n"


def test_a_new_upload_deletes_the_copy_of_the_one_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chosen: list[Upload | None] = [Upload("first", "a\n1\n")]
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: chosen[0])
    at = start(tmp_path, monkeypatch, "sample")
    first = Path(at.session_state["csv_path"])

    chosen[0] = Upload("second", "a\n22\n")
    at.run()

    assert not first.parent.exists()
    assert Path(at.session_state["csv_path"]).is_file()


def test_the_app_listens_on_this_computer_only() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["server"]["address"] == "localhost"


def test_a_very_long_cell_in_a_sql_answer_is_read_back(tmp_path: Path) -> None:
    long = "x" * 200_000
    (tmp_path / "result.csv").write_text(f"note\n{long}\n", encoding="utf-8")
    result = InsightResult(tables=[sql_table(1, counted=True)], checked=[], cannot_answer="")
    save_insights(tmp_path, "q", 1, result)

    assert eda_agent.steps.followup_rows(tmp_path) == (["note"], [(long,)], 1)


def test_a_failed_add_to_report_is_one_short_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(*args: object) -> str:
        raise PermissionError("secret path")

    monkeypatch.setattr(eda_agent.steps, "add_followup_step", locked)
    at = start(tmp_path, monkeypatch, "chat_sample")
    button(at, "Use the sample file").click().run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Approve fixes").click().run()
    at.chat_input[0].set_value("units per day in the UK")
    at = at.run()

    at = button(at, "Add to report").click().run()

    assert not at.exception
    assert "Error: adding to the report failed (PermissionError)." in [t.value for t in at.text]
