"""The chat under the results (T21). Streamlit's AppTest on the saved chat replies, free.
Expected lines are the ones /verify steps 3b to 3e print in the terminal, counted by hand there."""

import json
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
TINY = ROOT / "tests" / "fixtures" / "tiny.csv"


def start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: Path | str) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / replies))
    return AppTest.from_file(APP, default_timeout=120).run()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def finish_run(at: AppTest, csv: Path | None = None) -> AppTest:
    """Pick the file, Run, then answer like `--yes`: apply the fixes, do not restore."""
    if csv is None:
        button(at, "Use the sample file").click().run()
    else:
        at.session_state["csv_path"] = csv
        at.run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    return button(at, "Send answers").click().run()


def ask(at: AppTest, message: str) -> AppTest:
    at.chat_input[0].set_value(message)
    return at.run()


def page(at: AppTest) -> str:
    return "\n".join(str(e.proto.body) for e in at.get("html"))


def texts(at: AppTest) -> str:
    return "\n".join(t.value for t in at.text)


def test_there_is_no_chat_box_until_the_run_is_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = start(tmp_path, monkeypatch, "chat_sample")
    assert len(at.chat_input) == 0
    button(at, "Use the sample file").click().run()
    assert len(at.chat_input) == 0
    at = finish_run(at)
    assert len(at.chat_input) == 1  # the run is done: now there is a chat box


def test_a_chart_answer_shows_its_checked_claims_its_note_and_its_short_map(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = ask(finish_run(start(tmp_path, monkeypatch, "chat_sample")), "units per day in the UK")
    assert not at.exception
    body = page(at)
    assert "units per day in the UK" in body
    for station in ("Router", "Chart", "Claims check"):
        assert f">{station}</span>" in body or f"✓ {station}</span>" in body
    assert "✓ On 2010-12-01 the United Kingdom had 2895 order lines." in body
    assert "✓ 2010-12-01 was the busiest day for the United Kingdom: 2895 order lines." in body
    assert "1 claim dropped: the numbers could not be confirmed" in body  # 1900 vs 1851
    assert "Router picked Chart" in body and "AI decided" in body and "Code checked" in body
    assert "Code checked: Only 2 days of data" in body
    assert "plotly-graph-div" not in body  # the chart goes through st.plotly_chart
    assert (tmp_path / "runs").is_dir()


def test_add_to_report_puts_the_answer_in_the_report_and_a_second_click_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = ask(finish_run(start(tmp_path, monkeypatch, "chat_sample")), "units per day in the UK")
    run = next((tmp_path / "runs").iterdir())
    before = (run / "report.html").read_bytes()

    def report_download() -> str:  # its file name is a hash of the bytes the button serves
        return next(d.proto.url for d in at.get("download_button") if "report" in d.proto.label)

    served = report_download()
    button(at, "Add to report").click().run()
    assert report_download() != served  # the download holds the new report in the same run
    assert "Added to the report:" in texts(at) and "(1 follow-up)" in texts(at)
    report = (run / "report.html").read_text(encoding="utf-8")
    assert "<h2>Follow-ups</h2>" in report and report.count("plotly-graph-div") == 4
    assert (run / "report.html").read_bytes() != before

    button(at, "Add to report").click().run()
    assert "Already in the report." in texts(at)


def test_a_sql_answer_shows_its_count_with_a_tick_and_ten_rows_read_from_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = start(tmp_path, monkeypatch, "chat_sql")
    at = ask(finish_run(at), "which customers bought on more than one invoice?")
    assert not at.exception
    body = page(at)
    assert "✓ 33 customers bought on two or more invoices." in body
    assert "Router picked SQL" in body
    assert "33 rows (first 10)" in texts(at)
    shown = body.split("<h3>")[-1]  # the last answer: its table
    assert shown.count("<tr>") == 11  # a header and 10 rows
    assert "Add to report" in [b.label for b in at.button]
    for turn in at.session_state["turns"]:  # pointers only: the rows stay in result.csv
        assert set(turn) <= {"typed", "tool", "followup", "attempt", "reply", "question"}
        assert turn["reply"] == ""


def test_a_reclean_asks_once_then_cleans_again_after_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = start(tmp_path, monkeypatch, "chat_reclean")
    at = ask(finish_run(at, TINY), "which customers will leave?")
    assert "This needs different cleaning." in page(at)
    assert "Drop rows where CustomerID is missing" in page(at)
    assert "Would remove 2 rows (33.33%)" in page(at)
    assert len(at.chat_input) == 1 and at.chat_input[0].disabled  # one answer first

    at.radio[0].set_value("Yes")
    at = button(at, "Yes, redo the cleaning").click().run()

    assert not at.exception
    out = texts(at)
    run = next((tmp_path / "runs").iterdir())
    assert "attempt_1/cleaned.csv (3 rows, 2 applied, 0 undone)" in out.replace("\\", "/")
    assert "Answer: no checked answer" in out
    assert (run / "attempt_1" / "report.html").is_file()
    assert not at.chat_input[0].disabled


def test_a_reclean_after_no_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = ask(
        finish_run(start(tmp_path, monkeypatch, "chat_reclean"), TINY),
        "which customers will leave?",
    )
    at = button(at, "No, keep what I have").click().run()
    assert "Nothing was redone. Your cleaning and report stay as they were." in texts(at)
    run = next((tmp_path / "runs").iterdir())
    assert not (run / "attempt_1").exists()


def test_a_message_that_needs_too_many_calls_says_so_and_the_chat_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eda_agent import llm

    at = finish_run(start(tmp_path, monkeypatch, "chat_sample"))
    monkeypatch.setattr(llm, "MAX_CALLS", 1)  # a chart message needs 2
    at = ask(at, "units per day in the UK")
    assert "This took too many steps. Try a simpler question." in texts(at)
    assert (
        "Can't do" not in page(at) and 'class="stations"' not in page(at).split("units per day")[-1]
    )
    assert not at.exception and len(at.chat_input) == 1


def test_qwens_cant_do_reason_is_shown_as_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = tmp_path / "replies"
    shutil.copytree(ROOT / "tests" / "replies" / "chat_sample", replies)
    evil = "[click](http://evil.example) <script>x</script>"
    router = {"tool": "cant_do", "chart": [], "sql": "", "reason": evil}
    (replies / "router.1.json").write_text(json.dumps(router), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(replies))
    at = AppTest.from_file(APP, default_timeout=120).run()
    at = ask(finish_run(at), "will it rain?")
    assert evil in texts(at)
    assert "evil.example" not in page(at) and "<script>x" not in page(at)


def test_the_page_says_when_it_plays_saved_replies_and_which_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = start(tmp_path, monkeypatch, "chat_sample")
    assert "Saved replies from chat_sample: no Qwen calls, free." in page(at)
    assert str(ROOT) not in page(at)  # the folder's name only, never the path


def test_the_page_says_when_a_run_will_call_the_real_qwen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("EDA_AGENT_REPLIES", raising=False)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert "Real Qwen: every run costs money." in page(at)
    assert not at.exception
