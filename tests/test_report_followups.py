"""Add to report (T10): a chat answer the user picks goes into the report the chat reads.

Qwen is faked. Same table as test_chat.py (tiny.csv after cleaning: HOLDER 12, MUG 10, LANTERN -2,
no name 4, Total 24). A follow-up's report is the run folder's, or `attempt_<n>/` after a re-clean.
"""

import json
import re
from pathlib import Path

import pytest
from fakes import FakeSend
from test_chat import CANT, CHART, Chat, files, write
from test_chat_reclean import CHART_REPLY, INSPECTOR, NEW_PLAN, RECLEAN
from test_chat_sql import ALL_FIVE, SUMS, sql, total_claim

from eda_agent.graph import chat_resume
from eda_agent.schemas import SavedFollowups, SavedInsights
from eda_agent.steps import add_followup_step


@pytest.fixture(autouse=True)
def _show_every_group(no_masking: None) -> None:
    """Toy tables: see test_mask.py for the hiding rule."""


def added(chat: Chat, folder: Path) -> str:
    return add_followup_step(chat.state(), folder)


def report_of(folder: Path) -> str:
    return (folder / "report.html").read_text("utf-8")


def saved(folder: Path) -> list[str]:
    path = folder / "followups.json"
    return SavedFollowups.model_validate_json(path.read_text("utf-8")).folders


# --- a chart follow-up ---


def test_a_chart_answer_goes_into_the_report_with_its_claim_and_chart(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    state = chat.say("units by product")

    line = added(chat, state["followup"])

    page = report_of(tmp_path)
    assert line == f"Added to the report: {(tmp_path / 'report.html').as_posix()} (1 follow-up)"
    assert saved(tmp_path) == ["followups/1"]
    assert "<h2>Follow-ups</h2>" in page and "<h3>units by product</h3>" in page
    assert "✓ HOLDER sold 12 units." in page
    assert page.count("plotly-graph-div") == 4  # the report's 3 charts and this one


def test_the_report_has_no_follow_ups_section_until_one_is_added(tmp_path: Path) -> None:
    Chat(tmp_path, FakeSend())

    assert "Follow-ups" not in report_of(tmp_path)
    assert not (tmp_path / "followups.json").exists()


def test_adding_the_same_answer_twice_adds_it_once(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    folder = chat.say("units by product")["followup"]
    added(chat, folder)

    line = added(chat, folder)

    assert line == "Already in the report."
    assert saved(tmp_path) == ["followups/1"]
    assert report_of(tmp_path).count("✓ HOLDER sold 12 units.") == 1


def test_two_answers_go_in_the_order_they_were_added(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write(), CHART, write("10", "MUG")))
    first = chat.say("units by product")["followup"]
    second = chat.say("again", first=False)["followup"]

    added(chat, second)
    line = added(chat, first)

    assert saved(tmp_path) == ["followups/2", "followups/1"] and line.endswith("(2 follow-ups)")
    page = report_of(tmp_path)
    assert page.index("again") < page.index("units by product")


def test_a_dropped_claim_is_counted_and_not_shown_as_a_finding(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write(value="13")))  # HOLDER sold 12, not 13
    folder = chat.say("units by product")["followup"]

    added(chat, folder)

    page = report_of(tmp_path)
    assert "13 units" not in page.split("<h2>Follow-ups</h2>")[1].split("<h2>Columns</h2>")[0]
    assert "1 claim dropped" in page


def test_what_the_user_typed_cannot_write_html_into_the_report(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    folder = chat.say("<script>alert(1)</script>")["followup"]

    added(chat, folder)

    assert "<script>alert(1)</script>" not in report_of(tmp_path)


def test_the_runs_other_files_are_untouched(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    folder = chat.say("units by product")["followup"]
    before = files(tmp_path)

    added(chat, folder)

    after = files(tmp_path)
    assert {k for k in after} - {k for k in before} == {"followups.json"}
    changed = {k for k in before if before[k] != after[k]}
    assert changed == {"report.html"}


# --- a SQL follow-up has no chart, and a link to its rows ---


def test_a_sql_answer_that_picked_rows_has_its_claim_and_a_link_to_its_rows(
    tmp_path: Path,
) -> None:
    chat = Chat(tmp_path, FakeSend(sql(ALL_FIVE), total_claim("5", "The query picked 5 rows.")))
    folder = chat.say("list every order line")["followup"]

    added(chat, folder)

    page = report_of(tmp_path)
    assert "✓ The query picked 5 rows." in page
    assert page.count("plotly-graph-div") == 3  # no chart for this answer
    assert '<a href="followups/1/result.csv">' in page


def test_a_sql_answer_the_ai_could_not_count_says_so_and_links_its_rows(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(SUMS)))
    folder = chat.say("units per product")["followup"]

    added(chat, folder)

    page = report_of(tmp_path)
    assert "The AI did not see this result: code cannot count the rows behind it." in page
    assert '<a href="followups/1/result.csv">' in page


# --- which report ---


def test_after_a_re_clean_the_answer_goes_into_the_attempts_report(tmp_path: Path) -> None:
    chat = Chat(
        tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN, CHART_REPLY, write(), CHART, write())
    )
    chat.say("which customers will leave?")
    chat_resume(chat.graph, chat.thread, True)
    first_report = (tmp_path / "report.html").read_bytes()
    folder = chat.say("units by product", first=False)["followup"]

    line = added(chat, folder)

    attempt = tmp_path / "attempt_1"
    assert line.startswith(f"Added to the report: {(attempt / 'report.html').as_posix()}")
    assert saved(attempt) == ["followups/1"] and not (tmp_path / "followups.json").exists()
    assert "✓ HOLDER sold 12 units." in report_of(attempt)
    assert (tmp_path / "report.html").read_bytes() == first_report  # the first report stays


