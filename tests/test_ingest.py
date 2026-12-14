"""Ingest: a CSV becomes Parquet, and bad input fails with one readable line."""

from pathlib import Path

import duckdb
import pytest

from eda_agent.stages.ingest import IngestError, ingest

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"


def query(parquet: Path, sql: str) -> list[tuple]:
    with duckdb.connect() as con:
        con.read_parquet(str(parquet)).create_view("t")
        return con.execute(sql).fetchall()


def test_csv_becomes_parquet_with_typed_columns(tmp_path: Path) -> None:
    parquet = ingest(TINY, tmp_path)

    assert parquet == tmp_path / "data.parquet"
    assert query(parquet, "SELECT count(*) FROM t") == [(6,)]
    assert [row[:2] for row in query(parquet, "DESCRIBE t")] == [
        ("InvoiceNo", "VARCHAR"),
        ("Description", "VARCHAR"),
        ("Quantity", "BIGINT"),
        ("InvoiceDate", "TIMESTAMP"),
        ("UnitPrice", "DOUBLE"),
        ("CustomerID", "BIGINT"),
    ]


def test_brackets_in_a_file_name_are_not_a_pattern(tmp_path: Path) -> None:
    (tmp_path / "data1.csv").write_bytes(b"a\n999\n")
    (tmp_path / "data[1].csv").write_bytes(b"a\n1\n")

    parquet = ingest(tmp_path / "data[1].csv", tmp_path)

    assert query(parquet, "SELECT a FROM t") == [(1,)]


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="file not found"):
        ingest(tmp_path / "nope.csv", tmp_path)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "no data rows"),
        (b"a,b\n", "no data rows"),
        ("name,x\ncafé,1\n".encode("latin-1"), "not UTF-8"),
        (bytes(range(128)) * 40, "could not read CSV"),
    ],
    ids=["empty", "header-only", "latin-1", "binary"],
)
def test_bad_file_fails_with_one_line(tmp_path: Path, content: bytes, message: str) -> None:
    csv = tmp_path / "bad.csv"
    csv.write_bytes(content)

    with pytest.raises(IngestError, match=message) as error:
        ingest(csv, tmp_path)

    assert "\n" not in str(error.value)
    assert not (tmp_path / "data.parquet").exists()


def test_a_column_named_like_the_hidden_row_number_is_refused_up_front(tmp_path: Path) -> None:
    # Cleaning needs `__row_id` for itself. Say so here, before any paid LLM call.
    csv = tmp_path / "clash.csv"
    csv.write_text("__row_id,x\n1,a\n", encoding="utf-8")

    with pytest.raises(IngestError, match="__row_id"):
        ingest(csv, tmp_path)

    assert not (tmp_path / "data.parquet").exists()


def test_the_row_number_name_clashes_whatever_the_case(tmp_path: Path) -> None:
    # DuckDB column names ignore case: __ROW_ID would be renamed behind the user's back.
    csv = tmp_path / "clash.csv"
    csv.write_text("__ROW_ID,x\n1,a\n", encoding="utf-8")

    with pytest.raises(IngestError, match="reserved"):
        ingest(csv, tmp_path)


def test_the_name_duckdb_uses_for_row_positions_is_reserved_too(tmp_path: Path) -> None:
    # Cleaning reads the file with `file_row_number`; a column of that name made DuckDB fail
    # inside clean(), after the paid calls. Refuse it up front instead.
    csv = tmp_path / "clash.csv"
    csv.write_text("File_Row_Number,x\n10,a\n", encoding="utf-8")

    with pytest.raises(IngestError, match="File_Row_Number is reserved"):
        ingest(csv, tmp_path)
