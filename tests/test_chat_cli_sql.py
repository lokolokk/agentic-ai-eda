"""The terminal chat with a SQL follow-up (T7). Qwen is replaced by saved replies (chat_sql).

The sample after cleaning has 4,909 rows. Plain DuckDB on the cleaned rows: 33 customers (with a
CustomerID) have 2 or more invoices.
"""

import csv
from datetime import datetime
from pathlib import Path

import pytest
from test_chat_cli import RUN, SAMPLE, run, typing

from eda_agent import cli


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)


def test_a_sql_follow_up_prints_the_checked_count_and_the_rows_and_no_chart(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(Path(__file__).parent / "replies" / "chat_sql"))
    typing(monkeypatch, "", "which customers bought on more than one invoice?", "quit")

    assert run(SAMPLE) == 0

    out = capsys.readouterr().out.splitlines()
    folder = f"{RUN}/followups/1"
    start = out.index("✓ 33 customers bought on two or more invoices.")
    assert out[start + 1] == f"33 rows (first 10), all in {folder}/result.csv"
    assert out[start + 2].startswith("InvoiceNo | ")
    assert len(out[start + 3 :]) == 10 and not any(line.startswith("Chart:") for line in out)
    with (Path(folder) / "result.csv").open(encoding="utf-8", newline="") as file:
        assert len(list(csv.reader(file))) == 34  # the header and 33 customers' first rows


def test_a_result_the_ai_cannot_count_is_printed_without_a_fake_answer_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Plain DuckDB on the cleaned rows: the United Kingdom has 4,746 order lines, Norway 73.
    monkeypatch.setenv(
        "EDA_AGENT_REPLIES", str(Path(__file__).parent / "replies" / "chat_sql_full")
    )
    typing(monkeypatch, "", "order lines per country", "quit")

    assert run(SAMPLE) == 0

    out = capsys.readouterr().out.splitlines()
    folder = f"{RUN}/followups/1"
    start = out.index("The AI did not see this result: code cannot count the rows behind it.")
    assert out[start + 1] == f"7 rows, all in {folder}/result.csv"
    assert out[start + 2 : start + 5] == [
        "Country | order_lines",
        "United Kingdom | 4746",
        "Norway | 73",
    ]
    assert not any(line.startswith(("Can't answer", "No checked answer", "Chart:")) for line in out)
