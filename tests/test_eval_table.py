"""The eval's clean table really is clean: every mistake in a messy copy is one we planted."""

import hashlib
from pathlib import Path

import duckdb
import pytest

TABLE = Path(__file__).parents[1] / "eval" / "tables" / "seattle-weather.csv"
WORDS = {"drizzle", "fog", "rain", "snow", "sun"}


@pytest.fixture(scope="module")
def data():
    with duckdb.connect() as con:
        con.read_csv(str(TABLE), sample_size=-1).create_view("data")
        yield con


def _one(data: duckdb.DuckDBPyConnection, sql: str) -> tuple:
    return data.execute(sql).fetchall()[0]


def test_the_file_is_the_pinned_one() -> None:
    raw = TABLE.read_bytes()
    assert len(raw) == 48_219
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    assert blob == "0f38b53bdc1c42c5e5d484f33b9d4d7b229e0e59"


def test_columns_and_types(data) -> None:
    found = [(name, dtype) for name, dtype, *_ in data.execute("DESCRIBE data").fetchall()]
    assert found == [
        ("date", "DATE"),
        ("precipitation", "DOUBLE"),
        ("temp_max", "DOUBLE"),
        ("temp_min", "DOUBLE"),
        ("wind", "DOUBLE"),
        ("weather", "VARCHAR"),
    ]


def test_no_missing_values(data) -> None:
    for name, *_ in data.execute("DESCRIBE data").fetchall():
        assert _one(data, f'SELECT count(*) FROM data WHERE "{name}" IS NULL') == (0,), name


def test_no_repeated_rows_and_one_row_per_date(data) -> None:
    assert _one(data, "SELECT count(*) FROM data") == (1461,)
    assert _one(data, "SELECT count(*) FROM (SELECT DISTINCT * FROM data)") == (1461,)
    assert _one(data, "SELECT count(DISTINCT date) FROM data") == (1461,)
    # 2012 to 2015 with one leap year: 1461 days, so no day is left out either.
    first, last = _one(data, "SELECT min(date)::VARCHAR, max(date)::VARCHAR FROM data")
    assert (first, last) == ("2012-01-01", "2015-12-31")


def test_only_the_five_weather_words_and_no_edge_spaces(data) -> None:
    words = {row[0] for row in data.execute("SELECT DISTINCT weather FROM data").fetchall()}
    assert words == WORDS  # exact words, so no edge space or capital either
    assert b" ," not in TABLE.read_bytes() and b", " not in TABLE.read_bytes()


def test_sensible_ranges(data) -> None:
    ranges = {
        "precipitation": (0, 100),
        "temp_max": (-30, 45),
        "temp_min": (-30, 30),
        "wind": (0, 20),
    }
    for name, (low, high) in ranges.items():
        found_low, found_high = _one(data, f"SELECT min({name}), max({name}) FROM data")
        assert low <= found_low <= found_high <= high, name
    assert _one(data, "SELECT count(*) FROM data WHERE temp_min > temp_max") == (0,)
