"""The SQL tool in the chat graph (T7, ADR-0017). Qwen is faked throughout.

The table is tests/fixtures/tiny.csv after cleaning, 5 rows with file_row_number 0 to 4 (plain
DuckDB on the cleaned file): MUG 6, LANTERN -2, no name 4, HOLDER 12, MUG 4. The real hiding rule
is on (5 rows are the least Qwen may see), unlike most of test_chat.py.
"""

import csv
import json
from pathlib import Path

from fakes import FakeSend
from test_chat import CANT, Chat, pick

from eda_agent.llm import load_prompt
from eda_agent.schemas import SavedInsights
from eda_agent.steps import followup_rows, rows_text

ALL_FIVE = "SELECT file_row_number FROM data"
FOUR = "SELECT file_row_number FROM data WHERE Quantity <> -2"
COPIED = (
    "SELECT d.file_row_number AS file_row_number FROM data d, range(5) WHERE d.InvoiceNo = '536365'"
)
SUMS = "SELECT Description, sum(Quantity) AS units FROM data GROUP BY Description"
BAD_COLUMN = "SELECT file_row_number FROM data WHERE Colour = 'red'"


def sql(query: str) -> str:
    return pick("sql", sql=query)


def total_claim(value: str, text: str) -> str:
    claim = {
        "kind": "total", "table": "T1", "group": "Total", "value": value,
        "text": text, "answer": True,
    }  # fmt: skip
    return json.dumps({"cannot_answer": "", "claims": [claim]})


def saved(folder: Path) -> SavedInsights:
    return SavedInsights.model_validate_json((folder / "insights.json").read_text("utf-8"))


# --- rows picked by id: code counts them ---


def test_a_list_of_rows_is_counted_by_code_and_a_claim_about_the_count_is_checked(
    tmp_path: Path,
) -> None:
    chat = Chat(tmp_path, FakeSend(sql(ALL_FIVE), total_claim("5", "The query picked 5 rows.")))

    state = chat.say("list every order line")

    folder = tmp_path / "followups" / "1"
    assert state["followup"] == folder
    assert [(c.kept, c.claim.value) for c in saved(folder).claims] == [(True, "5")]
    assert [(r.label, r.value, r.n) for r in saved(folder).tables[0].rows] == [("Total", 5, 5)]
    assert len(chat.send.calls) == 2  # the router, then one insight write


def test_a_wrong_count_is_dropped(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(ALL_FIVE), total_claim("37", "The query picked 37 rows.")))

    chat.say("list every order line")

    assert [c.kept for c in saved(tmp_path / "followups" / "1").claims] == [False]


def test_qwen_is_told_the_count_when_five_or_more_rows_are_behind_it(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(ALL_FIVE), total_claim("5", "The query picked 5 rows.")))

    chat.say("list every order line")

    text = chat.send.calls[1][1]["content"]
    assert "Total = 5" in text
    assert "file_row_number" in text and "rows your SQL query picked" in text  # the note on T1


def test_four_rows_reach_qwen_as_hidden_and_a_claim_about_them_is_dropped(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(FOUR), total_claim("4", "The query picked 4 rows.")))

    chat.say("everything but the returns")

    text = chat.send.calls[1][1]["content"]
    assert "Total =" not in text and "1 row hidden" in text
    claims = saved(tmp_path / "followups" / "1").claims
    assert [c.kept for c in claims] == [False] and "hidden from the AI" in claims[0].found


def test_one_row_copied_five_times_is_one_row_and_hidden(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(COPIED), total_claim("5", "The query picked 5 rows.")))

    chat.say("order lines of invoice 536365")

    table = saved(tmp_path / "followups" / "1").tables[0]
    assert [(r.value, r.n) for r in table.rows] == [(1, 1)]  # 1 row, not 5
    assert "Total =" not in chat.send.calls[1][1]["content"]
    assert [c.kept for c in saved(tmp_path / "followups" / "1").claims] == [False]


# --- what the user gets ---


def test_the_user_gets_the_real_rows_and_a_csv_but_no_chart(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(FOUR), total_claim("4", "The query picked 4 rows.")))

    state = chat.say("everything but the returns")

    folder = tmp_path / "followups" / "1"
    assert sorted(p.name for p in folder.iterdir()) == [
        "insights.json",
        "llm_log.jsonl",
        "result.csv",
    ]
    with (folder / "result.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    assert [r[:3] for r in rows] == [
        ["InvoiceNo", "Description", "Quantity"],
        ["536365", "MUG", "6"],
        ["536367", "", "4"],
        ["C536368", "HOLDER", "12"],
        ["536369", "MUG", "4"],
    ]
    assert state["reply"] == ""  # no row in the chat state: they are read back from the folder
    text = rows_text(*followup_rows(folder), folder / "result.csv")
    assert "4 rows" in text and "MUG" in text and "result.csv" in text


