"""`add` in the terminal chat (T10): the answer on screen goes into the report.

Qwen is replaced by saved replies. tiny.csv: HOLDER sold 12 units. With the real hiding rule HOLDER
has 1 row and Qwen is never shown it, so these tests turn the rule off, as test_chat_cli.py does.
"""

from datetime import datetime
from pathlib import Path

import pytest
from test_chat_cli import FOLLOW_UP, RUN, TINY, replies, run, typing

from eda_agent import cli

NOTHING = "Nothing to add yet: ask a question first.\n"
ADDED = f"Added to the report: {RUN}/report.html (1 follow-up)\n"


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_masking: None) -> None:
    monkeypatch.chdir(tmp_path)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)


def test_add_puts_the_answer_on_screen_into_the_report(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "add", "quit")

    assert run(TINY) == 0

    assert capsys.readouterr().out.endswith(ADDED)
    page = (Path(RUN) / "report.html").read_text("utf-8")
    assert "✓ HOLDER sold 12 units." in page and "<h3>units by product</h3>" in page


def test_add_before_any_question_has_nothing_to_add(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "add", "quit")

    run(TINY)

    assert capsys.readouterr().out.endswith(NOTHING)
    assert not (Path(RUN) / "followups.json").exists()


def test_add_after_a_cant_do_has_nothing_to_add_and_not_the_chart_before(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "will it rain?", "add", "quit")

    run(TINY)

    assert capsys.readouterr().out.endswith(NOTHING)
    assert not (Path(RUN) / "followups.json").exists()


def test_add_after_a_message_that_failed_has_nothing_to_add(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = tmp_path / "replies"
    folder.mkdir()
    for path in (Path(__file__).parent / "replies" / "tiny").glob("*.json"):
        if path.name != "router.2.json":  # the second message has no saved reply: it fails
            (folder / path.name).write_text(path.read_text("utf-8"), encoding="utf-8")
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(folder))
    typing(monkeypatch, "", "units by product", "and by month", "add", "quit")

    run(TINY)

    captured = capsys.readouterr()
    assert "Error: no saved reply 2 for router" in captured.err
    assert captured.out.endswith(NOTHING)  # not the chart before it
    assert not (Path(RUN) / "followups.json").exists()


def test_adding_twice_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "add", "add", "quit")

    run(TINY)

    assert capsys.readouterr().out.endswith(ADDED + "Already in the report.\n")


def test_add_is_not_a_question_for_qwen(monkeypatch: pytest.MonkeyPatch) -> None:
    replies(monkeypatch, "tiny")  # no router reply is left for a second message: add never asks
    prompts = typing(monkeypatch, "", "units by product", "add", "quit")

    assert run(TINY) == 0

    assert prompts[-2:] == [FOLLOW_UP, FOLLOW_UP]
