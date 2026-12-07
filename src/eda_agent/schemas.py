"""Pydantic models passed between pipeline steps."""

from pydantic import BaseModel, Field


class ColumnProfile(BaseModel):
    """Stats for one column. Dates in min and max are stored as text so they survive JSON."""

    name: str
    dtype: str
    nulls: int
    null_pct: float
    distinct: int
    min: int | float | str | None = None
    max: int | float | str | None = None
    mean: float | None = None


class Profile(BaseModel):
    rows: int
    duplicate_rows: int
    columns: list[ColumnProfile]


class Issue(BaseModel):
    """A data-quality issue. Fields arrive in milestone 3 (Triage)."""


class CleaningPlan(BaseModel):
    """Operations arrive in milestone 3 (ADR-0003)."""

    operations: list[dict] = Field(default_factory=list)


class ChartSpec(BaseModel):
    """A chart to draw. Fields arrive in milestone 5 (ADR-0006)."""


class Claim(BaseModel):
    """A checked insight. Fields arrive in milestone 5 (ADR-0007)."""