def test_a_link_from_the_attempts_report_climbs_out_of_its_folder(tmp_path: Path) -> None:
    chat = Chat(
        tmp_path,
        FakeSend(
            RECLEAN,
            INSPECTOR,
            NEW_PLAN,
            CHART_REPLY,
            write(),
            sql(ALL_FIVE),
            total_claim("3", "3 rows."),
        ),
    )
    chat.say("which customers will leave?")
    chat_resume(chat.graph, chat.thread, True)
    folder = chat.say("list every order line", first=False)["followup"]

    added(chat, folder)

    assert '<a href="../followups/1/result.csv">' in report_of(tmp_path / "attempt_1")


def test_the_insights_of_the_run_are_never_changed(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    folder = chat.say("units by product")["followup"]
    run_insights = (tmp_path / "insights.json").read_bytes()
    follow_up = (folder / "insights.json").read_bytes()

    added(chat, folder)

    assert (tmp_path / "insights.json").read_bytes() == run_insights
    assert (folder / "insights.json").read_bytes() == follow_up
    assert json.loads(follow_up)["question"] == "units by product"


def test_cant_do_is_not_something_to_add(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CANT))
    state = chat.say("will it rain?")

    assert state["followup"] is None  # the CLI has nothing to hand to add


# --- what the section keeps from the terminal and the main report ---

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
SECTION = re.compile(r"<h2>Follow-ups</h2>.*?(?=<h2>Columns</h2>)", re.DOTALL)


def without_the_section(page: str) -> str:
    """The page as it was before `add`: no section, and plotly's random ids made equal."""
    return UUID.sub("ID", SECTION.sub("", page))


def test_a_claim_hidden_by_the_five_row_rule_is_not_called_unconfirmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("eda_agent.stages.mask.MIN_ROWS", 5)  # the real rule: HOLDER has 1 row
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    folder = chat.say("units by product")["followup"]

    added(chat, folder)

    section = SECTION.search(report_of(tmp_path)).group()
    assert "1 claim hidden from the AI (fewer than 5 rows behind it)" in section
    assert "could not confirm" not in section and "dropped" not in section


def test_a_wrong_number_and_a_hidden_claim_are_counted_apart(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write(value="13")))  # HOLDER sold 12, not 13
    folder = chat.say("units by product")["followup"]

    added(chat, folder)

    section = SECTION.search(report_of(tmp_path)).group()
    assert "1 claim dropped: code could not confirm it." in section and "hidden" not in section


def test_a_warning_on_a_kept_claim_is_shown_under_it(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    folder = chat.say("units by product")["followup"]
    saved_insights = SavedInsights.model_validate_json(
        (folder / "insights.json").read_text("utf-8")
    )
    saved_insights.claims[0].notes.append("⚠ the fix for Quantity was undone")
    (folder / "insights.json").write_text(saved_insights.model_dump_json(), encoding="utf-8")

    added(chat, folder)

    section = SECTION.search(report_of(tmp_path)).group()
    assert section.index("✓ HOLDER sold 12 units.") < section.index(
        "⚠ the fix for Quantity was undone"
    )


def test_the_answer_comes_first(tmp_path: Path) -> None:
    def claim(group: str, value: str, answer: bool) -> dict:
        return {
            "kind": "total", "table": "T1", "group": group, "value": value,
            "text": f"{group} sold {value} units.", "answer": answer,
        }  # fmt: skip

    both = json.dumps(
        {"cannot_answer": "", "claims": [claim("MUG", "10", False), claim("HOLDER", "12", True)]}
    )
    chat = Chat(tmp_path, FakeSend(CHART, both))
    folder = chat.say("units by product")["followup"]

    added(chat, folder)

    section = SECTION.search(report_of(tmp_path)).group()
    assert section.index("HOLDER sold 12 units.") < section.index("MUG sold 10 units.")


# --- "the report gets a Follow-ups section and nothing else in it changes" ---


def test_nothing_else_in_the_report_changes(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    folder = chat.say("units by product")["followup"]
    before = report_of(tmp_path)

    added(chat, folder)

    assert without_the_section(report_of(tmp_path)) == without_the_section(before)


def test_nothing_else_in_the_attempts_report_changes(tmp_path: Path) -> None:
    chat = Chat(
        tmp_path, FakeSend(RECLEAN, INSPECTOR, NEW_PLAN, CHART_REPLY, write(), CHART, write())
    )
    chat.say("which customers will leave?")
    chat_resume(chat.graph, chat.thread, True)
    folder = chat.say("units by product", first=False)["followup"]
    before = report_of(tmp_path / "attempt_1")

    added(chat, folder)

    assert without_the_section(report_of(tmp_path / "attempt_1")) == without_the_section(before)
