"""Planner agent: proposes cleaning operations from a whitelist, as validated JSON.

Qwen picks the operations and fills their parameters. Code checks every one against the real
columns and types, and a failed check is retried with the error (ADR-0003). Code, not Qwen,
decides later which operations need approval.
"""

import re
from pathlib import Path

from eda_agent.agents.summary import NOTE_MAX, clean, describe, shown_names, shown_values
from eda_agent.config import Config
from eda_agent.llm import Sender, ask, load_prompt
from eda_agent.schemas import (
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
from eda_agent.stages.profile import NUMBER_TYPES

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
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
    ids = [i.id for i in inspected.issues] + [d.flag_id for d in inspected.dismissed]
    reply = ask(
        load_prompt("planner_v1"),
        describe(profile, [], question, notes=_notes(inspected, flags, names)),
        PlannerReply,
        config=config,
        log_path=log_path,
        check=lambda r: _check(r, ids, profile, raw),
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


def _check(reply: PlannerReply, ids: list[str], profile: Profile, raw: dict[str, str]) -> None:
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
        problems += _operation_problems(operation, columns, raw)
    if problems:
        raise ValueError("\n".join(f"- {p}" for p in problems))


def _operation_problems(
    op: Operation, columns: dict[str, ColumnProfile], raw: dict[str, str]
) -> list[str]:
    if not op.column:
        return []
    name = raw.get(op.column)
    if name is None:
        return [f"{op.issue_id}: column {op.column} does not exist"]
    column = columns[name]
    number = column.dtype in NUMBER_TYPES
    text = column.dtype == "VARCHAR"
    when = column.dtype == "DATE" or column.dtype.startswith("TIMESTAMP")
    start = f"{op.issue_id} {op.op} on {op.column}"
    found: list[str] = []
    if op.op in ("trim_whitespace", "blank_to_missing", "merge_categories") and not text:
        found.append(f"{start} needs a text column")
    if op.op == "cap_outliers" and not number:
        found.append(f"{start} needs a number column")
    if op.op == "fill_missing":
        if op.method in ("median", "mean") and not number:
            found.append(f"{op.issue_id} fill_missing with {op.method} needs a number column")
        if op.method == "fixed" and number and not _is_number(op.value):
            found.append(f"{op.issue_id} value {op.value} is not a number")
    if op.op == "drop_rows_where":
        if op.operator in ORDERING and not (number or when):
            found.append(
                f"{op.issue_id} drop_rows_where with {op.operator} needs a number or date column"
            )
        elif op.operator not in ("is_missing", "") and number and not _is_number(op.value):
            found.append(f"{op.issue_id} value {op.value} is not a number")
        elif op.operator not in ("is_missing", "") and when and not ISO_DATE.match(op.value):
            found.append(f"{op.issue_id} value {op.value} is not a date like 2010-12-01")
    if op.op == "parse_type" and not text and op.target_type != "text":
        found.append(f"{start} to {op.target_type}: only text columns can be converted")
    if op.op == "merge_categories":
        known = shown_values(column)
        found += [
            f"{op.issue_id} {pair.old} is not a value of {op.column}; use one of the listed values"
            for pair in op.mapping
            if pair.old not in known
        ]
    return found


def _is_number(value: str) -> bool:
    try:
        float(value)
    except ValueError:
        return False
    return True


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
        mapping = [MergePair(old=known.get(p.old, p.old), new=p.new) for p in op.mapping]
        operations.append(op.model_copy(update={"column": name, "mapping": mapping}))
    return CleaningPlan(operations=operations, skipped=list(reply.skipped))


def planner(issues: list[Issue]) -> CleaningPlan:
    """Stub the graph still calls; T10 wires `plan_operations` in and removes it."""
    return CleaningPlan()
