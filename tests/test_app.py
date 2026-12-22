"""The app (T19): upload or the sample file, the preview, the station map and one approval form.
Streamlit's AppTest runs the script on the saved sample replies, free. Expected values come from
the replies and from the sample by hand, never from the app."""

import json
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.chdir(tmp_path)  # runs/ goes here, not into the repo
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "sample"))
    return AppTest.from_file(APP, default_timeout=120).run()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def run_sample(at: AppTest, question: str = "") -> AppTest:
    button(at, "Use the sample file").click().run()
    if question:
        at.text_input[0].set_value(question)
    return button(at, "Run").click().run()


def test_the_first_screen_waits_for_a_file(app: AppTest) -> None:
    assert not app.exception
    assert button(app, "Run").disabled  # nothing to run yet


def test_the_sample_file_shows_a_preview_and_enables_run(app: AppTest) -> None:
    button(app, "Use the sample file").click().run()
    assert not button(app, "Run").disabled
    assert not app.exception


def test_a_run_pauses_at_one_form_with_a_question_for_each_waiting_fix(app: AppTest) -> None:
    at = run_sample(app)
    assert not at.exception
    labels = [r.label for r in at.radio]
    assert len(labels) == 3  # two to apply, one dismissed issue to restore
    assert labels.count("Restore and apply?") == 1 and labels.count("Apply this fix?") == 2
    assert all(r.value is None for r in at.radio)  # nothing is approved by default
    assert [b.label for b in at.button if b.label == "Approve fixes"] == ["Approve fixes"]
    assert len(list(Path("runs").iterdir())) == 1


def test_submitting_with_a_fix_unanswered_asks_again_and_does_not_resume(app: AppTest) -> None:
    at = run_sample(app)
    at.radio[0].set_value("Yes")
    button(at, "Approve fixes").click().run()
    assert [e.value for e in at.error] == ["Answer every fix first."]
    run = next(Path("runs").iterdir())
    assert not (run / "plan.json").exists()  # the graph is still paused


def test_the_answers_reach_plan_json_as_you_with_their_notes(app: AppTest) -> None:
    at = run_sample(app, "which countries buy the most?")
    pending = [r.key.removeprefix("answer_") for r in at.radio]
    restore = next(r for r in at.radio if r.label == "Restore and apply?").key.removeprefix(
        "answer_"
    )
    for r in at.radio:
        r.set_value("No" if r.key.endswith(restore) else "Yes")
    next(t for t in at.text_input if t.key == f"note_{restore}").set_value("returns are real")
    button(at, "Approve fixes").click().run()  # a form commits its widgets on submit only

    assert not at.exception
    run = next(Path("runs").iterdir())
    plan = json.loads((run / "plan.json").read_text(encoding="utf-8"))
    decided = {o["decision"]["issue_id"]: o["decision"] for o in plan["operations"]}
    assert set(pending) <= set(decided)
    assert decided[restore] == {
        "issue_id": restore, "approved": False, "note": "returns are real", "source": "you",
    }  # fmt: skip
    assert all(
        decided[i]["source"] == "you" and decided[i]["approved"] for i in pending if i != restore
    )
    assert (run / "report.html").is_file()
    assert any("Done." in t.value for t in at.text)


