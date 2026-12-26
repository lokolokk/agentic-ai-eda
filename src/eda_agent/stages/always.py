"""Always: the two fixes code makes whatever the AI said (ADR-0013). Plain code, no LLM.

A column the rules flagged for edge spaces ends with one trim, and one flagged for only-spaces
cells with one emptying. Code's own fixes have ids C1, C2, ... and run by themselves. What the AI
answered to those two kinds of flag is replaced, so nobody is asked about them.
"""

from eda_agent.schemas import CleaningPlan, Flag, InspectorResult, Operation

FIXES = {"whitespace": "trim_whitespace", "blank": "blank_to_missing"}  # flag kind -> its fix


def always_fix(
    plan: CleaningPlan, flags: list[Flag], inspected: InspectorResult
) -> tuple[CleaningPlan, InspectorResult]:
    """The plan with those fixes in it, and the Inspector's result without the flags code took
    over: they are no longer set aside."""
    wanted = [(FIXES[f.kind], f.column) for f in flags if f.kind in FIXES]
    taken = {f.id for f in flags if f.kind in FIXES}
    # The ids the AI answered those flags under: a kept flag is an issue, a set-aside one is not.
    answers = taken | {i.id for i in inspected.issues if i.flag_id in taken}
    kept = {i.id for i in inspected.issues}
    stays: dict[tuple[str, str], Operation] = {}  # the AI's trim that already runs by itself
    for o in plan.operations:
        if o.op == "trim_whitespace" and o.issue_id in kept:
            stays.setdefault((o.op, o.column), o)

    operations = []
    for o in plan.operations:
        key = (o.op, o.column)
        if key in wanted:
            if stays.get(key) is not o:  # code adds its own, or one trim already stays
                continue
        elif o.issue_id in answers:  # a wrong fix: it must not run against code's
            continue
        operations.append(o)
    missing = [key for key in wanted if key not in stays]
    operations += [_own(f"C{n}", name, column) for n, (name, column) in enumerate(missing, 1)]

    # An issue the Inspector added itself may repeat a flag: code fixes that one too.
    fixed = answers | {i.id for i in inspected.issues if (FIXES.get(i.kind), i.column) in wanted}
    skipped = [s for s in plan.skipped if s.issue_id not in fixed]
    dismissed = [d for d in inspected.dismissed if d.flag_id not in taken]
    return (
        CleaningPlan(operations=operations, skipped=skipped),
        inspected.model_copy(update={"dismissed": dismissed}),
    )


def _own(issue_id: str, name: str, column: str) -> Operation:
    return Operation(
        issue_id=issue_id,
        op=name,
        column=column,
        operator="",
        value="",
        method="",
        target_type="",
        mapping=[],
        reason="code always fixes this",
    )
