"""A message that crashes inside a tool must not end the chat (PRD: "a message that fails prints one
line and the chat goes on"), and a table too big for the SQL memory cap is one clean line.

Like a shop till that jams on one sale: the queue behind it still gets served.
Qwen is replaced by saved replies (tiny: router.1 picks a chart, router.2 is a Can't do).
"""

from datetime import datetime
from pathlib import Path

import duckdb
import pytest
from test_chat_cli import FOLLOW_UP, RUN, TINY, replies, run, typing

from eda_agent import cli, steps
from eda_agent.stages import sql

NOTHING = "Nothing to add yet: ask a question first.\n"


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_masking: None) -> None:
    monkeypatch.chdir(tmp_path)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)


def jam_the_chart_tool(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    """The chart tool fails the first time it runs, with `error`."""
    real = steps.chart_tool_step
    calls = []

    def jammed(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise error
        return real(*args, **kwargs)

    monkeypatch.setattr(steps, "chart_tool_step", jammed)


def test_a_tool_crash_is_one_line_with_no_values_and_the_next_message_works(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")
    jam_the_chart_tool(monkeypatch, ValueError("the cell said hunter2"))
    prompts = typing(monkeypatch, "", "units by product", "will it rain?", "quit")

    assert run(TINY) == 0

    seen = capsys.readouterr()
    assert "ValueError" in seen.err
    assert "hunter2" not in seen.err + seen.out  # an error text may quote a cell of the data
    assert "Traceback" not in seen.err
    assert prompts.count(FOLLOW_UP) == 3  # the chat asked again after the crash
    assert "The data has no weather." in seen.out  # message 2 got its answer


def test_a_database_error_does_not_end_the_chat(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")
    jam_the_chart_tool(monkeypatch, duckdb.IOException("cannot read /secret/place"))
    typing(monkeypatch, "", "units by product", "add", "quit")

    assert run(TINY) == 0

    seen = capsys.readouterr()
    assert "IOException" in seen.err and "/secret/place" not in seen.err
    assert seen.out.endswith(NOTHING)  # a crashed message leaves nothing to add
    assert not (Path(RUN) / "followups.json").exists()


def test_a_crash_while_adding_to_the_report_does_not_end_the_chat(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies(monkeypatch, "tiny")

    def disk_full(*args, **kwargs):
        raise OSError("No space left on device: report.html")

    monkeypatch.setattr(cli, "add_followup_step", disk_full)
    prompts = typing(monkeypatch, "", "units by product", "add", "quit")

    assert run(TINY) == 0

    seen = capsys.readouterr()
    assert "OSError" in seen.err and "report.html" not in seen.err
    assert prompts[-1] == FOLLOW_UP and len(prompts) == 4  # it asked again after `add` failed


def test_a_table_over_the_memory_cap_is_a_clean_sql_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Loading the table into memory happens before the cap is set. If the table is bigger than
    the cap, that is a DuckDB error: it must come out as SqlError, never as a crash. (A real
    table over 1 GB is too big for a test, so the cap is made tiny instead.)"""
    table = tmp_path / "data.parquet"
    duckdb.execute(f"COPY (SELECT range AS n FROM range(200000)) TO '{table.as_posix()}'")
    tiny_cap = tuple(
        "SET memory_limit = '1MB'" if s.startswith("SET memory_limit") else s for s in sql.LOCKS
    )
    monkeypatch.setattr(sql, "LOCKS", tiny_cap)

    with pytest.raises(sql.SqlError) as raised:
        sql.run_sql(table, "SELECT count(*) FROM data")

    assert "memory" in str(raised.value).lower()
    assert "\n" not in str(raised.value)
