"""Planner agent: proposes cleaning operations from a whitelist, as validated JSON.

Qwen picks the operations and fills their parameters. Code checks every one against the real
columns and types, and a failed check is retried with the error (ADR-0003). Code, not Qwen,
decides later which operations need approval.
"""

import math
import re
from datetime import datetime
from pathlib import Path

from eda_agent.agents.summary import (
    NOTE_MAX,
    all_shown_values,
    clean,
    describe,
    shown_names,
    shown_values,
)
from eda_agent.config import Config
from eda_agent.llm import Sender, ask, load_prompt
from eda_agent.schemas import (
    CONDITION_OPERATIONS,
    CleaningPlan,
    ColumnProfile,
    Flag,
    InspectorResult,
    Issue,
    MergePair,
    Operation,
    PlannerReply,
    Profile,
)
from eda_agent.stages.impact import castable
from eda_agent.stages.profile import NUMBER_TYPES

DECIMAL_TYPES = {"FLOAT", "DOUBLE"}

ORDERING = ("<", "<=", ">", ">=")


def plan_operations(
    profile: Profile,
    flags: list[Flag],
    inspected: InspectorResult,
    question: str | None,
    *,
    config: Config,
    log_path: Path,
    send: Sender | None = None,
) -> CleaningPlan:
    names = shown_names(profile)
    raw = {shown: name for name, shown in names.items()}
    by_id = {f.id: f for f in flags}
    expected = {i.id: i.column for i in inspected.issues}
    expected |= {d.flag_id: by_id[d.flag_id].column for d in inspected.dismissed}
    reply = ask(
        load_prompt("planner_v2"),
        describe(profile, [], question, notes=_notes(inspected, flags, names)),
        PlannerReply,
        config=config,
        log_path=log_path,
        check=lambda r: _check(r, expected, profile, raw),
        send=send,
    )
    return _tidy(reply, profile, raw)


def _notes(inspected: InspectorResult, flags: list[Flag], names: dict[str, str]) -> list[str]:
    """The Inspector's findings as lines. Qwen's sentences are cleaned: they may echo the file."""
    notes = ["issues:"]
    for issue in inspected.issues:
        notes.append(
            f"{issue.id} {issue.severity} {_what(issue, names)}: {_say(issue.explanation)}"
        )
    if inspected.dismissed:
        notes.append("dismissed flags (plan what would fix them if restored):")
        by_id = {f.id: f for f in flags}
        for d in inspected.dismissed:
            flag = by_id[d.flag_id]
            where = f"<col>{names[flag.column]}</col>" if flag.column else "(whole table)"
            notes.append(f"{d.flag_id} {flag.kind} {where}: {_say(d.reason)}")
    notes += [
        f"meaning of <col>{names[m.column]}</col>: {_say(m.meaning)}"
        for m in inspected.column_meanings
        if m.column in names
    ]
    return notes


def _say(sentence: str) -> str:
    return clean(sentence, NOTE_MAX)


def _what(issue: Issue, names: dict[str, str]) -> str:
    where = f"<col>{names[issue.column]}</col>" if issue.column else "(whole table)"
    return f"{issue.kind} {where}"


def _check(
    reply: PlannerReply, expected: dict[str, str], profile: Profile, raw: dict[str, str]
) -> None:
    ids = list(expected)
    problems: list[str] = []
    given = [o.issue_id for o in reply.operations] + [s.issue_id for s in reply.skipped]
    for unknown in sorted(set(given) - set(ids)):
        problems.append(f"{unknown} is not an issue or dismissed flag; use only {', '.join(ids)}")
    for issue_id in ids:
        times = given.count(issue_id)
        if times == 0:
            problems.append(f"{issue_id} has no answer: give it one operation or skip it")
        elif times > 1:
            problems.append(f"{issue_id} appears {times} times: one operation or skip per id")
    columns = {c.name: c for c in profile.columns}
    for operation in reply.operations:
        problems += _operation_problems(operation, columns, raw, expected)
    if problems:
        raise ValueError("\n".join(f"- {p}" for p in problems))


