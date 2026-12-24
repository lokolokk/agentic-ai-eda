"""Planting: one test for each rule of the plan, on the real weather table."""

import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from eda_agent.stages.ingest import ingest
from eval.plant import plant

TABLE = Path(__file__).parents[1] / "eval" / "tables" / "seattle-weather.csv"
NUMBERS = ["precipitation", "temp_max", "temp_min", "wind"]
WORDS = {"drizzle", "fog", "rain", "snow", "sun"}
CAPITALS = {"RAIN": "rain", "Sun": "sun"}
MISSPELLINGS = {
    "rian": "rain",
    "rainn": "rain",
    "sunn": "sun",
    "fgo": "fog",
    "snwo": "snow",
    "drizle": "drizzle",
}


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture(scope="module")
def planted(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out = tmp_path_factory.mktemp("planted")
    before = TABLE.read_bytes()
    plant(TABLE, out, seed=1)
    assert TABLE.read_bytes() == before, "planting must never change the clean table"
    return {
        "out": out,
        "clean": _rows(TABLE),
        "messy": _rows(out / "messy.csv"),
        "key": json.loads((out / "answer_key.json").read_text(encoding="utf-8")),
        "map": json.loads((out / "row_map.json").read_text(encoding="utf-8")),
    }


def _of(planted: dict, kind: str) -> list[dict]:
    return [m for m in planted["key"]["mistakes"] if m["type"] == kind]


def test_forty_of_each_type_and_spelling_split_in_two(planted) -> None:
    counts = Counter(m["type"] for m in planted["key"]["mistakes"])
    assert counts == {"repeated": 40, "space": 40, "capital": 10, "misspelling": 30, "extreme": 40}


def test_eight_wrong_forms_five_cells_each(planted) -> None:
    for kind, forms in (("capital", CAPITALS), ("misspelling", MISSPELLINGS)):
        found = Counter((m["planted"], m["original"]) for m in _of(planted, kind))
        assert found == {(wrong, right): 5 for wrong, right in forms.items()}
        assert {m["column"] for m in _of(planted, kind)} == {"weather"}


def test_at_most_one_mistake_per_row(planted) -> None:
    rows = [m["row"] for m in planted["key"]["mistakes"]]
    rows += [m["copies"] for m in _of(planted, "repeated")]  # the copied row has none
    assert len(rows) == len(set(rows)) == 200  # 160 mistakes and the 40 rows that are copied


def test_a_repeated_row_is_an_exact_copy_and_the_key_says_of_which(planted) -> None:
    messy, row_map = planted["messy"], planted["map"]
    for mistake in _of(planted, "repeated"):
        assert messy[mistake["row"]] == messy[mistake["copies"]]
        assert row_map[mistake["row"]] == row_map[mistake["copies"]]
        assert messy[mistake["copies"]] == planted["clean"][row_map[mistake["copies"]]]


def test_an_extra_space_is_one_space_at_the_end(planted) -> None:
    spaces = _of(planted, "space")
    assert {m["column"] for m in spaces} == {"weather"}
    assert all(m["planted"] == m["original"] + " " and m["original"] in WORDS for m in spaces)
    assert Counter(m["original"] for m in spaces) == dict.fromkeys(WORDS, 8)


def test_the_weather_column_has_at_most_twenty_values(planted) -> None:
    values = {row["weather"] for row in planted["messy"]}
    assert len(values) == 18  # 5 real, 8 wrong, 5 with a space


def test_extreme_numbers_are_ten_times_the_value_and_outside_the_real_range(planted) -> None:
    extremes = _of(planted, "extreme")
    assert Counter(m["column"] for m in extremes) == dict.fromkeys(NUMBERS, 10)
    real = {c: [Decimal(row[c]) for row in planted["clean"]] for c in NUMBERS}
    for m in extremes:
        original, wrong = Decimal(m["original"]), Decimal(m["planted"])
        assert original != 0
        assert wrong == original * 10
        assert not min(real[m["column"]]) <= wrong <= max(real[m["column"]]), m


def test_the_messy_file_differs_from_the_clean_one_only_where_the_key_says(planted) -> None:
    clean, messy, row_map = planted["clean"], planted["messy"], planted["map"]
    changed = {(m["row"], m["column"]): m for m in planted["key"]["mistakes"] if m["column"]}
    seen = set()
    for number, (row, source) in enumerate(zip(messy, row_map, strict=True)):
        for column, value in row.items():
            if (number, column) in changed:
                assert value == changed[number, column]["planted"]
                assert clean[source][column] == changed[number, column]["original"] != value
                seen.add((number, column))
            else:
                assert value == clean[source][column], (number, column)
    assert seen == set(changed)


def test_the_row_map_links_every_messy_row_to_a_clean_row(planted) -> None:
    assert len(planted["messy"]) == len(planted["map"]) == 1461 + 40
    times = Counter(planted["map"])
    assert set(times) == set(range(1461))
    assert Counter(times.values()) == {1: 1421, 2: 40}


def test_the_same_seed_gives_the_same_files_and_another_seed_does_not(tmp_path: Path) -> None:
    names = ("messy.csv", "answer_key.json", "row_map.json")
    for folder, seed in (("a", 1), ("b", 1), ("c", 2)):
        (tmp_path / folder).mkdir()
        plant(TABLE, tmp_path / folder, seed=seed)
    for name in names:
        first = (tmp_path / "a" / name).read_bytes()
        assert (tmp_path / "b" / name).read_bytes() == first, name
        assert (tmp_path / "c" / name).read_bytes() != first, name


def test_the_mistakes_are_still_there_after_ingest(planted, tmp_path: Path) -> None:
    clean_dir, messy_dir = tmp_path / "clean", tmp_path / "messy"
    clean_dir.mkdir()
    messy_dir.mkdir()
    clean = ingest(TABLE, clean_dir)
    messy = ingest(planted["out"] / "messy.csv", messy_dir)
    with duckdb.connect() as con:
        describe = "DESCRIBE SELECT * FROM read_parquet(?)"
        types = [row[:2] for row in con.execute(describe, [str(messy)]).fetchall()]
        assert types == [row[:2] for row in con.execute(describe, [str(clean)]).fetchall()]
        rows = con.execute("SELECT * FROM read_parquet(?)", [str(messy)]).fetchall()
    # Row k of the Parquet file is data row k of the CSV: the answer key counts on it.
    assert [r[-1] for r in rows] == [row["weather"] for row in planted["messy"]]
    assert [r[0].isoformat() for r in rows] == [row["date"] for row in planted["messy"]]
    assert sum(r[-1] != r[-1].rstrip() for r in rows) >= 40  # spaces kept
    assert len(rows) - len(set(rows)) == 40  # repeated rows kept
