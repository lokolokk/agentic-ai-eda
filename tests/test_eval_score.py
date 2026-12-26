"""Scoring, on a tiny table marked by hand. Every expected number here was counted on paper.

Clean table: 18 rows of (day, temp, weather). Messy rows 0 to 17 are clean rows 0 to 17, and
messy rows 18 to 21 are added copies of rows 10 to 13. Planted:

| row | planted        | what the cleaner under test did | mark     | good cells broken |
|-----|----------------|---------------------------------|----------|-------------------|
| 0   | "sun "         | "sun"                           | fixed    |                   |
| 1   | temp 150       | 35                              | softened |                   |
| 2   | temp 150       | 120                             | softened |                   |
| 3   | temp 150       | left                            | missed   |                   |
| 4   | temp 150       | 200                             | missed   |                   |
| 5   | temp 150       | 15                              | fixed    |                   |
| 6   | temp 150       | removed the row                 | removed  | day, weather: 2   |
| 7   | "rian"         | "sun"                           | missed   |                   |
| 8   | "rian"         | emptied                         | removed  |                   |
| 9   | "SNOW"         | "snow"                          | fixed    |                   |
| 10  | copy (row 18)  | removed the copy                | fixed    |                   |
| 11  | copy (row 19)  | removed the original, and 5 to 5.5 on the copy | fixed | temp: 1 |
| 12  | copy (row 20)  | kept both, 4 to 4.5 on both     | missed   | temp, once: 1     |
| 13  | copy (row 21)  | removed both                    | removed  | the whole row: 3  |
| 14  | -              | temp 12 to 11.5                 |          | 1                 |
| 15  | -              | removed the row                 |          | 3                 |
| 16  | -              | emptied weather                 |          | 1                 |
| 17  | "RAIN"         | left                            | missed   |                   |

Good cells broken 2+1+1+3+1+3+1 = 12. Rows lost: clean rows 6, 13 and 15 = 3.
How far off (temp): rows 1 to 5 still have a value: (20+105+135+185+0)/5 = 89. Row 6 is removed.
"""

import json
from pathlib import Path

import duckdb
import pytest

from eval.score import score, table_text

CLEAN = [
    (10.0, "sun"),
    (15.0, "rain"),
    (15.0, "rain"),
    (15.0, "rain"),
    (15.0, "sun"),
    (15.0, "sun"),
    (15.0, "fog"),
    (8.0, "rain"),
    (9.0, "rain"),
    (7.0, "snow"),
    (6.0, "sun"),
    (5.0, "fog"),
    (4.0, "rain"),
    (3.0, "sun"),
    (12.0, "sun"),
    (13.0, "rain"),
    (11.0, "sun"),
    (2.0, "rain"),
]
DAYS = [f"2020-01-{n + 1:02d}" for n in range(len(CLEAN))]
COPIES = {18: 10, 19: 11, 20: 12, 21: 13}  # added messy row -> the row it copies
PLANTED = {  # messy row -> type, column, planted value
    0: ("space", "weather", "sun "),
    **{n: ("extreme", "temp", "150.0") for n in range(1, 7)},
    7: ("misspelling", "weather", "rian"),
    8: ("misspelling", "weather", "rian"),
    9: ("capital", "weather", "SNOW"),
    17: ("capital", "weather", "RAIN"),
}


def _messy() -> list[tuple[str, float, str]]:
    rows = [(day, temp, word) for day, (temp, word) in zip(DAYS, CLEAN, strict=True)]
    for number, (_, column, value) in PLANTED.items():
        day, temp, word = rows[number]
        rows[number] = (day, float(value), word) if column == "temp" else (day, temp, value)
    return rows + [rows[source] for source in COPIES.values()]


ROW_MAP = [*range(len(CLEAN)), *COPIES.values()]


