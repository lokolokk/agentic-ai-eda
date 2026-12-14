"""Profile: the counts match what you get by hand from the tiny fixture."""

from pathlib import Path

import duckdb

from eda_agent.schemas import ColumnProfile, Profile, ValueCount
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import profile

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"
SAMPLE = Path(__file__).parent.parent / "samples" / "online_retail_5k.csv"


def column(name: str, dtype: str, nulls: int, null_pct: float, distinct: int, **stats):
    return ColumnProfile(
        name=name, dtype=dtype, nulls=nulls, null_pct=null_pct, distinct=distinct, **stats
    )


def counts(*pairs: tuple[str, int]) -> list[ValueCount]:
    return [ValueCount(value=value, count=count) for value, count in pairs]


def test_profile_matches_hand_counted_values(tmp_path: Path) -> None:
    result = profile(ingest(TINY, tmp_path), tmp_path)

    assert result == Profile(
        rows=6,
        duplicate_rows=1,
        columns=[
            column(
                "InvoiceNo",
                "VARCHAR",
                0,
                0.0,
                5,
                padded=0,
                blanks=0,
                min_length=6,
                max_length=7,
                top_values=counts(
                    ("536365", 2), ("536366", 1), ("536367", 1), ("536369", 1), ("C536368", 1)
                ),
                shapes=counts(("999999", 5), ("A999999", 1)),
            ),
            column(
                "Description",
                "VARCHAR",
                1,
                16.67,
                3,
                padded=0,
                blanks=0,
                min_length=3,
                max_length=7,
                top_values=counts(("MUG", 3), ("HOLDER", 1), ("LANTERN", 1)),
                shapes=counts(("AAA", 3), ("AAAAAA", 1), ("AAAAAAA", 1)),
            ),
            column(
                "Quantity",
                "BIGINT",
                0,
                0.0,
                4,
                min=-2,
                max=12,
                mean=5.0,
                negatives=1,
                zeros=0,
                std=4.5166,
            ),
            column(
                "InvoiceDate",
                "TIMESTAMP",
                0,
                0.0,
                5,
                min="2010-12-01 08:26:00",
                max="2010-12-02 12:00:00",
            ),
            column(
                "UnitPrice",
                "DOUBLE",
                0,
                0.0,
                4,
                min=1.5,
                max=4.5,
                mean=2.75,
                negatives=0,
                zeros=0,
                non_finite=0,
                std=0.9874,
            ),
            column(
                "CustomerID",
                "BIGINT",
                2,
                33.33,
                2,
                min=13047,
                max=17850,
                mean=15448.5,
                negatives=0,
                zeros=0,
                std=2773.0133,
            ),
        ],
    )


def test_profile_is_saved_as_json(tmp_path: Path) -> None:
    result = profile(ingest(TINY, tmp_path), tmp_path)

    saved = (tmp_path / "profile.json").read_text(encoding="utf-8")

    assert Profile.model_validate_json(saved) == result


def test_the_profile_file_name_can_be_chosen(tmp_path: Path) -> None:
    # The cleaned data is profiled into its own file, so profile.json keeps describing the input.
    parquet = ingest(TINY, tmp_path)
    first = profile(parquet, tmp_path)

    second = profile(parquet, tmp_path, "profile_clean.json")

    saved = (tmp_path / "profile_clean.json").read_text(encoding="utf-8")
    assert Profile.model_validate_json(saved) == second
    assert Profile.model_validate_json((tmp_path / "profile.json").read_text("utf-8")) == first


def test_column_names_are_data_not_sql(tmp_path: Path) -> None:
    csv = tmp_path / "odd.csv"
    csv.write_text('"a ""b""; DROP TABLE t","select"\n1,2\n', encoding="utf-8")

    result = profile(ingest(csv, tmp_path), tmp_path)

    assert [c.name for c in result.columns] == ['a "b"; DROP TABLE t', "select"]
    assert [c.max for c in result.columns] == [1, 2]


def test_timezone_dates_load_and_read_as_utc(tmp_path: Path) -> None:
    csv = tmp_path / "tz.csv"
    # The second value has no zone: it must not shift with the computer's own timezone.
    csv.write_text("when\n2024-01-01T10:00:00Z\n2024-01-02 11:00:00\n", encoding="utf-8")

    [when] = profile(ingest(csv, tmp_path), tmp_path).columns

    assert (when.min, when.max) == ("2024-01-01 10:00:00+00", "2024-01-02 11:00:00+00")


def test_number_stats_skip_infinity_and_nan(tmp_path: Path) -> None:
    csv = tmp_path / "special.csv"
    csv.write_text("a\n1.5\ninf\n-inf\nnan\n", encoding="utf-8")

    result = profile(ingest(csv, tmp_path), tmp_path)

    [a] = result.columns
    assert (a.min, a.max, a.mean, a.distinct) == (1.5, 1.5, 1.5, 4)
    saved = (tmp_path / "profile.json").read_text(encoding="utf-8")
    assert Profile.model_validate_json(saved) == result


def test_a_mean_too_big_to_hold_is_left_blank(tmp_path: Path) -> None:
    csv = tmp_path / "huge.csv"
    csv.write_text("a\n1e308\n1e308\n", encoding="utf-8")

    [a] = profile(ingest(csv, tmp_path), tmp_path).columns

    assert a.mean is None


