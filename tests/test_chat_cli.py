"""The terminal chat: `eda-agent <csv> --chat` (plan rule 11). Qwen is replaced by saved replies.

tiny.csv: after cleaning, HOLDER sold 12 units of 24. The sample's follow-up (replies in
chat_sample: the sample's replies plus two) is the United Kingdom's order lines per day, 2895
and 1851 (plain DuckDB on the cleaned rows).
"""

import io
import sys
from datetime import datetime
from pathlib import Path

import pytest

from eda_agent import cli, llm

ROOT = Path(__file__).parent
SAMPLE = ROOT.parent / "samples" / "online_retail_5k.csv"
TINY = ROOT / "fixtures" / "tiny.csv"
OPENING = "What do you want to find out? (Enter to skip) "
FOLLOW_UP = "Ask a follow-up: "
RUN = "runs/2026-12-07_143005"


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)


def replies(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "replies" / name))


def typing(monkeypatch: pytest.MonkeyPatch, *typed: str) -> list[str]:
    """Type these lines; when they run out the input ends (EOF). Returns the prompts shown."""
    prompts: list[str] = []
    lines = iter(typed)

    def fake_input(prompt: str = "") -> str:
        prompts.append(prompt)
        try:
            return next(lines)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)
    return prompts


def run(csv: Path, *args: str) -> int:
    return cli.main([str(csv), "--yes", "--chat", *args])


# --- the opening question ---


def test_it_asks_what_you_want_to_find_out_then_runs_the_pipeline(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")
    prompts = typing(monkeypatch, "", "quit")

    assert run(TINY) == 0

    assert prompts == [OPENING, FOLLOW_UP]
    assert "Report: runs/2026-12-07_143005/report.html" in capsys.readouterr().out
    assert (Path(RUN) / "report.html").is_file()


def test_what_you_type_is_the_question_of_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "which products sell?", "quit")

    run(TINY)

    assert '"question": "which products sell?"' in (Path(RUN) / "insights.json").read_text("utf-8")


def test_a_question_on_the_command_line_is_not_asked_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replies(monkeypatch, "tiny")
    prompts = typing(monkeypatch, "quit")

    run(TINY, "--question", "which products sell?")

    assert prompts == [FOLLOW_UP]


def test_without_chat_nothing_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    replies(monkeypatch, "tiny")
    prompts = typing(monkeypatch)

    assert cli.main([str(TINY), "--yes"]) == 0

    assert prompts == []


# --- follow-ups ---


def test_a_chart_follow_up_prints_its_checked_claims_and_where_the_chart_is(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_masking: None
) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "quit")

    run(TINY)

    out = capsys.readouterr().out
    assert out.endswith(
        "✓ HOLDER sold 12 units.\nChart: runs/2026-12-07_143005/followups/1/chart.html\n"
    )
    assert (Path(RUN) / "followups" / "1" / "chart.html").is_file()


def test_the_sample_follow_up_shows_kept_claims_and_counts_the_dropped(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Real hiding rule: both days have far more than 5 rows. The third claim says 1900, not 1851.
    replies(monkeypatch, "chat_sample")
    typing(monkeypatch, "", "order lines per day in the UK", "quit")

    run(SAMPLE)

    assert capsys.readouterr().out.endswith(
        "✓ On 2010-12-01 the United Kingdom had 2895 order lines.\n"
        "✓ 2010-12-01 was the busiest day for the United Kingdom: 2895 order lines.\n"
        "1 claim dropped: the numbers could not be confirmed\n"
        "Chart: runs/2026-12-07_143005/followups/1/chart.html\n"
    )


def test_a_cant_do_prints_its_one_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_masking: None
) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "will it rain?", "quit")

    run(TINY)

    assert capsys.readouterr().out.endswith("The data has no weather.\n")
    assert (Path(RUN) / "cant_do.jsonl").is_file()


def test_blank_lines_are_skipped_and_add_has_nothing_to_add_yet(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")  # no router reply is left for these: they never reach Qwen
    typing(monkeypatch, "", "", "   ", "add", "quit")

    assert run(TINY) == 0

    assert capsys.readouterr().out.endswith("Nothing to add yet: ask a question first.\n")


def test_the_end_of_the_input_ends_the_chat_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "")  # then EOF at the follow-up prompt

    assert run(TINY) == 0


def test_a_message_that_needs_too_many_calls_stops_and_the_chat_goes_on(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_masking: None
) -> None:
    replies(monkeypatch, "tiny")
    monkeypatch.setattr(llm, "MAX_CALLS", 1)  # a chart message needs 2: router, then the write
    typing(monkeypatch, "", "units by product", "will it rain?", "quit")

    assert run(TINY) == 0

    out = capsys.readouterr().out
    assert "This took too many steps. Try a simpler question.\n" in out
    assert out.endswith("The data has no weather.\n")


def test_a_qwen_failure_on_the_first_message_is_one_line_and_the_chat_goes_on(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = tmp_path / "replies"
    folder.mkdir()
    for path in (ROOT / "replies" / "tiny").glob("*.json"):
        if path.name != "router.1.json":  # the first router call has no saved reply
            (folder / path.name).write_text(path.read_text("utf-8"), encoding="utf-8")
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(folder))
    typing(monkeypatch, "", "units by product", "will it rain?", "quit")

    assert run(TINY) == 0

    captured = capsys.readouterr()
    assert "Error: no saved reply 1 for router" in captured.err
    assert captured.out.endswith("The data has no weather.\n")  # the chat still had its start


def test_the_chat_output_is_utf_8_even_when_the_console_is_cp1252(
    monkeypatch: pytest.MonkeyPatch, no_masking: None
) -> None:
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "quit")
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", console)

    assert run(TINY) == 0

    console.flush()
    assert "✓ HOLDER sold 12 units." in raw.getvalue().decode("utf-8")


def test_a_claim_about_a_group_with_few_rows_is_dropped_for_the_right_reason(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The real rule: HOLDER has 1 row, so Qwen was not shown it. That is not a wrong number.
    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "quit")

    run(TINY)

    assert capsys.readouterr().out.endswith(
        "No checked answer\n"
        "1 claim dropped: hidden from the AI (fewer than 5 rows behind it)\n"
        "Chart: runs/2026-12-07_143005/followups/1/chart.html\n"
    )


def test_ctrl_c_while_a_message_runs_is_one_line_and_keeps_the_files(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def stopped(*args: object, **kwargs: object) -> dict:
        raise KeyboardInterrupt

    replies(monkeypatch, "tiny")
    typing(monkeypatch, "", "units by product", "quit")
    monkeypatch.setattr(cli, "chat_message", stopped)

    assert run(TINY) == 130

    assert "Stopped. Files written so far are kept in runs/2026-12-07_143005\n" in (
        capsys.readouterr().err
    )
    assert (Path(RUN) / "report.html").is_file()
