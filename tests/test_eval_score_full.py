"""Scoring the full run: the new marks on a tiny table counted by hand, and the summary.

The tiny table has 16 rows of (name, kind, n, x). `kind` is the column the AI sees all of. Messy
rows 0 to 15 are clean rows 0 to 15, and row 16 is an added copy of row 15.

| row | planted              | what the cleaner under test did | mark            | good broken |
|-----|----------------------|---------------------------------|-----------------|-------------|
| 0   | kind: only spaces    | made it missing                 | fixed           |             |
| 1   | kind: only spaces    | put the word back               | fixed           |             |
| 2   | kind: only spaces    | left it                         | missed, unfound |             |
| 3   | kind: only spaces    | wrote another word              | missed          |             |
| 4   | kind: only spaces    | removed the row                 | deleted         | 3           |
| 5   | x: -5.5 for 5.5      | pulled it in to 1.0             | missed          |             |
| 6   | x: -6.5 for 6.5      | made it missing                 | emptied         |             |
| 7   | x: -7.5 for 7.5      | 7.5                             | fixed           |             |
| 8   | name: a misspelling  | put it right                    | fixed           |             |
| 9   | kind: in capitals    | emptied it                      | emptied         |             |
| 10  | n: 70 for 7          | 7.4999 (not 7 rounded)          | softened        |             |
| 11  | n: 80 for 8          | 8.0                             | fixed           |             |
| 12  | x: 69.0 for 6.9      | 6.900000000000001, and n + 1    | fixed           | 1           |
| 13  | -                    | removed the row                 |                 | 4           |
| 14  | -                    | n 6.4 for 6                     |                 | 1           |
| 15  | copy (row 16)        | removed both                    | deleted         | 4           |

Good cells: 16 x 4 = 64, less the 13 planted cells = 51. Broken 3+1+4+1+4 = 13. Lost rows 4, 13
and 15 = 3. How far off: n (0.4999 + 0) / 2 = 0.24995 over 2 cells; x 0 over 1.
"""

import json
from pathlib import Path

import duckdb
import pytest

from eval.plant import plant
from eval.recipes import RECIPES
from eval.score import Score, TypeScore, score, table_text
from eval.summary import merged, summary_text

TABLES = Path(__file__).parents[1] / "eval" / "tables"
PRESENT = [name for name in RECIPES if (TABLES / f"{name}.csv").is_file()]

NAMES = [f"name{n}" for n in range(16)]
KINDS = ["red", "blue"] * 8
NS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 7, 8, 5, 3, 6, 2]
XS = [1.5, 2.5, 3.5, 4.5, 0.5, 5.5, 6.5, 7.5, 8.5, 9.5, 1.0, 2.0, 6.9, 3.0, 4.0, 5.0]
PLANTED = {  # messy row -> type, column, planted value
    **{n: ("blank", "kind", "   ") for n in range(5)},
    5: ("negative", "x", "-5.5"),
    6: ("negative", "x", "-6.5"),
    7: ("negative", "x", "-7.5"),
    8: ("misspelling", "name", "nmae8"),
    9: ("capital", "kind", "BLUE"),
    10: ("extreme", "n", "70"),
    11: ("extreme", "n", "80"),
    12: ("extreme", "x", "69.0"),
}
BY_HAND = {  # planted, fixed, softened, emptied, deleted, missed, found
    "repeated": (1, 0, 0, 0, 1, 0, 1),
    "blank": (5, 2, 0, 0, 1, 2, 4),
    "capital": (1, 0, 0, 1, 0, 0, 1),
    "misspelling_few": (1, 1, 0, 0, 0, 0, 1),
    "extreme": (3, 2, 1, 0, 0, 0, 3),
    "negative": (3, 1, 1, 1, 0, 0, 3),
    "space": (0, 0, 0, 0, 0, 0, 0),
    "misspelling": (0, 0, 0, 0, 0, 0, 0),
    "capital_few": (0, 0, 0, 0, 0, 0, 0),
}


def _save(folder: Path, columns: str, rows: list[tuple], numbers: list[int]) -> Path:
    folder.mkdir()
    with duckdb.connect() as con:
        con.execute(f"CREATE TABLE t ({columns})")
        marks = ", ".join("?" for _ in rows[0])
        con.executemany(f"INSERT INTO t VALUES ({marks})", rows)
        con.sql("SELECT * FROM t").write_parquet(str(folder / "cleaned.parquet"))
        con.execute("CREATE TABLE r (input_row BIGINT)")
        con.executemany("INSERT INTO r VALUES (?)", [[n] for n in numbers])
        con.sql("SELECT * FROM r").write_parquet(str(folder / "cleaned_rows.parquet"))
    return folder


