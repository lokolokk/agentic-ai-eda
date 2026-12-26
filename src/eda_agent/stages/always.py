"""Always: the two fixes code makes whatever the AI said (ADR-0013). Plain code, no LLM.

A column the rules flagged for edge spaces ends with one trim, and one flagged for only-spaces
cells with one emptying. Code's own fixes have ids C1, C2, ... and run by themselves. What the AI
answered to those two kinds of flag is replaced, so nobody is asked about them. One exception: a
merge under a kept issue that fixes more than spaces stays, and waits for a yes as any merge does,
without the pairs that would give only-spaces cells a word.
"""

from eda_agent.schemas import (
    CleaningPlan,
    Flag,
    InspectorResult,
    MergePair,
    Operation,
    SkippedIssue,
)

FIXES = {"whitespace": "trim_whitespace", "blank": "blank_to_missing"}  # flag kind -> its fix
TRIMMED = " \t\n\f\r"  # what the trim removes: DuckDB's \s, not all that Python calls a space
TAKEN_OVER = "code fixes the spaces itself; no other fix was proposed"


def always_fix(
    plan: CleaningPlan, flags: list[Flag], inspected: InspectorResult
) -> tuple[CleaningPlan, InspectorResult]:
    """The plan with those fixes in it, and the Inspector's result without the flags code took
    over: they are no longer set aside."""
    wanted = [(FIXES[f.kind], f.column) for f in flags if f.kind in FIXES]
    taken = {f.id for f in flags if f.kind in FIXES}
    # The ids the AI answered those flags under: a set-aside flag's own, or an issue's. The
    # Inspector may also add an issue that repeats a flag, and its fix is replaced too.
    answers = taken | {i.id for i in inspected.issues if (FIXES.get(i.kind), i.column) in wanted}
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
        elif o.issue_id in answers:
            # A wrong fix must not run against code's. A merge runs before code empties, so it
            # may not give only-spaces cells a word.
            pairs = [p for p in o.mapping if p.old.strip(TRIMMED)]
            if o.issue_id not in kept or not _more_than_trim(pairs):
                continue
            o = o.model_copy(update={"mapping": pairs})
        operations.append(o)
    missing = [key for key in wanted if key not in stays]
    operations += [_own(f"C{n}", name, column) for n, (name, column) in enumerate(missing, 1)]

    skipped = [s for s in plan.skipped if s.issue_id not in answers]
    # An issue about something else, answered with a fix that code does itself, is left with none.
    left = {o.issue_id for o in plan.operations} - {o.issue_id for o in operations}
    skipped += [
        SkippedIssue(issue_id=i.id, reason=TAKEN_OVER)
        for i in inspected.issues
        if i.id in left and i.id not in answers
    ]
    dismissed = [d for d in inspected.dismissed if d.flag_id not in taken]
    return (
        CleaningPlan(operations=operations, skipped=skipped),
        inspected.model_copy(update={"dismissed": dismissed}),
    )


def _more_than_trim(pairs: list[MergePair]) -> bool:
    """True if a pair still differs once both sides are trimmed. Only a merge has pairs."""
    return any(p.old.strip(TRIMMED) != p.new.strip(TRIMMED) for p in pairs)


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
