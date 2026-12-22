"""T18: a chat is ready for the app. Each chat has its own graph, so its own 8-call count (nothing
shared between browser sessions), and the rows of a SQL answer are read from the follow-up's
result.csv: the chat state keeps none. Qwen is faked throughout."""

from pathlib import Path

import pytest
from fakes import FakeSend
from test_chat import CANT, CHART, Chat, write
from test_chat_sql import FOUR, sql, total_claim

from eda_agent import llm
from eda_agent.llm import TooManySteps
from eda_agent.schemas import SavedInsights, TotalsRow, TotalsTable
from eda_agent.steps import PREVIEW, followup_rows, rows_text

# --- one graph per chat ---


def folder(root: Path, name: str) -> Path:
    path = root / name
    path.mkdir()
    return path


class Nested(FakeSend):
    """On its first call, runs a whole message on another chat (the browser sessions interleave)."""

    def __init__(self, *texts: str, during: object) -> None:
        super().__init__(*texts)
        self.during = during

    def __call__(self, messages, name, schema):
        if not self.calls:
            self.during()
        return super().__call__(messages, name, schema)


def test_two_chats_each_stop_at_their_own_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "MAX_CALLS", 1)  # a chart message needs 2 calls
    a = Chat(folder(tmp_path, "a"), FakeSend(CHART, CANT), thread="a")
    b = Chat(folder(tmp_path, "b"), FakeSend(CHART, CANT), thread="b")

    for chat in (a, b):
        with pytest.raises(TooManySteps):
            chat.say("units by product")
    for chat in (a, b):  # each starts its next message fresh, with its own 1 call
        assert chat.say("will it rain?", first=False)["reply"] == "The data has no weather."


def test_another_chats_message_does_not_reset_this_chats_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "MAX_CALLS", 2)  # exactly what a chart message needs
    b = Chat(folder(tmp_path, "b"), FakeSend(CHART, write()), thread="b")
    a = Chat(
        folder(tmp_path, "a"), Nested(CHART, write(), during=lambda: b.say("units by product"))
    )

    state = a.say("units by product")  # B ran a whole message in the middle of A's

    assert state["followup"] is not None and len(a.send.calls) == 2
    assert len(b.send.calls) == 2  # and B got its own full count too


# --- the rows of a SQL answer are not in the chat state ---


def test_the_state_never_holds_the_rows_of_a_sql_answer(tmp_path: Path) -> None:
    chat = Chat(
        tmp_path,
        FakeSend(sql(FOUR), total_claim("4", "The query picked 4 rows.")),
    )

    chat.say("list the order lines")

    config = {"configurable": {"thread_id": "chat"}}
    states = [s.values for s in chat.graph.get_state_history(config)]
    assert states and all(not v.get("reply") for v in states)  # no rows, no row count line
    assert (tmp_path / "followups" / "1" / "result.csv").is_file()  # they are in the file


# --- reading the rows back from the folder ---


def folder_with(tmp_path: Path, csv_text: str, count: int) -> Path:
    folder = tmp_path / "followups" / "1"
    folder.mkdir(parents=True)
    (folder / "result.csv").write_text(csv_text, encoding="utf-8")
    total = TotalsRow(label="Total", value=count, kind="total", n=count)
    from eda_agent.stages.sql import sql_table

    table: TotalsTable = sql_table(count, counted=True)
    assert table.rows == [total]
    saved = SavedInsights(question="q", charts=1, tables=[table], claims=[], cannot_answer="")
    (folder / "insights.json").write_text(saved.model_dump_json(), encoding="utf-8")
    return folder


def test_rows_come_back_from_result_csv_with_the_count_from_insights(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, "Description,Quantity\nMUG,6\n,4\n", 2)
    columns, rows, count = followup_rows(folder)
    assert columns == ["Description", "Quantity"]
    assert rows == [("MUG", "6"), ("", "4")]
    assert count == 2


def test_the_count_is_the_whole_result_not_what_the_csv_holds(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, "n\n" + "\n".join(str(i) for i in range(12)) + "\n", 25_000)
    columns, rows, count = followup_rows(folder)
    text = rows_text(columns, rows, count, folder / "result.csv")
    assert count == 25_000 and len(rows) == 12
    assert (
        text.splitlines()[0]
        == f"25,000 rows (first {PREVIEW}), all in {folder.as_posix()}/result.csv"
    )
    assert len(text.splitlines()) == 2 + PREVIEW  # head, header, then PREVIEW rows


def test_one_row_reads_in_the_singular(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, "a\nx\n", 1)
    text = rows_text(*followup_rows(folder), folder / "result.csv")
    assert text.splitlines()[0].startswith("1 row, all in ")


def test_a_defused_cell_shows_as_the_data_had_it(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, "a\n'=2+2\n'-x\n-5\nplain\n", 4)
    _, rows, _ = followup_rows(folder)
    assert [r[0] for r in rows] == ["=2+2", "-x", "-5", "plain"]  # only the leading quote goes


def test_long_cells_are_cut_and_control_characters_become_spaces(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, 'a\n"' + "x" * 60 + '"\n"b\x1b[2Jc"\n', 2)
    lines = rows_text(*followup_rows(folder), folder / "result.csv").splitlines()
    assert lines[2] == "x" * 39 + "…"
    assert lines[3] == "b [2Jc"
