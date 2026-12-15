"""Turn a profile and flags into the text Qwen reads. Everything from the user's file is marked.

ADR-0009: names and values are cut short and cannot close the block they sit in, so a cell or a
column name cannot write instructions outside its own marker.
"""

from typing import NamedTuple

from eda_agent.schemas import (
    ChartSpec,
    CleaningLog,
    CleaningPlan,
    ColumnProfile,
    Decision,
    Flag,
    InspectorResult,
    Profile,
    ValueCount,
)

NAME_MAX = 60
QUESTION_MAX = 300
VALUE_MAX = 40
NOTE_MAX = 400  # longest Qwen sentence kept


def clean(text: str, limit: int) -> str:
    """Cut to `limit`, drop control characters, and swap angle brackets for look-alikes."""
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    text = text.replace("<", "‹").replace(">", "›")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def shown_names(profile: Profile) -> dict[str, str]:
    """Raw column name -> the name Qwen is shown. Shown names are unique, so they map back."""
    shown: dict[str, str] = {}
    used: set[str] = set()
    for column in profile.columns:
        base = candidate = clean(column.name, NAME_MAX)
        number = 2
        while candidate in used:
            candidate = f"{base}#{number}"
            number += 1
        used.add(candidate)
        shown[column.name] = candidate
    return shown


def describe(
    profile: Profile,
    flags: list[Flag],
    question: str | None = None,
    notes: list[str] | None = None,
) -> str:
    """The `<data>` block: table facts, column facts, flags, and the question if there is one.

    `notes` are extra lines the caller built. Any text in them that came from Qwen (it may echo
    text from the file) must already be passed through `clean()`.
    """
    names = shown_names(profile)
    lines = [f"table: {profile.rows:,} rows, {profile.duplicate_rows:,} duplicate rows"]
    lines += [_column(c, names[c.name]) for c in profile.columns]
    if flags:
        lines.append("flags:")
        lines += [_flag(f, names) for f in flags]
    lines += notes or []
    block = "<data>\n" + "\n".join(lines) + "\n</data>"
    if question:
        block += f"\n<question>{clean(question, QUESTION_MAX)}</question>"
    return block


def _column(c: ColumnProfile, shown: str) -> str:
    parts = [
        f"<col>{shown}</col> {c.dtype}",
        f"nulls {c.nulls} ({c.null_pct}%)",
        f"distinct {c.distinct}",
    ]
    if c.constant:
        parts.append("CONSTANT")
    if c.all_unique:
        parts.append("ALL UNIQUE")
    for label, value in (
        ("min", c.min),
        ("max", c.max),
        ("mean", c.mean),
        ("std", c.std),
        ("negatives", c.negatives),
        ("zeros", c.zeros),
        ("non-finite", c.non_finite),
        ("padded", c.padded),
        ("blanks", c.blanks),
    ):
        if value is not None:
            parts.append(f"{label} {clean(str(value), VALUE_MAX)}")
    if c.min_length is not None:
        parts.append(f"length {c.min_length} to {c.max_length}")
    if c.top_values:
        parts.append("values: " + _counts(c.top_values))
    if c.shapes:
        parts.append("shapes: " + _counts(c.shapes))
    return " | ".join(parts)


def shown_values(column: ColumnProfile) -> dict[str, str]:
    """Shown value -> real value, only for values that map back exactly.

    A value cut to fit the summary, or sharing its shown form with another value, is left out.
    """
    seen: dict[str, list[str]] = {}
    for v in column.top_values:
        seen.setdefault(clean(v.value, VALUE_MAX), []).append(v.value)
    return {
        shown: raws[0]
        for shown, raws in seen.items()
        if len(raws) == 1 and len(raws[0]) <= VALUE_MAX
    }


def all_shown_values(column: ColumnProfile) -> set[str]:
    """Every value form Qwen was shown for this column, usable or not."""
    return {clean(v.value, VALUE_MAX) for v in column.top_values}


def _counts(items: list[ValueCount]) -> str:
    return ", ".join(f"<v>{clean(i.value, VALUE_MAX)}</v>×{i.count:,}" for i in items)


