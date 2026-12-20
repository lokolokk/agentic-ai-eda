"""`result.csv` is opened in a spreadsheet, so a text cell that starts like a formula is defused.

A cell `=HYPERLINK(...)` from the data would run when the user opens the file. Like a letter
opener that never reads out a note starting "pay this now": the cell gets a leading `'`.
Numbers are never touched: -3 stays -3.
"""

import csv
from datetime import date
from pathlib import Path

import pytest

from eda_agent.steps import _write_csv


def written(tmp_path: Path, columns: list[str], rows: list[tuple]) -> list[list[str]]:
    path = tmp_path / "result.csv"
    _write_csv(path, columns, rows)
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.reader(file))


@pytest.mark.parametrize(
    "cell",
    ['=HYPERLINK("http://x","a")', "+1+1", "-2 apples", "@SUM(A1)", "\tcmd", "\rcmd"],
)
def test_a_text_cell_that_starts_like_a_formula_gets_a_leading_quote(
    tmp_path: Path, cell: str
) -> None:
    assert written(tmp_path, ["Description"], [(cell,)]) == [["Description"], ["'" + cell]]


def test_a_column_name_that_starts_like_a_formula_is_defused_too(tmp_path: Path) -> None:
    assert written(tmp_path, ["=bad"], [("ok",)])[0] == ["'=bad"]


def test_normal_text_and_every_number_are_written_as_they_were(tmp_path: Path) -> None:
    row = ("normal text", "a-b", "x=1", 5, -3, 1.5, -0.25, date(2010, 12, 1), None, "")
    assert written(tmp_path, ["c"] * 10, [row])[1] == [
        "normal text",
        "a-b",
        "x=1",
        "5",
        "-3",
        "1.5",
        "-0.25",
        "2010-12-01",
        "",
        "",
    ]
