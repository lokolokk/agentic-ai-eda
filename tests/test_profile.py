"""Profile: the counts match what you get by hand from the tiny fixture."""

from pathlib import Path

from eda_agent.schemas import ColumnProfile, Profile
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import profile

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"


def column(name: str, dtype: str, nulls: int, null_pct: float, distinct: int, **stats):
    return ColumnProfile(
        name=name, dtype=dtype, nulls=nulls, null_pct=null_pct, distinct=distinct, **stats
    )


def test_profile_matches_hand_counted_values(tmp_path: Path) -> None:
    result = profile(ingest(TINY, tmp_path), tmp_path)

    assert result == Profile(
        rows=6,
        duplicate_rows=1,
        columns=[
            column("InvoiceNo", "VARCHAR", 0, 0.0, 5),
            column("Description", "VARCHAR", 1, 16.67, 3),
            column("Quantity", "BIGINT", 0, 0.0, 4, min=-2, max=12, mean=5.0),
            column(
                "InvoiceDate",
                "TIMESTAMP",
                0,
                0.0,
                5,
                min="2010-12-01 08:26:00",
                max="2010-12-02 12:00:00",
            ),
            column("UnitPrice", "DOUBLE", 0, 0.0, 4, min=1.5, max=4.5, mean=2.75),
            column("CustomerID", "BIGINT", 2, 33.33, 2, min=13047, max=17850, mean=15448.5),
        ],
    )


def test_profile_is_saved_as_json(tmp_path: Path) -> None:
    result = profile(ingest(TINY, tmp_path), tmp_path)

    saved = (tmp_path / "profile.json").read_text(encoding="utf-8")

    assert Profile.model_validate_json(saved) == result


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
