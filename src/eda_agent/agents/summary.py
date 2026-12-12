"""Turn a profile and flags into the text Qwen reads. Everything from the user's file is marked.

ADR-0009: names and values are cut short and cannot close the block they sit in, so a cell or a
column name cannot write instructions outside its own marker.
"""

from eda_agent.schemas import ColumnProfile, Flag, Profile, ValueCount

NAME_MAX = 60
QUESTION_MAX = 300
VALUE_MAX = 40


def clean(text: str, limit: int) -> str:
    """Cut to `limit`, drop control characters, and swap angle brackets for look-alikes."""
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    text = text.replace("<", "‹").replace(">", "›")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def describe(
    profile: Profile, flags: list[Flag], question: str | None = None, extra: str = ""
) -> str:
    """The `<data>` block: table facts, column facts, flags, and the question if there is one."""
    lines = [f"table: {profile.rows:,} rows, {profile.duplicate_rows:,} duplicate rows"]
    lines += [_column(c) for c in profile.columns]
    if flags:
        lines.append("flags:")
        lines += [_flag(f) for f in flags]
    if extra:
        lines.append(extra)
    block = "<data>\n" + "\n".join(lines) + "\n</data>"
    if question:
        block += f"\n<question>{clean(question, QUESTION_MAX)}</question>"
    return block


def _column(c: ColumnProfile) -> str:
    parts = [
        f"<col>{clean(c.name, NAME_MAX)}</col> {c.dtype}",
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


def _counts(items: list[ValueCount]) -> str:
    return ", ".join(f"<v>{clean(i.value, VALUE_MAX)}</v>×{i.count:,}" for i in items)


def _flag(f: Flag) -> str:
    where = f"<col>{clean(f.column, NAME_MAX)}</col>" if f.column else "(whole table)"
    return f"{f.id} {f.kind} {where}: {f.detail}"