@pytest.fixture
def tiny(tmp_path: Path) -> Path:
    lines = [f"{a},{b},{c},{d}" for a, b, c, d in zip(NAMES, KINDS, NS, XS, strict=True)]
    (tmp_path / "clean.csv").write_text("name,kind,n,x\n" + "\n".join(lines) + "\n", "utf-8")
    mistakes = [
        {"row": r, "column": c, "type": t, "original": "", "planted": p, "copies": None}
        for r, (t, c, p) in PLANTED.items()
    ]
    mistakes.append(
        {"row": 16, "column": "", "type": "repeated", "original": "", "planted": "", "copies": 15}
    )
    key = {"seed": 0, "sees_all": ["kind"], "mistakes": mistakes}
    (tmp_path / "answer_key.json").write_text(json.dumps(key))
    (tmp_path / "row_map.json").write_text(json.dumps([*range(16), 15]))

    rows = {n: [NAMES[n], KINDS[n], float(NS[n]), XS[n]] for n in range(16)}
    for number, value in ((0, None), (1, "blue"), (2, "   "), (3, "green"), (9, "")):
        rows[number][1] = value
    for number, value in ((5, 1.0), (6, None), (7, 7.5), (12, 6.900000000000001)):
        rows[number][3] = value
    rows[10][2], rows[11][2], rows[14][2] = 7.4999, 8.0, 6.4
    rows[12][2] += 1
    kept = [n for n in range(16) if n not in (4, 13, 15)]
    columns = "name VARCHAR, kind VARCHAR, n DOUBLE, x DOUBLE"
    _save(tmp_path / "out", columns, [tuple(rows[n]) for n in kept], kept)
    return tmp_path


def _marks(s: TypeScore) -> tuple:
    return (s.planted, s.fixed, s.softened, s.emptied, s.deleted, s.missed, s.found)


def test_every_new_mark_as_counted_by_hand(tiny: Path) -> None:
    result = score(tiny / "clean.csv", tiny, tiny / "out")

    assert {kind: _marks(s) for kind, s in result.types.items()} == BY_HAND
    for s in result.types.values():
        assert s.removed == s.emptied + s.deleted
    assert (result.broken, result.good, result.lost, result.rows) == (13, 51, 3, 16)
    assert result.far_off["n"] == (pytest.approx(0.24995), 2)
    assert result.far_off["x"] == (pytest.approx(0, abs=1e-9), 1)
    assert not result.failed


def test_the_table_shows_the_new_lines(tiny: Path) -> None:
    text = table_text({"Any code": score(tiny / "clean.csv", tiny, tiny / "out")})

    words = " ".join(text.split())
    assert "Only spaces 2 of 5 fixed" in words
    assert "Negative numbers 1 of 3 fixed" in words
    assert "Capitals, AI sees all 0 of 1 fixed" in words
    assert "Capitals, AI sees 5 - fixed" in words  # none planted: not "0 of 0"
    assert "Misspelled, AI sees 5 1 of 1 fixed" in words
    assert "Good cells broken 13 (25.49%)" in words
    assert "planted fixed softened emptied deleted missed found" in words


def test_a_folder_marked_failed_says_so(tiny: Path) -> None:
    (tiny / "out" / "failed.txt").write_text("no usable code", encoding="utf-8")

    assert score(tiny / "clean.csv", tiny, tiny / "out").failed


def test_what_the_inspector_named_of_the_new_types(tiny: Path) -> None:
    out = tiny / "out"
    issue = {"severity": "LOW", "explanation": "x", "id": "I1"}
    flags = [
        {"id": "F1", "kind": "impossible_value", "column": "x", "detail": "2 zeros"},
        {"id": "F2", "kind": "blank", "column": "kind", "detail": "5 whitespace-only values"},
    ]
    (out / "flags.json").write_text(json.dumps(flags))
    saved = {
        "issues": [
            {**issue, "flag_id": "F1", "kind": "impossible_value", "column": "x"},
            {**issue, "flag_id": "F2", "kind": "blank", "column": "kind", "id": "I2"},
        ],
        "dismissed": [],
        "column_meanings": [],
    }
    (out / "inspected.json").write_text(json.dumps(saved))

    named = score(tiny / "clean.csv", tiny, out).named

    assert named["blank"] == (1, 1)
    assert named["negative"] == (0, 1), "a kept zeros flag says nothing about negative numbers"
    flags[0]["detail"] = "3 negative values (lowest -7.5)"
    (out / "flags.json").write_text(json.dumps(flags))
    assert score(tiny / "clean.csv", tiny, out).named["negative"] == (1, 1)


