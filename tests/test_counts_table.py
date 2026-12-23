"""A "which ... more than once?" answer lists the thing asked about and its count, not an example
row. The query names those columns `show_...`; code still counts the rows itself."""

import csv
import json
import shutil
from pathlib import Path

import pytest
from fakes import FakeSend
from streamlit.testing.v1 import AppTest
from test_chat import Chat
from test_chat_sql import saved, sql, total_claim

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
# tiny.csv cleaned: MUG on 2 order lines, HOLDER and LANTERN on 1 each, one line with no name.
PER_PRODUCT = (
    "SELECT min(file_row_number) AS file_row_number, Description AS show_Description, "
    "count(*) AS show_lines FROM data WHERE Description IS NOT NULL GROUP BY Description "
    "ORDER BY show_lines DESC, show_Description"
)
NOTE = "come from the AI's query"


def csv_rows(folder: Path) -> list[list[str]]:
    with (folder / "result.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.reader(file))


def test_the_csv_holds_each_thing_and_its_count_and_code_still_counts(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(sql(PER_PRODUCT), total_claim("3", "3 products were sold.")))

    chat.say("which products were sold?")

    folder = tmp_path / "followups" / "1"
    assert csv_rows(folder) == [
        ["Description", "lines"],
        ["MUG", "2"],
        ["HOLDER", "1"],
        ["LANTERN", "1"],
    ]
    assert [(r.value, r.n) for r in saved(folder).tables[0].rows] == [(3, 3)]
    assert NOTE in saved(folder).rows_note
    # the names and counts are for the user only
    assert "MUG" not in chat.send.calls[1][1]["content"]


def test_a_plain_list_of_rows_has_no_note(tmp_path: Path) -> None:
    chat = Chat(
        tmp_path,
        FakeSend(sql("SELECT file_row_number FROM data"), total_claim("5", "5 rows.")),
    )

    chat.say("list every order line")

    assert saved(tmp_path / "followups" / "1").rows_note == ""


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_the_app_shows_customers_with_their_invoices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = tmp_path / "replies"
    shutil.copytree(ROOT / "tests" / "replies" / "chat_sql", replies)
    router = json.loads((replies / "router.1.json").read_text(encoding="utf-8"))
    router["sql"] = (
        "SELECT min(file_row_number) AS file_row_number, CustomerID AS show_CustomerID, "
        "count(DISTINCT InvoiceNo) AS show_invoices FROM data WHERE CustomerID IS NOT NULL "
        "GROUP BY CustomerID HAVING count(DISTINCT InvoiceNo) >= 2 ORDER BY show_invoices DESC"
    )
    (replies / "router.1.json").write_text(json.dumps(router), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(replies))
    at = AppTest.from_file(APP, default_timeout=120).run()
    button(at, "Use the sample file").click().run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Approve fixes").click().run()
    at.chat_input[0].set_value("which customers bought on more than one invoice?")
    at = at.run()

    body = "\n".join(str(e.proto.body) for e in at.get("html"))
    assert "<th>CustomerID</th><th>invoices</th></tr>" in body
    assert "33 customers bought on two or more invoices." in body
    assert any(NOTE in t.value for t in at.text)


def cannot(value: str, text: str) -> str:
    """The insight reply for a "which ones" question: Qwen never sees the rows, so says it can't
    name them, and still writes the count."""
    reply = json.loads(total_claim(value, text))
    reply["claims"][0]["answer"] = False  # an answer and "cannot answer" together is refused
    return json.dumps({**reply, "cannot_answer": "The products cannot be named."})


@pytest.mark.parametrize("query", [PER_PRODUCT, "SELECT file_row_number FROM data"])
def test_no_cannot_answer_line_above_a_table_that_answers(tmp_path: Path, query: str) -> None:
    chat = Chat(tmp_path, FakeSend(sql(query), cannot("99", "99 products.")))  # even if dropped

    chat.say("which products were sold?")

    assert saved(tmp_path / "followups" / "1").cannot_answer == ""


def test_the_cannot_answer_line_stays_when_the_table_is_empty(tmp_path: Path) -> None:
    query = "SELECT file_row_number FROM data WHERE Quantity > 1000"
    chat = Chat(tmp_path, FakeSend(sql(query), cannot("0", "No rows.")))

    chat.say("which lines are huge?")

    assert saved(tmp_path / "followups" / "1").cannot_answer == "The products cannot be named."