def test_a_result_that_is_not_a_list_of_rows_is_shown_but_qwen_never_sees_it(
    tmp_path: Path,
) -> None:
    chat = Chat(tmp_path, FakeSend(sql(SUMS)))

    state = chat.say("units per product")

    assert len(chat.send.calls) == 1  # the router only: nothing Qwen may read, so no write
    folder = tmp_path / "followups" / "1"
    assert state["reply"] == ""  # no row in the chat state: they are read back from the folder
    text = rows_text(*followup_rows(folder), folder / "result.csv")
    assert "HOLDER" in text and "12" in text and "4 rows" in text
    with (folder / "result.csv").open(encoding="utf-8", newline="") as file:
        assert sorted(r[0] for r in list(csv.reader(file))[1:]) == ["", "HOLDER", "LANTERN", "MUG"]
    result = saved(folder)
    assert result.claims == [] and "cannot count" in result.cannot_answer
    assert "HOLDER" not in json.dumps(chat.send.calls)  # no cell value reached Qwen


def test_the_next_message_gets_the_next_folder_and_no_cant_do_line(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(SUMS), sql(SUMS)))
    chat.say("units per product")

    state = chat.say("again", first=False)

    assert state["followup"] == tmp_path / "followups" / "2"
    assert not (tmp_path / "cant_do.jsonl").exists()


def test_the_router_reads_the_query_in_the_next_message(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(SUMS), CANT))
    chat.say("units per product")

    chat.say("will it rain?", first=False)

    assert f"→ sql: {SUMS}" in chat.send.calls[1][1]["content"]


# --- a query that does not run: one retry, then Can't do ---


def test_a_failed_query_goes_back_with_the_error_once_and_the_fix_runs(tmp_path: Path) -> None:
    chat = Chat(
        tmp_path,
        FakeSend(sql(BAD_COLUMN), sql(ALL_FIVE), total_claim("5", "The query picked 5 rows.")),
    )

    state = chat.say("list every order line")

    retry = chat.send.calls[1][1]["content"]
    assert "Colour" in retry and "did not run" in retry and "<sql_failed>" in retry
    assert [c.kept for c in saved(state["followup"]).claims] == [True]
    assert len(chat.send.calls) == 3
    assert state["picked"].sql == ALL_FIVE  # the state holds the query that ran


def test_two_failures_end_in_a_cant_do_with_the_error_line(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(BAD_COLUMN), sql(BAD_COLUMN)))

    state = chat.say("list every order line")

    assert state["followup"] is None
    assert "could not run a query" in state["reply"] and "Colour" in state["reply"]
    [line] = (tmp_path / "cant_do.jsonl").read_text("utf-8").splitlines()
    assert json.loads(line)["typed"] == "list every order line"
    assert not (tmp_path / "followups").exists()
    assert len(chat.send.calls) == 2
    assert state["history"][-1].tool == "cant_do"


def test_a_blocked_statement_is_explained_the_same_way(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql("DROP TABLE data"), sql("DELETE FROM data")))

    state = chat.say("clean it up")

    assert "only a SELECT query is allowed" in state["reply"]
    assert (tmp_path / "cleaned.parquet").is_file()


def test_the_retry_never_holds_a_cell_value(tmp_path: Path) -> None:
    # CAST fails while running; DuckDB's own words would quote the value that failed.
    cast = "SELECT file_row_number FROM data WHERE CAST(Description AS INTEGER) > 1"
    chat = Chat(tmp_path, FakeSend(sql(cast), sql(ALL_FIVE), total_claim("5", "5 rows.")))

    chat.say("anything")

    retry = chat.send.calls[1][1]["content"]
    assert "failed while running" in retry and "HOLDER" not in retry and "LANTERN" not in retry


def test_a_retry_that_is_not_a_query_is_a_cant_do(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(BAD_COLUMN), CANT))

    state = chat.say("list every order line")

    assert state["followup"] is None and "could not run a query" in state["reply"]
    assert (tmp_path / "cant_do.jsonl").is_file()


def test_qwen_is_told_to_write_conditions_in_words(tmp_path: Path) -> None:
    # "2 or more invoices" would be dropped: a claim may use only numbers from its own table.
    chat = Chat(tmp_path, FakeSend(sql(ALL_FIVE), total_claim("5", "The query picked 5 rows.")))

    chat.say("list every order line")

    assert "in words" in chat.send.calls[1][1]["content"]


# --- what the router is told ---


def test_the_router_prompt_explains_the_id_column_and_the_retry_block() -> None:
    text = load_prompt("router_v1").text

    assert "file_row_number" in text and "sql_failed" in text
