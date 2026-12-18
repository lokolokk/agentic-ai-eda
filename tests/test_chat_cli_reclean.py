"""The terminal chat with a re-clean (T9). Qwen is replaced by saved replies (chat_reclean).

tiny.csv has 6 rows; the first run drops the copy (5 left). The re-clean also drops the rows with
no CustomerID: 2 of the 6 input rows (33.33%), leaving 3 rows and 22 units (hand count).
"""

from datetime import datetime
from pathlib import Path

import pytest
from test_chat_cli import FOLLOW_UP, RUN, TINY, run, typing

from eda_agent import cli
from eda_agent.schemas import Operation, Pending, RedoAsk

REDO = "Redo? [y/n] "
CHANGES = [
    "This needs different cleaning:",
    "  new: drop rows where CustomerID is missing -> 2 rows (33.33%)",
    "  no longer planned: drop rows where Quantity < 0",
]


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_masking: None) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(Path(__file__).parent / "replies" / "chat_reclean"))

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)


def test_the_changes_are_listed_and_y_redoes_the_cleaning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts = typing(monkeypatch, "", "which customers will leave?", "y", "quit")

    assert run(TINY) == 0

    out = capsys.readouterr().out.splitlines()
    start = out.index(CHANGES[0])
    assert out[start : start + 3] == CHANGES
    assert prompts[-2:] == [REDO, FOLLOW_UP]
    attempt = f"{RUN}/attempt_1"
    assert out[-3:] == [
        f"Cleaned: {attempt}/cleaned.csv (3 rows, 2 applied, 0 undone)",
        "Answer: HOLDER sold 12 units.",
        f"Report: {attempt}/report.html (0 findings, 3 charts, 0 dropped)",
    ]
    assert (Path(attempt) / "report.html").is_file() and (Path(RUN) / "report.html").is_file()


def test_n_changes_nothing_and_the_chat_goes_on(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts = typing(monkeypatch, "", "which customers will leave?", "n", "quit")

    assert run(TINY) == 0

    assert (
        "Nothing was redone. Your cleaning and report stay as they were.\n"
        in capsys.readouterr().out
    )
    assert prompts[-2:] == [REDO, FOLLOW_UP] and not (Path(RUN) / "attempt_1").exists()


@pytest.mark.parametrize("answer", ["", "maybe", "yes please?"])
def test_anything_but_y_or_yes_is_a_no(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], answer: str
) -> None:
    typing(monkeypatch, "", "which customers will leave?", answer, "quit")

    assert run(TINY) == 0

    assert "Nothing was redone" in capsys.readouterr().out
    assert not (Path(RUN) / "attempt_1").exists()


def test_the_end_of_the_input_at_the_question_is_a_no_and_the_chat_ends_cleanly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    typing(monkeypatch, "", "which customers will leave?")  # then EOF at "Redo?"

    assert run(TINY) == 0

    assert "Nothing was redone" in capsys.readouterr().out
    assert not (Path(RUN) / "attempt_1").exists()


def test_the_redo_question_is_asked_even_with_yes(monkeypatch: pytest.MonkeyPatch) -> None:
    # --yes approves the pipeline's operations; a re-clean in a chat is still your call.
    prompts = typing(monkeypatch, "", "which customers will leave?", "y", "quit")

    run(TINY)  # run() passes --yes

    assert REDO in prompts


def test_the_question_lists_a_lossless_change_and_a_dropped_one_in_code_words() -> None:
    operation = {
        "issue_id": "I2", "op": "drop_duplicates", "column": "", "operator": "", "value": "",
        "method": "", "target_type": "", "mapping": [], "reason": "r",
    }  # fmt: skip
    new = Pending.model_validate(
        {
            "issue_id": "I2", "severity": "MEDIUM", "explanation": "x", "restore": False,
            "operation": operation,
            "impact": {"issue_id": "I2", "count": 79, "unit": "rows", "pct": 1.58},
        }
    )  # fmt: skip
    trim = Operation.model_validate(
        {**new.operation.model_dump(), "op": "trim_whitespace", "column": "Description"}
    )

    lines = cli.redo_lines(RedoAsk(pending=[new], also_runs=[trim], dropped=[trim]))

    assert lines == [
        "This needs different cleaning:",
        "  new: drop duplicate rows -> 79 rows (1.58%)",
        "  also, by itself: trim spaces in Description",
        "  no longer planned: trim spaces in Description",
    ]
