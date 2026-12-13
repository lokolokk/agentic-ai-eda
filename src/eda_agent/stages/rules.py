"""Rules: flag the obvious problems from the profile. Plain code, no LLM.

Flags are the floor for the Inspector (ADR-0013): the LLM may dismiss one with a reason,
never lose it.
Constant columns and inf/nan are profile facts only, not flags (decided at checkpoint A).
"""

from eda_agent.schemas import ColumnProfile, Flag, IssueKind, Profile


def flag(profile: Profile) -> list[Flag]:
    """Flags in a fixed order (table first, then columns in order), numbered F1, F2, ..."""
    found: list[tuple[IssueKind, str, str]] = []
    if profile.duplicate_rows:
        pct = round(100 * profile.duplicate_rows / profile.rows, 2)
        found.append(("duplicate", "", f"{profile.duplicate_rows:,} duplicate rows ({pct}%)"))
    for column in profile.columns:
        found.extend((kind, column.name, detail) for kind, detail in _column_flags(column))
    return [
        Flag(id=f"F{number}", kind=kind, column=name, detail=detail)
        for number, (kind, name, detail) in enumerate(found, start=1)
    ]


def _column_flags(column: ColumnProfile) -> list[tuple[IssueKind, str]]:
    found: list[tuple[IssueKind, str]] = []
    if column.nulls:
        found.append(("missing", f"{column.nulls:,} missing ({column.null_pct}%)"))
    if column.padded:
        found.append(("whitespace", f"{column.padded:,} values with leading or trailing spaces"))
    if column.blanks:
        found.append(("blank", f"{column.blanks:,} whitespace-only values"))
    if column.negatives:
        found.append(
            ("impossible_value", f"{column.negatives:,} negative values (lowest {column.min})")
        )
    if column.zeros:
        found.append(("impossible_value", f"{column.zeros:,} zeros"))
    return found
