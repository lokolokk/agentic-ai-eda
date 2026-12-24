"""Every extra clean table really is clean, counted with plain DuckDB.

Weather has its own test (test_eval_table.py). A new CSV in eval/tables needs a line in EXPECTED.
"""

import hashlib
from pathlib import Path

import duckdb
import pytest

from eda_agent.stages.ingest import ingest

TABLES = Path(__file__).parents[1] / "eval" / "tables"

# Per table: the file's hash, its rows, each column's type after `ingest`, and the ranges.
EXPECTED = {
    "gapminder": {
        "sha256": "a89295c2cc9740b95146bf71adb1c4da350822735557b70abbbc53d7ffb6936f",
        "rows": 1704,  # 142 countries x 12 years
        "types": {
            "country": "VARCHAR",
            "continent": "VARCHAR",
            "year": "BIGINT",
            "lifeExp": "DOUBLE",
            "pop": "BIGINT",
            "gdpPercap": "DOUBLE",
        },
        "ranges": {
            "year": (1952, 2007),
            "lifeExp": (20, 90),
            "pop": (50_000, 1_400_000_000),
            "gdpPercap": (200, 120_000),
        },
    },
    "fuel-ratings": {
        "sha256": "e49b5f9aae4cd62c955fe243bbdb2d3819ce3543093a82c49aac3ba6608f20cf",
        "rows": 701,
        "types": {
            "Model year": "BIGINT",
            "Make": "VARCHAR",
            "Model": "VARCHAR",
            "Vehicle class": "VARCHAR",
            "Engine size (L)": "DOUBLE",
            "Cylinders": "BIGINT",
            "Transmission": "VARCHAR",
            "Fuel type": "VARCHAR",
            "City (L/100 km)": "DOUBLE",
            "Highway (L/100 km)": "DOUBLE",
            "Combined (L/100 km)": "DOUBLE",
            "Combined (mpg)": "BIGINT",
            "CO2 emissions (g/km)": "BIGINT",
            "CO2 rating": "BIGINT",
            "Smog rating": "BIGINT",
        },
        "ranges": {
            "Model year": (2025, 2025),
            "Engine size (L)": (0.6, 9),
            "Cylinders": (2, 16),
            "City (L/100 km)": (3, 35),
            "Highway (L/100 km)": (3, 25),
            "Combined (L/100 km)": (3, 30),
            "Combined (mpg)": (9, 90),
            "CO2 emissions (g/km)": (50, 700),
            "CO2 rating": (1, 10),
            "Smog rating": (1, 10),
        },
    },
    "county-sales": {
        "sha256": "cbac7263c05c0427a84486e284cc351674e06b54d1ad63166bb327573d3327a5",
        "rows": 11567,  # 11,578 less the 11 with no supplier
        "types": {
            "calendar_year": "BIGINT",
            "cal_month_num": "BIGINT",
            "supplier": "VARCHAR",
            "item_code": "VARCHAR",  # a code is a name, not a number
            "item_description": "VARCHAR",
            "item_type": "VARCHAR",
            "rtl_sales": "DOUBLE",
            "rtl_transfers": "DOUBLE",
            "whs_sales": "DOUBLE",
        },
        "ranges": {  # returns and credits are negative
            "calendar_year": (2020, 2020),
            "cal_month_num": (9, 9),
            "rtl_sales": (-100, 5_000),
            "rtl_transfers": (-100, 5_000),
            "whs_sales": (-5_000, 20_000),
        },
    },
}
NEW_TABLES = sorted(p.stem for p in TABLES.glob("*.csv") if p.stem != "seattle-weather")


@pytest.fixture(scope="module", params=NEW_TABLES)
def table(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory):
    name = request.param
    parquet = ingest(TABLES / f"{name}.csv", tmp_path_factory.mktemp(name))
    with duckdb.connect() as con:
        con.read_parquet(str(parquet)).create("data")
        described = con.execute("DESCRIBE data").fetchall()
        yield name, con, {column: dtype for column, dtype, *_ in described}


def _one(con: duckdb.DuckDBPyConnection, sql: str) -> tuple:
    return con.execute(sql).fetchall()[0]


def _texts(types: dict[str, str]) -> list[str]:
    return [column for column, dtype in types.items() if dtype == "VARCHAR"]


def test_the_file_is_the_pinned_one(table) -> None:
    name, _, _ = table
    raw = (TABLES / f"{name}.csv").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == EXPECTED[name]["sha256"]
    assert b"\r" not in raw


def test_rows_columns_and_types_after_ingest(table) -> None:
    name, con, types = table
    assert types == EXPECTED[name]["types"]
    assert _one(con, "SELECT count(*) FROM data") == (EXPECTED[name]["rows"],)


def test_no_missing_values(table) -> None:
    _, con, types = table
    for column, dtype in types.items():
        empty = f'"{column}" IS NULL'
        if dtype == "VARCHAR":
            empty += f""" OR regexp_full_match("{column}", '\\s*')"""
        assert _one(con, f"SELECT count(*) FROM data WHERE {empty}") == (0,), column


def test_no_repeated_rows(table) -> None:
    name, con, _ = table
    assert _one(con, "SELECT count(*) FROM (SELECT DISTINCT * FROM data)") == (
        EXPECTED[name]["rows"],
    )


def test_no_spaces_at_the_edges(table) -> None:
    _, con, types = table
    for column in _texts(types):
        sql = f"""SELECT count(*) FROM data WHERE regexp_matches("{column}", '^\\s|\\s$')"""
        assert _one(con, sql) == (0,), column


def test_no_two_spellings_of_one_word(table) -> None:
    """Two values that differ only in capitals or in how many spaces they hold."""
    _, con, types = table
    for column in _texts(types):
        sql = f"""SELECT count(*) FROM (
            SELECT lower(regexp_replace("{column}", '\\s+', ' ', 'g')) AS word FROM data
            GROUP BY word HAVING count(DISTINCT "{column}") > 1)"""
        assert _one(con, sql) == (0,), column


def test_no_two_county_rows_share_an_item_code(table) -> None:
    name, con, _ = table
    if name != "county-sales":
        pytest.skip("only county sales has item codes")
    sql = "SELECT count(DISTINCT item_code), count(*) FILTER (WHERE item_code LIKE 'I%') FROM data"
    assert _one(con, sql) == (11567, 11567)


def test_sensible_ranges(table) -> None:
    name, con, _ = table
    for column, (low, high) in EXPECTED[name]["ranges"].items():
        found_low, found_high = _one(con, f'SELECT min("{column}"), max("{column}") FROM data')
        assert low <= found_low <= found_high <= high, column