def profile_of(tmp_path: Path, csv_text: str) -> Profile:
    csv = tmp_path / "in.csv"
    csv.write_text(csv_text, encoding="utf-8")
    return profile(ingest(csv, tmp_path), tmp_path)


def test_text_checks_count_padding_and_blanks(tmp_path: Path) -> None:
    # Unquoted and quoted empty cells become missing at ingest, so only blank-but-not-empty
    # text ("   ") is left for the blank count.
    [a, _] = profile_of(tmp_path, 'a,b\nx,1\n"  y ",2\n"   ",3\nx,4\n,5\n"",6\n').columns

    # A blank cell is counted as blank only, not also as padded.
    assert (a.nulls, a.padded, a.blanks) == (2, 1, 1)
    assert (a.min_length, a.max_length) == (1, 4)
    assert a.top_values == counts(("x", 2), ("   ", 1), ("  y ", 1))
    assert a.shapes == counts(("A", 2), ("   ", 1), ("  A ", 1))


def test_few_values_are_all_listed_many_are_cut_to_five(tmp_path: Path) -> None:
    few = "c\n" + "".join(f"v{i % 3}\n" for i in range(7))
    many = "c\n" + "".join(f"v{i % 25:02}\n" for i in range(50))

    [c_few] = profile_of(tmp_path, few).columns
    [c_many] = profile_of(tmp_path, many).columns

    assert c_few.top_values == counts(("v0", 3), ("v1", 2), ("v2", 2))
    assert len(c_many.top_values) == 5
    assert c_many.top_values[0] == ValueCount(value="v00", count=2)


def test_unique_and_constant_columns_are_flagged(tmp_path: Path) -> None:
    ids, same, mixed = profile_of(tmp_path, "id,same,mixed\nu1,k,a\nu2,k,a\nu3,k,b\n").columns

    assert (ids.all_unique, ids.constant, ids.top_values) == (True, False, [])
    assert (same.all_unique, same.constant) == (False, True)
    assert (mixed.all_unique, mixed.constant) == (False, False)


def test_stored_values_are_cut_to_fifty_characters(tmp_path: Path) -> None:
    [c] = profile_of(tmp_path, "c\n" + "x" * 60 + "\n" + "x" * 60 + "\n").columns

    [top] = c.top_values
    assert len(top.value) == 50 and top.value.endswith("…") and top.count == 2


def test_shapes_are_left_out_of_long_text(tmp_path: Path) -> None:
    [c] = profile_of(tmp_path, "c\n" + "a" * 21 + "\n" + "b" * 21 + "\n").columns

    assert (c.max_length, c.shapes) == (21, [])


def test_number_checks_count_signs_and_non_finite(tmp_path: Path) -> None:
    [a] = profile_of(tmp_path, "a\n1.5\ninf\n-inf\nnan\n0\n-2\n").columns

    # Counts cover finite values only: -inf is not a negative, so only -2 is.
    assert (a.negatives, a.zeros, a.non_finite) == (1, 1, 3)
    assert a.std == 1.7559


def test_sample_counts_match_what_a_second_tool_finds(tmp_path: Path) -> None:
    # Expected numbers: samples/README.md, plus DuckDB queries run by hand on the CSV.
    result = profile(ingest(SAMPLE, tmp_path), tmp_path)
    by_name = {c.name: c for c in result.columns}

    assert by_name["Description"].padded == 962
    assert by_name["UnitPrice"].zeros == 12
    assert by_name["Quantity"].negatives == 72
    assert by_name["InvoiceNo"].shapes == counts(("999999", 4930), ("A999999", 70))
    assert len(by_name["Country"].top_values) == 7
    assert ValueCount(value="EIRE", count=24) in by_name["Country"].top_values
    assert by_name["CustomerID"].all_unique is False


def test_accented_letters_have_the_same_shape_as_plain_ones(tmp_path: Path) -> None:
    [c] = profile_of(tmp_path, "c\nCafé\nCafe\n").columns

    assert c.shapes == counts(("AAAA", 2))


def test_a_text_column_of_distinct_values_with_one_null_lists_none(tmp_path: Path) -> None:
    [c] = profile_of(tmp_path, "c,d\nu1,1\nu2,2\n,3\n").columns[:1]

    assert (c.all_unique, c.top_values) == (False, [])


def test_a_table_with_no_rows_profiles_without_dividing_by_zero(tmp_path: Path) -> None:
    # Cleaning can drop every row (drop rows where q > 0). The cleaned data is still profiled.
    path = tmp_path / "empty.parquet"
    duckdb.sql(
        "COPY (SELECT * FROM (VALUES ('a', 1)) t(d, q) WHERE false) "
        f"TO '{path.as_posix()}' (FORMAT parquet)"
    )

    result = profile(path, tmp_path)

    assert (result.rows, result.duplicate_rows) == (0, 0)
    assert [(c.name, c.nulls, c.null_pct, c.distinct) for c in result.columns] == [
        ("d", 0, 0.0, 0),
        ("q", 0, 0.0, 0),
    ]
