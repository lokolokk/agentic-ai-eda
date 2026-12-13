"""Turn a profile and flags into the text Qwen reads. Everything from the user's file is marked.

ADR-0009: names and values are cut short and cannot close the block they sit in, so a cell or a
column name cannot write instructions outside its own marker.
"""

from eda_agent.schemas import ColumnProfile, Flag, Profile, ValueCount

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
