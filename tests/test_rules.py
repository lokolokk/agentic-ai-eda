"""Rules: code flags the obvious problems from the profile, in a fixed order with stable ids."""

from pathlib import Path

from eda_agent.schemas import ColumnProfile, Flag, Profile
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import profile
from eda_agent.stages.rules import flag

SAMPLE = Path(__file__).parent.parent / "samples" / "online_retail_5k.csv"


def column(name: str, dtype: str = "VARCHAR", nulls: int = 0, **stats) -> ColumnProfile:
    return ColumnProfile(
        name=name,
        dtype=dtype,
        nulls=nulls,
        null_pct=round(100 * nulls / 200, 2),
        distinct=3,
        **stats,
    )


def table(*columns: ColumnProfile, duplicates: int = 0) -> Profile:
    return Profile(rows=200, duplicate_rows=duplicates, columns=list(columns))


def test_a_clean_table_has_no_flags() -> None:
    clean = table(column("name", padded=0, blanks=0), column("qty", "BIGINT", negatives=0, zeros=0))

    assert flag(clean) == []


def test_each_problem_becomes_a_flag_with_a_kind_column_and_detail() -> None:
    messy = table(
        column("city", nulls=10, padded=4, blanks=2),
        column("qty", "BIGINT", negatives=3, min=-80, zeros=5),
        duplicates=8,
    )

    assert flag(messy) == [
        Flag(id="F1", kind="duplicate", column="", detail="8 duplicate rows (4.0%)"),
        Flag(id="F2", kind="missing", column="city", detail="10 missing (5.0%)"),
        Flag(
            id="F3",
            kind="whitespace",
            column="city",
            detail="4 values with leading or trailing spaces",
        ),
        Flag(id="F4", kind="blank", column="city", detail="2 whitespace-only values"),
        Flag(
            id="F5",
            kind="impossible_value",
            column="qty",
            detail="3 negative values (lowest -80)",
        ),
        Flag(id="F6", kind="impossible_value", column="qty", detail="5 zeros"),
    ]


def test_inf_nan_and_constant_columns_are_profile_facts_not_flags() -> None:
    odd = table(
        column("temp", "DOUBLE", negatives=0, zeros=0, non_finite=7),
        column("currency", constant=True),
    )

    assert flag(odd) == []


def test_the_same_profile_gives_the_same_ids() -> None:
    messy = table(column("a", nulls=1), column("b", nulls=2), duplicates=1)

    assert flag(messy) == flag(messy)
    assert [f.id for f in flag(messy)] == ["F1", "F2", "F3"]


def test_the_sample_flags_match_the_known_mess(tmp_path: Path) -> None:
    # Expected numbers: samples/README.md, plus the whitespace count found by hand in DuckDB.
    flags = flag(profile(ingest(SAMPLE, tmp_path), tmp_path))
    found = {(f.kind, f.column): f.detail for f in flags}

    assert found[("duplicate", "")] == "79 duplicate rows (1.58%)"
    assert found[("missing", "CustomerID")] == "1,205 missing (24.1%)"
    assert found[("missing", "Description")] == "12 missing (0.24%)"
    assert found[("whitespace", "Description")].startswith("962 values")
    assert found[("impossible_value", "Quantity")].startswith("72 negative values")
    assert found[("impossible_value", "UnitPrice")] == "12 zeros"
    assert [f.id for f in flags] == [f"F{i}" for i in range(1, len(flags) + 1)]