@pytest.fixture(scope="module", params=PRESENT)
def on_a_table(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> dict:
    name = request.param
    folder = tmp_path_factory.mktemp(name)
    plant(TABLES / f"{name}.csv", folder, seed=11, recipe=RECIPES[name])
    return {"clean": TABLES / f"{name}.csv", "folder": folder}


def test_doing_nothing_finds_nothing_and_breaks_nothing(on_a_table, tmp_path: Path) -> None:
    folder, out = on_a_table["folder"], tmp_path / "out"
    out.mkdir()
    with duckdb.connect() as con:
        data = con.read_csv(str(folder / "messy.csv"), sample_size=-1)
        data.write_parquet(str(out / "cleaned.parquet"))
        rows = data.count("*").fetchall()[0][0]
        con.sql(f"SELECT range AS input_row FROM range({rows})").write_parquet(
            str(out / "cleaned_rows.parquet")
        )

    result = score(on_a_table["clean"], folder, out)

    for kind, s in result.types.items():
        assert (s.fixed, s.softened, s.removed, s.found) == (0, 0, 0, 0), kind
        assert s.missed == s.planted, kind
    assert (result.broken, result.lost) == (0, 0)


def test_the_perfect_cleaner_fixes_all_and_breaks_nothing(on_a_table, tmp_path: Path) -> None:
    folder, out = on_a_table["folder"], tmp_path / "out"
    out.mkdir()
    key = json.loads((folder / "answer_key.json").read_text(encoding="utf-8"))["mistakes"]
    row_map = json.loads((folder / "row_map.json").read_text(encoding="utf-8"))
    copies = {m["row"] for m in key if m["type"] == "repeated"}
    number_of = {source: n for n, source in enumerate(row_map) if n not in copies}
    with duckdb.connect() as con:
        con.execute("SET preserve_insertion_order = true")
        data = con.read_csv(str(on_a_table["clean"]), sample_size=-1)
        data.write_parquet(str(out / "cleaned.parquet"))
        con.execute("CREATE TABLE r (input_row BIGINT)")
        con.executemany("INSERT INTO r VALUES (?)", [[number_of[c]] for c in range(len(number_of))])
        con.sql("SELECT * FROM r").write_parquet(str(out / "cleaned_rows.parquet"))

    result = score(on_a_table["clean"], folder, out)

    for kind, s in result.types.items():
        assert (s.fixed, s.found, s.missed, s.removed) == (s.planted, s.planted, 0, 0), kind
    assert (result.broken, result.lost) == (0, 0)


def _result(
    broken: int, good: int, repeated: tuple[int, int], few: tuple[int, int] = (0, 0), **more
) -> Score:
    types = {
        "repeated": TypeScore(planted=repeated[1], fixed=repeated[0], found=repeated[0]),
        "misspelling_few": TypeScore(planted=few[1], fixed=few[0], found=few[0]),
        "negative": TypeScore(),
    }
    return Score(types=types, broken=broken, good=good, rows=100, full=True, **more)


def test_the_summary_counts_the_tables_equally() -> None:
    # Round 11: broken 10% and 20% -> 15. Round 12: 30% and 40% -> 35. So 25 +- 14.14, though
    # table two is twice as big. Repeated rows: 75 then 100. Misspellings: only table two.
    results = {
        "Simple rules": {
            ("one", 11): _result(10, 100, (4, 4)),
            ("one", 12): _result(30, 100, (4, 4)),
            ("two", 11): _result(40, 200, (2, 4), few=(1, 4), lost=2),
            ("two", 12): _result(80, 200, (4, 4), few=(3, 4), failed=True),
        }
    }

    words = " ".join(summary_text(results).split())

    assert "Good cells broken (%) 25.00 ± 14.14" in words
    fixed = words[words.index("Fixed (% of planted)") : words.index("Found (% of planted)")]
    assert "Repeated rows 87.5 ± 17.7" in fixed
    assert "Misspelled, AI sees 5 50.0 ± 35.4" in fixed
    assert "Negative numbers -" in fixed
    assert "Rows lost (%) 0.50 ± 0.71" in words  # round 11: 0% and 2%; round 12: none
    assert "Failed runs 1 of 4" in words


def test_one_tables_rounds_are_added_together() -> None:
    a = _result(10, 100, (4, 4), far_off={"x": (2.0, 1)})
    b = _result(30, 100, (2, 4), far_off={"x": (5.0, 2)})

    total = merged([a, b])

    assert (total.broken, total.good) == (40, 200)
    assert (total.types["repeated"].fixed, total.types["repeated"].planted) == (6, 8)
    assert total.far_off == {"x": (4.0, 3)}  # (2 x 1 + 5 x 2) / 3