@pytest.fixture
def planted(tmp_path: Path) -> Path:
    """The clean table, the answer key and the row map, written by hand."""
    lines = [f"{day},{temp},{word}" for day, (temp, word) in zip(DAYS, CLEAN, strict=True)]
    (tmp_path / "clean.csv").write_text("day,temp,weather\n" + "\n".join(lines) + "\n", "utf-8")
    mistakes = [
        {"row": n, "column": column, "type": kind, "original": "", "planted": value, "copies": None}
        for n, (kind, column, value) in PLANTED.items()
    ]
    mistakes += [
        {"row": n, "column": "", "type": "repeated", "original": "", "planted": "", "copies": s}
        for n, s in COPIES.items()
    ]
    (tmp_path / "answer_key.json").write_text(json.dumps({"seed": 0, "mistakes": mistakes}))
    (tmp_path / "row_map.json").write_text(json.dumps(ROW_MAP))
    return tmp_path


def _save(folder: Path, rows: list[tuple], numbers: list[int], temp_type: str = "DOUBLE") -> Path:
    """What a cleaner leaves: `cleaned.parquet` and, for each of its rows, the messy row."""
    folder.mkdir()
    with duckdb.connect() as con:
        con.execute(f"CREATE TABLE t (day DATE, temp {temp_type}, weather VARCHAR)")
        con.executemany("INSERT INTO t VALUES (?, ?, ?)", rows)
        con.sql("SELECT * FROM t").write_parquet(str(folder / "cleaned.parquet"))
        con.execute("CREATE TABLE r (input_row BIGINT)")
        con.executemany("INSERT INTO r VALUES (?)", [[n] for n in numbers])
        con.sql("SELECT * FROM r").write_parquet(str(folder / "cleaned_rows.parquet"))
    return folder


def _cleaner_under_test(folder: Path, temp_type: str = "DOUBLE") -> Path:
    """The table in the docstring."""
    rows = dict(enumerate(_messy()))

    def put(number: int, temp: object = ..., word: object = ...) -> None:
        day, old_temp, old_word = rows[number]
        rows[number] = (
            day,
            old_temp if temp is ... else temp,
            old_word if word is ... else word,
        )

    put(0, word="sun")
    put(1, temp=35.0)
    put(2, temp=120.0)
    put(4, temp=200.0)
    put(5, temp=15.0)
    put(7, word="sun")
    put(8, word=None)
    put(9, word="snow")
    put(19, temp=5.5)
    put(12, temp=4.5)
    put(20, temp=4.5)
    put(14, temp=11.5)
    put(16, word=None)
    kept = [n for n in rows if n not in (6, 15, 18, 11, 13, 21)]
    if temp_type == "VARCHAR":
        for number in kept:
            put(number, temp=str(rows[number][1]))
    return _save(folder, [rows[n] for n in kept], kept, temp_type)


def _perfect(folder: Path) -> Path:
    rows = [(day, temp, word) for day, (temp, word) in zip(DAYS, CLEAN, strict=True)]
    return _save(folder, rows, list(range(len(CLEAN))))


def _does_nothing(folder: Path) -> Path:
    return _save(folder, _messy(), list(range(len(ROW_MAP))))


def _marks(result, kind: str) -> tuple:
    s = result.types[kind]
    return (s.planted, s.fixed, s.softened, s.missed, s.removed, s.found)


BY_HAND = {  # planted, fixed, softened, missed, removed, found
    "repeated": (4, 2, 0, 1, 1, 3),
    "space": (1, 1, 0, 0, 0, 1),
    "capital": (2, 1, 0, 1, 0, 1),
    "misspelling": (2, 0, 0, 1, 1, 2),
    "extreme": (6, 1, 2, 2, 1, 5),
}


def test_every_mark_as_counted_by_hand(planted: Path) -> None:
    result = score(planted / "clean.csv", planted, _cleaner_under_test(planted / "out"))

    assert {kind: _marks(result, kind) for kind in BY_HAND} == BY_HAND
    assert result.broken == 12
    assert result.lost == 3
    assert result.far_off == {"temp": (89.0, 5)}
    assert result.named is None  # no Inspector ran