def _flag(f: Flag, names: dict[str, str]) -> str:
    where = f"<col>{names[f.column]}</col>" if f.column else "(whole table)"
    return f"{f.id} {f.kind} {where}: {f.detail}"


class Unfixed(NamedTuple):
    """A fix that did not reach the cleaned table: undone by its cell check, or not approved."""

    issue_id: str
    column: str  # "" for the whole table
    status: str  # "undone" or "not approved"
    what: str  # code's words, e.g. "trim_whitespace" or the cleaning log's description
    why: str  # what the cell check found, for an undone fix


def unfixed(
    plan: CleaningPlan,
    decisions: list[Decision],
    cleaning: CleaningLog,
    inspected: InspectorResult | None = None,
) -> list[Unfixed]:
    """Every planned fix that is not in the cleaned table. Code's words only, never Qwen's.

    With `inspected`, a fix the Inspector dismissed and that stayed dismissed is left out: it was
    never meant to run, so it is no warning. Without it, every fix that did not run is listed.
    """
    dismissed = {d.flag_id for d in inspected.dismissed} if inspected else set()
    approved = {d.issue_id: d.approved for d in decisions}
    undone = {o.issue_id: o for o in cleaning.operations if o.status == "undone"}
    found = []
    for op in plan.operations:
        if op.issue_id in undone:
            done = undone[op.issue_id]
            found.append(
                Unfixed(op.issue_id, op.column, "undone", done.description, done.check.problem)
            )
        elif not approved.get(op.issue_id, False) and op.issue_id not in dismissed:
            found.append(Unfixed(op.issue_id, op.column, "not approved", f"{op.op}", ""))
    return found


def cleaning_notes(
    profile: Profile,
    inspected: InspectorResult,
    plan: CleaningPlan,
    decisions: list[Decision],
    cleaning: CleaningLog,
) -> list[str]:
    """The extra lines of the agents' `<data>` block (rule 8): what each column means, and what
    cleaning did (applied, undone, not approved). Qwen's reasons are not passed on."""
    names = shown_names(profile)

    def where(column: str) -> str:
        return f"<col>{names[column]}</col>" if column in names else "(whole table)"

    notes = [f"cleaning: {cleaning.rows_before:,} rows → {cleaning.rows_after:,} rows"]
    notes += [
        f"meaning of <col>{names[m.column]}</col>: {clean(m.meaning, NOTE_MAX)}"
        for m in inspected.column_meanings
        if m.column in names
    ]
    for done in cleaning.operations:
        if done.status == "applied":
            notes.append(f"applied {done.issue_id}: {clean(done.description, NOTE_MAX)}")
    for fix in unfixed(plan, decisions, cleaning):
        line = f"{fix.status} {fix.issue_id}: {fix.what} on {where(fix.column)}"
        notes.append(line + (f" ({clean(fix.why, NOTE_MAX)})" if fix.why else ""))
    return notes


def with_raw_names(spec: ChartSpec, raw: dict[str, str], profile: Profile) -> ChartSpec:
    """Swap the column names and text filter value Qwen was shown for the file's own."""
    columns = {c.name: c for c in profile.columns}

    def name(shown: str) -> str:
        return raw.get(shown, shown)

    fix = {
        "by": name(spec.by),
        "measure": name(spec.measure),
        "times": name(spec.times),
        "filter_column": name(spec.filter_column),
    }
    target = columns.get(fix["filter_column"])
    if target is not None and target.dtype == "VARCHAR":
        fix["value"] = shown_values(target).get(spec.value, spec.value)
    return spec.model_copy(update=fix)


def shown_profile(profile: Profile) -> Profile:
    """A copy whose column names are the ones Qwen is shown, so an error about a column never
    echoes the file's raw name (ADR-0009). Used to check what Qwen wrote, before mapping back."""
    names = shown_names(profile)
    columns = [c.model_copy(update={"name": names[c.name]}) for c in profile.columns]
    return profile.model_copy(update={"columns": columns})