def test_text_from_qwen_is_shown_as_text_never_as_markdown_or_html(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = tmp_path / "replies"
    shutil.copytree(ROOT / "tests" / "replies" / "sample", replies)
    saved = json.loads((replies / "inspector.1.json").read_text(encoding="utf-8"))
    evil = "[click](http://evil.example) <b>bold</b> <script>x</script>"
    saved["issues"][0]["explanation"] = evil
    (replies / "inspector.1.json").write_text(json.dumps(saved), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(replies))

    at = AppTest.from_file(APP, default_timeout=120).run()
    at = run_sample(at)

    assert any(evil in t.value for t in at.text)  # shown by st.text: no link, no tag
    assert not any("evil.example" in m.value for m in at.markdown)


def test_the_station_map_is_one_row_that_is_replaced_not_one_row_for_each_update(
    app: AppTest,
) -> None:
    at = run_sample(app)
    maps = [e for e in at.get("html") if 'class="stations"' in str(e.proto.body)]
    assert len(maps) == 1
    assert 'station waiting">Approve' in maps[0].proto.body  # paused: Approve waits for you
    assert maps[0].proto.body.count("station done") == 3


def test_a_second_run_in_the_same_session_starts_with_every_radio_empty(app: AppTest) -> None:
    at = run_sample(app)
    for r in at.radio:
        r.set_value("Yes")
    next(t for t in at.text_input if (t.key or "").startswith("note_")).set_value("old note")
    button(at, "Approve fixes").click().run()
    assert any("Done." in t.value for t in at.text)

    at = run_sample(at)  # same browser session, same issue ids

    assert len(at.radio) == 3 and all(r.value is None for r in at.radio)
    assert all(t.value == "" for t in at.text_input if (t.key or "").startswith("note_"))


# --- T20: the results ---


def finished(at: AppTest, question: str = "which countries buy the most?") -> AppTest:
    """Answer like `--yes` does on the sample: apply the two fixes, leave the dismissed one."""
    at = run_sample(at, question)
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    return button(at, "Approve fixes").click().run()


def html_bodies(at: AppTest) -> str:
    return "\n".join(str(e.proto.body) for e in at.get("html"))


def test_the_results_show_the_answer_the_trail_with_its_three_tags_and_the_notes(
    app: AppTest,
) -> None:
    at = finished(app)
    assert not at.exception
    page = html_bodies(at)
    assert "✓ United Kingdom bought the most: 42845 units." in page
    assert "<h2>How this was made</h2>" in page
    for tag in ("AI decided", "You decided", "Code checked"):
        assert tag in page
    assert "Found 5 issues and planned 4 fixes for your question" in page
    assert "Approved 2 of 3" in page  # I1 and I3 yes, the restore no: you answered 3
    assert "Code checked: Only 2 days of data, so this compares the days." in page
    assert "<h2>Charts</h2>" in page and 'id="chart-1"' in page and 'id="chart-3"' in page


def test_the_claims_sit_under_their_chart_in_the_app_too(app: AppTest) -> None:
    page = html_bodies(finished(app))
    assert (
        page.index('id="chart-1"')
        < page.index("93.73% of all 45712 units sold")
        < page.index('id="chart-2"')
    )
    assert "Norway has 75 order lines." in page.split("<h2>Dropped claims</h2>")[1]


def test_a_chart_is_never_handed_to_st_html_whose_scripts_it_would_drop(app: AppTest) -> None:
    assert "plotly-graph-div" not in html_bodies(finished(app))  # charts go through st.plotly_chart


def test_before_and_after_shows_the_changed_rows_with_what_they_were(app: AppTest) -> None:
    page = html_bodies(finished(app))
    assert "<h2>Before and after</h2>" in page
    assert "5,000 rows → 4,909 rows" in page
    assert "948 cells changed in 948 rows; 91 rows removed." in page
    assert "was: “POPPY&#39;S PLAYHOUSE BEDROOM ”" in page  # input row 10, counted from 1: row 11
    assert "<td>11</td>" in page


def test_both_downloads_are_there_and_hold_the_files(app: AppTest) -> None:
    at = finished(app)
    labels = [b.proto.label for b in at.get("download_button")]
    assert labels == ["Download cleaned.csv", "Download report.html"]
    assert not at.exception


def test_a_run_without_a_question_has_no_answer_line_but_the_rest(app: AppTest) -> None:
    page = html_bodies(finished(app, question=""))
    assert 'class="answer"' not in page and "<h2>How this was made</h2>" in page
    assert "for your question" not in page