def test_a_column_turned_into_text_is_compared_as_the_clean_type(planted: Path) -> None:
    result = score(planted / "clean.csv", planted, _cleaner_under_test(planted / "out", "VARCHAR"))

    assert {kind: _marks(result, kind) for kind in BY_HAND} == BY_HAND
    assert (result.broken, result.far_off) == (12, {"temp": (89.0, 5)})


def test_the_perfect_cleaner_gets_all_fixed_and_breaks_nothing(planted: Path) -> None:
    result = score(planted / "clean.csv", planted, _perfect(planted / "out"))

    for kind, s in result.types.items():
        assert (s.fixed, s.softened, s.missed, s.removed) == (s.planted, 0, 0, 0), kind
        assert s.found == s.planted, kind
    assert (result.broken, result.lost) == (0, 0)
    assert result.far_off == {"temp": (0.0, 6)}


def test_the_do_nothing_cleaner_gets_nothing_fixed_and_breaks_nothing(planted: Path) -> None:
    result = score(planted / "clean.csv", planted, _does_nothing(planted / "out"))

    for kind, s in result.types.items():
        assert (s.fixed, s.softened, s.missed, s.removed, s.found) == (0, 0, s.planted, 0, 0), kind
    assert (result.broken, result.lost) == (0, 0)
    assert result.far_off == {"temp": (135.0, 6)}  # 150 is 135 from 15, six times


def test_the_table_shows_capitals_and_misspellings_on_their_own_lines(planted: Path) -> None:
    results = {
        "Simple rules": score(planted / "clean.csv", planted, _cleaner_under_test(planted / "a")),
        "Our system": score(planted / "clean.csv", planted, _perfect(planted / "b")),
    }

    text = table_text(results)

    lines: dict[str, str] = {}  # the first line with each label: the fixed counts
    for line in text.splitlines():
        lines.setdefault(line.split("  ")[0], " ".join(line.split()))
    assert lines["Capital letters"].startswith("Capital letters 1 of 2 2 of 2 fixed")
    assert lines["Misspellings"].startswith("Misspellings 0 of 2 2 of 2 fixed")
    assert "Extreme numbers 1 of 6 6 of 6 fixed (softened: 2 and 0)" in " ".join(text.split())
    assert "Good cells broken 12 0" in " ".join(text.split())
    assert "Rows lost 3 0" in " ".join(text.split())
    assert "temp 89.00 (5 cells) 0.00 (6 cells)" in " ".join(text.split())


def test_what_the_inspector_named(planted: Path) -> None:
    out = _perfect(planted / "out")
    issue = {"severity": "LOW", "explanation": "x", "id": "I1", "flag_id": ""}
    saved = {
        "issues": [
            {**issue, "kind": "duplicate", "column": ""},
            {**issue, "kind": "spelling_variants", "column": "weather", "id": "I2"},
            # A rule's zero or negative flag, kept: not about extreme numbers.
            {**issue, "kind": "impossible_value", "column": "temp", "id": "I3", "flag_id": "F1"},
        ],
        "dismissed": [],
        "column_meanings": [],
    }
    (out / "inspected.json").write_text(json.dumps(saved))

    result = score(planted / "clean.csv", planted, out)

    assert result.named == {
        "repeated": (1, 1),
        "space": (0, 1),
        "spelling": (1, 1),
        "extreme": (0, 1),
    }
    text = table_text({"Our system": result})
    assert "Extra spaces no" in " ".join(text.split())
    assert "cannot tell capitals from misspellings" in text

    saved["issues"].append({**issue, "kind": "outlier", "column": "temp", "id": "I4"})
    (out / "inspected.json").write_text(json.dumps(saved))
    assert score(planted / "clean.csv", planted, out).named["extreme"] == (1, 1)


def test_a_result_from_another_messy_file_is_refused(planted: Path) -> None:
    out = _perfect(planted / "out")
    (planted / "messy.csv").write_text("day,temp,weather\n", encoding="utf-8")
    (out / "messy.sha256").write_text("0" * 64, encoding="utf-8")

    with pytest.raises(ValueError, match="another messy file"):
        score(planted / "clean.csv", planted, out)
