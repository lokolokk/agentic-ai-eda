"""Text from Qwen is printed to the terminal with control characters turned into spaces.

A line like `ESC[2J` clears the screen and `ESC[8m` hides what follows, so Qwen's words (or a cell
quoted in them) could rewrite what the user sees. Like a shop's printed receipt: the printer
prints the letters, never the printer's own commands.
Qwen is replaced by saved replies: tiny's, copied into a temp folder and edited there.
"""

import json
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from test_chat_cli import ROOT, TINY, replies, run, typing

from eda_agent import cli
from eda_agent.llm import LLMError
from eda_agent.schemas import Impact, Operation, Pending, RedoAsk

ESC = "\x1b"


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_masking: None) -> None:
    monkeypatch.chdir(tmp_path)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)


def edited_replies(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, **changes: dict) -> None:
    """tiny's saved replies in a temp folder, some changed: `insight_write_2={...}` merges the
    dict into `insight_write.2.json`."""
    folder = tmp_path / "replies"
    shutil.copytree(ROOT / "replies" / "tiny", folder)
    for name, edit in changes.items():
        agent, number = name.rsplit("_", 1)
        path = folder / f"{agent}.{number}.json"
        data = json.loads(path.read_text("utf-8"))
        path.write_text(json.dumps({**data, **edit}), "utf-8")
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(folder))


def test_plain_turns_control_characters_into_spaces_and_keeps_lines() -> None:
    assert cli._plain(f"a{ESC}[2Jb") == "a [2Jb"
    assert cli._plain("one\ntwo") == "one\ntwo"  # lines stay lines
    assert cli._plain("tab\there") == "tab here"
    assert cli._plain("✓ 2,895 — café") == "✓ 2,895 — café"  # normal text is untouched


def test_a_cant_do_reason_is_printed_without_escape_codes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edited_replies(monkeypatch, tmp_path, router_2={"reason": f"{ESC}[2JNo weather{ESC}[8m."})
    typing(monkeypatch, "", "units by product", "will it rain?", "quit")

    run(TINY)

    out = capsys.readouterr().out
    assert ESC not in out
    assert "No weather" in out


def test_a_checked_claim_and_a_cannot_answer_line_have_no_escape_codes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claim = {
        "kind": "total",
        "table": "T1",
        "group": "HOLDER",
        "value": "12",
        "text": f"HOLDER sold 12 units.{ESC}[K",
        "answer": True,
    }
    edited_replies(monkeypatch, tmp_path, insight_write_2={"claims": [claim]})
    typing(monkeypatch, "", "units by product", "quit")

    run(TINY)

    out = capsys.readouterr().out
    assert ESC not in out
    assert "✓ HOLDER sold 12 units." in out


def test_the_redo_list_has_no_escape_codes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    gone = Operation(
        issue_id="I1",
        op="trim_whitespace",
        column=f"Name{ESC}[2J",
        operator="",
        value="",
        method="",
        target_type="",
        mapping=[],
        reason="",
    )
    typing(monkeypatch, "n")

    cli.ask_redo(RedoAsk(dropped=[gone]))

    assert capsys.readouterr().out == (
        "This needs different cleaning:\n  no longer planned: trim spaces in Name [2J\n"
    )


def test_the_approval_prompt_has_no_escape_codes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The prompt holds a column name from the file and Qwen's explanation."""
    operation = Operation(
        issue_id="I1", op="drop_rows_where", column=f"Qty{ESC}[2J", operator="<", value="0",
        method="", target_type="", mapping=[], reason="",
    )  # fmt: skip
    pending = Pending(
        issue_id="I1",
        operation=operation,
        impact=Impact(issue_id="I1", count=3, unit="rows", pct=1.0),
        severity="high",
        explanation=f"Negative quantities.{ESC}[8m",
        restore=False,
    )
    prompts = typing(monkeypatch, "y")

    cli.ask_each([pending])

    assert ESC not in prompts[0] + capsys.readouterr().out
    assert "drop rows where Qty [2J < 0" in prompts[0]


def test_an_llm_error_line_has_no_escape_codes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def failed(*args, **kwargs):
        raise LLMError(f"Qwen call failed: {ESC}[2JBadRequestError")

    replies(monkeypatch, "tiny")
    monkeypatch.setattr(cli, "chat_message", failed)
    typing(monkeypatch, "", "units by product", "quit")

    run(TINY)

    err = capsys.readouterr().err
    assert ESC not in err
    assert "Error: Qwen call failed: [2JBadRequestError" in err
