"""Planting for any table (plan rules 13 to 16): each rule checked on every table and round.

The expected counts below were worked out by hand from the plan, not read from the recipes.
"""

import csv
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from eda_agent.stages.ingest import ingest
from eval.plant import plant
from eval.recipes import RECIPES

TABLES = Path(__file__).parents[1] / "eval" / "tables"
SEEDS = (11, 12, 13)

# Mistakes of each type per messy table. Spelling is 10 capitals and 30 misspellings (cars: 4 and
# 12) in each kind of column the table has: "the AI sees all" and "it sees only 5".
EXPECTED = {
    "seattle-weather": dict(
        repeated=40, space=40, blank=40, capital=10, misspelling=30, extreme=40, negative=40
    ),
    "gapminder": dict(
        repeated=40, space=40, blank=40, capital=20, misspelling=60, extreme=40, negative=40
    ),
    "fuel-ratings": dict(
        repeated=16, space=16, blank=16, capital=8, misspelling=24, extreme=16, negative=16
    ),
    "county-sales": dict(repeated=40, space=40, blank=40, capital=20, misspelling=60, extreme=40),
}
# The only columns a negative number may go into: it can never be real there.
NEVER_NEGATIVE = {
    "seattle-weather": {"precipitation", "wind"},
    "gapminder": {"lifeExp", "pop", "gdpPercap"},
    "fuel-ratings": {
        "Engine size (L)",
        "City (L/100 km)",
        "Highway (L/100 km)",
        "Combined (L/100 km)",
        "Combined (mpg)",
        "CO2 emissions (g/km)",
    },
    "county-sales": set(),
}
PRESENT = [name for name in EXPECTED if (TABLES / f"{name}.csv").is_file()]

# The first run's three files for seed 1, hashed one after another. Its saved Qwen replies are
# fingerprinted on this exact input.
FIRST_RUN_SHA256 = "af0db5550aedeb58838dba2a423042b2ca932fa6427f843e7f2064f072d57272"