def _operation_problems(
    op: Operation,
    columns: dict[str, ColumnProfile],
    raw: dict[str, str],
    expected: dict[str, str],
) -> list[str]:
    name = raw.get(op.column) if op.column else ""
    if name is None:
        return [f"{op.issue_id}: column {op.column} does not exist"]
    found: list[str] = []
    want = expected.get(op.issue_id)
    if want is not None and want != name:
        shown = {v: k for k, v in raw.items()}.get(want, want)
        found.append(
            f"{op.issue_id} {op.op} must act on {shown or 'the whole table'}, "
            f"not {op.column or 'the whole table'}"
        )
    if not op.column:
        return found
    column = columns[name]
    number = column.dtype in NUMBER_TYPES
    text = column.dtype == "VARCHAR"
    when = column.dtype == "DATE" or column.dtype.startswith("TIMESTAMP")
    start = f"{op.issue_id} {op.op} on {op.column}"
    if op.op in ("trim_whitespace", "blank_to_missing", "merge_categories") and not text:
        found.append(f"{start} needs a text column")
    if op.op == "cap_outliers" and not number:
        found.append(f"{start} needs a number column")
    if op.op == "fill_missing":
        if op.method in ("median", "mean") and not number:
            found.append(f"{op.issue_id} fill_missing with {op.method} needs a number column")
        if op.method == "fixed":
            found += _value_problems(op, column)
    if op.op in CONDITION_OPERATIONS:
        if op.operator in ORDERING and not (number or when):
            found.append(f"{op.issue_id} {op.op} with {op.operator} needs a number or date column")
        elif op.operator not in ("is_missing", ""):
            found += _value_problems(op, column, whole=False)
    if op.op == "parse_type" and not text and op.target_type != "text":
        found.append(f"{start} to {op.target_type}: only text columns can be converted")
    if op.op == "parse_type" and text and op.target_type == "text":
        found.append(f"{start}: the column is already text")
    if op.op == "merge_categories":
        usable, shown = shown_values(column), all_shown_values(column)
        olds = [pair.old for pair in op.mapping]
        for twice in sorted({o for o in olds if olds.count(o) > 1}):
            found.append(f"{op.issue_id} {twice} is listed twice; list each old value once")
        for pair in op.mapping:
            if pair.new in olds and pair.new != pair.old:
                found.append(
                    f"{op.issue_id} {pair.old} -> {pair.new} makes a chain: {pair.new} is also "
                    "merged away. Merge each value straight into its final value"
                )
            if pair.old not in shown:
                found.append(
                    f"{op.issue_id} {pair.old} is not a value of {op.column}; "
                    "use one of the listed values"
                )
            for value in (pair.old, pair.new):
                if value in shown and value not in usable:
                    found.append(_cut_value(op, value))
    return found


def _value_problems(op: Operation, column: ColumnProfile, *, whole: bool = True) -> list[str]:
    """Is `op.value` right for the column? `whole`: an integer column needs a whole number."""
    if column.dtype in NUMBER_TYPES:
        if not _is_number(op.value):
            return [f"{op.issue_id} value {op.value} is not a number"]
        if whole and column.dtype not in DECIMAL_TYPES and not re.fullmatch(r"-?\d+", op.value):
            return [f"{op.issue_id} value {op.value} must be a whole number for {op.column}"]
    elif column.dtype == "VARCHAR":
        if op.value in all_shown_values(column) and op.value not in shown_values(column):
            return [_cut_value(op, op.value)]
    elif column.dtype == "DATE" or column.dtype.startswith("TIMESTAMP"):
        if not _is_date(op.value, column.dtype):
            return [f"{op.issue_id} value {op.value} is not a date like 2010-12-01"]
    else:
        return [
            f"{op.issue_id} {op.op} on {op.column}: values only work on a number, "
            "text or date column"
        ]
    return []


def _cut_value(op: Operation, value: str) -> str:
    return (
        f"{op.issue_id} {value} is shortened or ambiguous in the summary and cannot be used; "
        "pick another value"
    )


def _is_date(value: str, dtype: str) -> bool:
    """A date both Python and DuckDB read. Python alone also takes 20101201 or an hour with no
    minutes, and DuckDB would then stop the run at the count, with the same saved reply again."""
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return castable(value, dtype)


def _is_number(value: str) -> bool:
    try:
        return math.isfinite(float(value))
    except ValueError:
        return False


def _tidy(reply: PlannerReply, profile: Profile, raw: dict[str, str]) -> CleaningPlan:
    """Swap the names and values Qwen was shown back for the file's own."""
    columns = {c.name: c for c in profile.columns}
    operations = []
    for op in reply.operations:
        if not op.column:
            operations.append(op)
            continue
        name = raw[op.column]
        known = shown_values(columns[name])
        mapping = [
            MergePair(old=known.get(p.old, p.old), new=known.get(p.new, p.new)) for p in op.mapping
        ]
        value = known.get(op.value, op.value) if columns[name].dtype == "VARCHAR" else op.value
        operations.append(
            op.model_copy(update={"column": name, "mapping": mapping, "value": value})
        )
    return CleaningPlan(operations=operations, skipped=list(reply.skipped))
