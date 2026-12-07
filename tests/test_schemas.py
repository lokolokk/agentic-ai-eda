"""Schemas: the profile survives JSON, and the agent outputs start empty."""

from eda_agent.schemas import ChartSpec, Claim, CleaningPlan, ColumnProfile, Issue, Profile


def test_profile_round_trips_through_json() -> None:
    profile = Profile(
        rows=3,
        duplicate_rows=1,
        columns=[
            ColumnProfile(
                name="Quantity",
                dtype="BIGINT",
                nulls=0,
                null_pct=0.0,
                distinct=2,
                min=-80,
                max=12,
                mean=1.5,
            ),
            ColumnProfile(
                name="InvoiceDate",
                dtype="TIMESTAMP",
                nulls=1,
                null_pct=33.3,
                distinct=2,
                min="2010-12-01 08:26:00",
                max="2010-12-02 17:00:00",
            ),
            ColumnProfile(name="Country", dtype="VARCHAR", nulls=0, null_pct=0.0, distinct=1),
        ],
    )

    loaded = Profile.model_validate_json(profile.model_dump_json())

    assert loaded == profile
    assert isinstance(loaded.columns[0].min, int)


def test_agent_outputs_start_empty() -> None:
    assert CleaningPlan().operations == []
    for shell in (Issue, ChartSpec, Claim):
        shell()