def test_the_first_runs_files_stay_byte_for_byte(tmp_path: Path) -> None:
    plant(TABLES / "seattle-weather.csv", tmp_path, seed=1)

    names = ("messy.csv", "answer_key.json", "row_map.json")
    together = b"".join((tmp_path / name).read_bytes() for name in names)
    assert hashlib.sha256(together).hexdigest() == FIRST_RUN_SHA256


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture(scope="module", params=[(t, s) for t in PRESENT for s in SEEDS], ids=str)
def planted(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> dict:
    table, seed = request.param
    out = tmp_path_factory.mktemp("planted")
    plant(TABLES / f"{table}.csv", out, seed=seed, recipe=RECIPES[table])
    key = json.loads((out / "answer_key.json").read_text(encoding="utf-8"))
    return {
        "table": table,
        "out": out,
        "clean": _rows(TABLES / f"{table}.csv"),
        "messy": _rows(out / "messy.csv"),
        "mistakes": key["mistakes"],
        "sees_all": key["sees_all"],
        "map": json.loads((out / "row_map.json").read_text(encoding="utf-8")),
    }


def _of(planted: dict, *kinds: str) -> list[dict]:
    return [m for m in planted["mistakes"] if m["type"] in kinds]


def _is_number(value: str) -> bool:
    try:
        float(value)
    except ValueError:
        return False
    return True


def test_the_counts_of_each_type(planted) -> None:
    assert Counter(m["type"] for m in planted["mistakes"]) == EXPECTED[planted["table"]]


def test_every_type_stays_under_five_percent_of_the_rows(planted) -> None:
    rows = len(planted["clean"])
    for kinds in (["repeated"], ["space"], ["blank"], ["capital", "misspelling"], ["extreme"]):
        assert len(_of(planted, *kinds)) < 0.05 * rows, kinds
    assert len(_of(planted, "negative")) < 0.05 * rows


def test_at_most_one_mistake_per_row(planted) -> None:
    rows = [m["row"] for m in planted["mistakes"]]
    rows += [m["copies"] for m in _of(planted, "repeated")]
    assert len(rows) == len(set(rows))


def test_the_messy_file_differs_from_the_clean_one_only_where_the_key_says(planted) -> None:
    clean, messy, row_map = planted["clean"], planted["messy"], planted["map"]
    changed = {(m["row"], m["column"]): m for m in planted["mistakes"] if m["column"]}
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
    assert Counter(row_map).most_common(1)[0][1] == 2
    assert set(row_map) == set(range(len(clean)))
    for m in _of(planted, "repeated"):
        assert messy[m["row"]] == messy[m["copies"]] == clean[row_map[m["copies"]]]


def test_spaces_and_only_spaces_go_into_text_columns(planted) -> None:
    for m in _of(planted, "space"):
        assert m["planted"] == m["original"] + " " and m["original"].strip()
    for m in _of(planted, "blank"):
        assert m["planted"] == "   "
    for m in _of(planted, "space", "blank"):  # never a column of numbers
        assert not all(_is_number(row[m["column"]]) for row in planted["clean"]), m["column"]


def test_extreme_numbers_are_outside_the_real_range_and_rare_in_each_column(planted) -> None:
    clean = planted["clean"]
    per_column = Counter(m["column"] for m in _of(planted, "extreme"))
    assert max(per_column.values()) < 0.01 * len(clean)
    for m in _of(planted, "extreme"):
        real = [Decimal(row[m["column"]]) for row in clean]
        original, wrong = Decimal(m["original"]), Decimal(m["planted"])
        assert original != 0 and wrong == original * 10 and "E" not in m["planted"]
        assert not min(real) <= wrong <= max(real)


def test_negative_numbers_only_where_they_can_never_be_real(planted) -> None:
    for m in _of(planted, "negative"):
        assert m["column"] in NEVER_NEGATIVE[planted["table"]]
        assert Decimal(m["original"]) > 0
        assert Decimal(m["planted"]) == -Decimal(m["original"])
    for column in NEVER_NEGATIVE[planted["table"]]:
        assert min(Decimal(row[column]) for row in planted["clean"]) >= 0, column


def _distance(a: str, b: str) -> int:
    """Edits between two words; swapping two neighbours is one edit."""
    rows = [[max(i, j) if 0 in (i, j) else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            rows[i][j] = min(
                rows[i - 1][j] + 1,
                rows[i][j - 1] + 1,
                rows[i - 1][j - 1] + (a[i - 1] != b[j - 1]),
            )
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[-1][-1]


def test_no_wrong_spelling_breaks_rule_14(planted) -> None:
    clean, messy = planted["clean"], planted["messy"]
    for m in _of(planted, "capital", "misspelling"):
        column, right, wrong = m["column"], m["original"], m["planted"]
        real = {row[column] for row in clean}
        assert len(right) > 1, "never a one-letter code"
        assert wrong not in real, "never another real value"
        if m["type"] == "capital":
            assert wrong.casefold() == right.casefold()
        else:
            assert wrong.casefold() not in {v.casefold() for v in real}
            near = _distance(wrong.casefold(), right.casefold())
            others = (v.casefold() for v in real if v != right)
            assert all(near < _distance(wrong.casefold(), v) for v in others), (wrong, right)
        written = Counter(row[column] for row in messy)
        assert written[right] > written[wrong], "the right form stays the common one"


def test_a_column_the_ai_sees_all_of_holds_at_most_twenty_values(planted) -> None:
    assert planted["sees_all"], "each table has one such column"
    for column in planted["sees_all"]:
        assert len({row[column] for row in planted["messy"]}) <= 20, column
    columns = {m["column"] for m in _of(planted, "capital", "misspelling")}
    for column in columns - set(planted["sees_all"]):
        assert len({row[column] for row in planted["clean"]}) > 20, column


def test_column_types_and_mistakes_survive_ingest(planted, tmp_path: Path) -> None:
    (tmp_path / "clean").mkdir()
    (tmp_path / "messy").mkdir()
    clean = ingest(TABLES / f"{planted['table']}.csv", tmp_path / "clean")
    messy = ingest(planted["out"] / "messy.csv", tmp_path / "messy")
    with duckdb.connect() as con:
        describe = "DESCRIBE SELECT * FROM read_parquet(?)"
        types = [row[:2] for row in con.execute(describe, [str(messy)]).fetchall()]
        assert types == [row[:2] for row in con.execute(describe, [str(clean)]).fetchall()]
        cursor = con.execute("SELECT * FROM read_parquet(?)", [str(messy)])
        names = [c[0] for c in cursor.description]
        rows = cursor.fetchall()
    for m in planted["mistakes"]:
        if not m["column"]:
            continue
        value = rows[m["row"]][names.index(m["column"])]
        if m["type"] in ("extreme", "negative"):
            assert Decimal(str(value)) == Decimal(m["planted"]), m
        else:
            assert value == m["planted"], m  # spaces and only-spaces cells are kept
    assert len(rows) - len(set(rows)) == EXPECTED[planted["table"]]["repeated"]


def test_the_same_seed_gives_the_same_files_and_each_round_differs(tmp_path: Path) -> None:
    for table in PRESENT:
        made = []
        for folder, seed in (("a", 11), ("b", 11), ("c", 12)):
            out = tmp_path / table / folder
            out.mkdir(parents=True)
            plant(TABLES / f"{table}.csv", out, seed=seed, recipe=RECIPES[table])
            made.append((out / "messy.csv").read_bytes())
        assert made[0] == made[1] != made[2], table


def test_every_table_in_the_folder_has_a_recipe() -> None:
    assert {p.stem for p in TABLES.glob("*.csv")} <= set(RECIPES)
