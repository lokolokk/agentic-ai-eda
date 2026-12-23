"""The right column (T27): the chat and the downloads, the "Chat width" slider, and the jump to the
top after a re-clean."""

import json
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def jumps(at: AppTest) -> list[str]:
    return [b for e in at.get("html") if "scrollIntoView" in (b := str(e.proto.body))]


def done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: str, csv: Path | None = None
) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / replies))
    at = AppTest.from_file(APP, default_timeout=120).run()
    if csv is None:
        button(at, "Use the sample file").click().run()
    else:
        at.session_state["csv_path"] = csv
        at.run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    return button(at, "Send answers").click().run()


def test_there_is_no_slider_before_the_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    at = AppTest.from_file(APP, default_timeout=120).run()

    assert not at.slider


def test_the_chat_width_starts_wide_and_stays_as_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = done(tmp_path, monkeypatch, "chat_sample")
    assert [(s.label, s.value) for s in at.slider] == [("Chat width", 40)]

    at = at.slider[0].set_value(55).run()
    at = at.chat_input[0].set_value("units per day in the UK").run()

    assert not at.exception
    assert [s.value for s in at.slider] == [55]
    assert "New file" in [b.label for b in at.button]  # hidden only while the answer is made
    assert "Add to report" in [b.label for b in at.button]


def test_a_re_clean_jumps_to_the_top_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tiny = ROOT / "tests" / "fixtures" / "tiny.csv"
    at = done(tmp_path, monkeypatch, "chat_reclean", tiny)
    at = at.chat_input[0].set_value("which customers will leave?").run()
    assert not jumps(at)  # "Redo?" is still open

    at.radio[0].set_value("Yes")
    at = button(at, "Yes, redo the cleaning").click().run()
    assert len(jumps(at)) == 1

    at.run()
    assert not jumps(at)


def test_saying_no_does_not_jump(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tiny = ROOT / "tests" / "fixtures" / "tiny.csv"
    at = done(tmp_path, monkeypatch, "chat_reclean", tiny)
    at = at.chat_input[0].set_value("which customers will leave?").run()

    at = button(at, "No, keep what I have").click().run()

    assert not jumps(at)


def test_the_redo_question_and_a_failed_message_scroll_the_chat_to_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def scrolled(at: AppTest) -> bool:
        return any("box.scrollTop" in str(e.proto.body) for e in at.get("html"))

    tiny = ROOT / "tests" / "fixtures" / "tiny.csv"
    at = done(tmp_path, monkeypatch, "chat_reclean", tiny)
    at = at.chat_input[0].set_value("which customers will leave?").run()
    assert scrolled(at)  # "Redo?" is open

    at = button(at, "No, keep what I have").click().run()
    at = at.chat_input[0].set_value("and again").run()  # no saved reply: the message fails
    assert any(t.value.startswith("Error:") for t in at.text)
    assert scrolled(at)


def test_a_sql_answer_in_the_report_says_the_values_came_from_the_query(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The saved chat_sql query returns ids only; this copy also asks for the id to be shown.
    replies = tmp_path / "replies"
    shutil.copytree(ROOT / "tests" / "replies" / "chat_sql", replies)
    router = json.loads((replies / "router.1.json").read_text("utf-8"))
    router["sql"] = router["sql"].replace(
        "AS file_row_number FROM", "AS file_row_number, CustomerID AS show_CustomerID FROM"
    )
    (replies / "router.1.json").write_text(json.dumps(router), "utf-8")
    at = done(tmp_path, monkeypatch, str(replies))
    at = at.chat_input[0].set_value("which customers bought on more than one invoice?").run()
    button(at, "Add to report").click().run()
    report = next((tmp_path / "runs").glob("*/report.html")).read_text("utf-8")

    assert "Code checked how many rows it lists, not what each row says." in report
