"""Trail: the lines under an answer that show how it was made, each with a Who-did-it tag.

Plain code on the run's own objects (the plan, the decisions, the cleaning log, insights.json):
no LLM, nothing saved, nothing sent to Qwen. A step that did not run has no line. Every text is
plain text: the template escapes it, so Qwen's words never become markup.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from eda_agent.approval import describe
from eda_agent.schemas import (
    CleaningLog,
    CleaningPlan,
    Decision,
    InspectorResult,
    Operation,
    SavedInsights,
    code_fix,
)
from eda_agent.stages.mask import HIDDEN
from eda_agent.stages.stations import TOOL_NAMES

AI = "AI decided"
YOU = "You decided"
CODE = "Code checked"


@dataclass
class TrailLine:
    tag: str
    text: str
    detail: list[str] = field(default_factory=list)
    note: str = ""  # said after the text, in grey

    @property
    def css(self) -> str:
        """The dot's class in the report's style."""
        return {AI: "ai", YOU: "you", CODE: "code"}[self.tag]


def _n(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def trail(
    *,
    question: str | None,
    inspected: InspectorResult | None,
    plan: CleaningPlan | None,
    decisions: Sequence[Decision],
    cleaning: CleaningLog | None,
    insights: SavedInsights | None,
) -> list[TrailLine]:
    lines = []
    if plan is not None:
        own = [op for op in plan.operations if code_fix(op.issue_id)]
        theirs = [op for op in plan.operations if not code_fix(op.issue_id)]
        lines.append(_plan_line(question, inspected, theirs))
        if own:
            if len(own) == 1:
                text = "Added 1 fix for spaces that runs by itself"
            else:
                text = f"Added {len(own)} fixes for spaces that run by themselves"
            lines.append(TrailLine(CODE, text, [describe(op) for op in own]))
        if (asked := _approve_line(plan, decisions)) is not None:
            lines.append(asked)
    if cleaning is not None:
        lines.append(_cell_line(cleaning, decisions))
    if insights is not None:
        lines.append(
            TrailLine(
                AI,
                f"Picked {_n(insights.charts, 'chart')}",
                [t.spec.title for t in insights.tables[: insights.charts]],
            )
        )
        lines.append(_claims_line(insights))
    return lines


def _plan_line(
    question: str | None, inspected: InspectorResult | None, operations: list[Operation]
) -> TrailLine:
    planned = f"{len(operations)} {'fix' if len(operations) == 1 else 'fixes'}"
    found = f"Found {_n(len(inspected.issues), 'issue')} and planned " if inspected else "Planned "
    text = found + planned + (" for your question" if question else "")
    return TrailLine(AI, text, [describe(op) for op in operations])


def _approve_line(plan: CleaningPlan, decisions: Sequence[Decision]) -> TrailLine | None:
    """Only the fixes a person was asked about: a lossless fix ran without asking (code decided)."""
    by_id = {op.issue_id: op for op in plan.operations}
    asked = [d for d in decisions if d.source != "auto" and d.issue_id in by_id]
    if not asked:
        return None
    yes = [d for d in asked if d.approved]
    if len(yes) == len(asked):
        text = f"Approved {len(yes)}" + (
            " with --yes" if all(d.source == "--yes" for d in yes) else ""
        )
    else:
        text = f"Approved {len(yes)} of {len(asked)}"
    detail = []
    for d in asked:
        what = describe(by_id[d.issue_id])
        if d.approved:
            detail.append(f"{what}: approved" + (f" ({d.note})" if d.note else ""))
        else:
            detail.append(f"{what}: not approved" + (f" ({d.note})" if d.note else ""))
    return TrailLine(YOU, text, detail)


def _cell_line(log: CleaningLog, decisions: Sequence[Decision]) -> TrailLine:
    ops = log.operations
    undone = [o for o in ops if o.status == "undone"]
    more = [o for o in ops if o.status == "applied" and o.more_than_planned]
    done = len(ops) - len(undone)
    text = f"{done} of {len(ops)} {'fix' if len(ops) == 1 else 'fixes'} applied"
    if not undone and not more:
        text += ", as planned"
    if undone:
        text += f", {len(undone)} undone"
    if more:
        text += f", {len(more)} more than planned"
    text += f" ({log.rows_before:,} → {log.rows_after:,} rows)"
    detail = []
    for o in ops:
        if o.status == "undone":
            detail.append(f"{o.description}: undone, {o.check.problem}")
        else:
            detail.append(
                f"{o.description}: planned {o.planned} {o.unit}, changed {o.actual} {o.unit}"
            )
    # "3 of 3 applied" after "Approved 2" needs saying where the third came from.
    alone = sum(d.source == "auto" for d in decisions)
    note = ""
    if alone:
        note = f"{alone} ran without asking: {'it loses' if alone == 1 else 'they lose'} nothing"
    return TrailLine(CODE, text, detail, note)


def _claims_line(insights: SavedInsights) -> TrailLine:
    kept = [c for c in insights.claims if c.kept]
    lost = [c for c in insights.claims if not c.kept]
    hidden = sum(c.found == HIDDEN for c in lost)
    text = f"{_n(len(kept), 'claim')} ✓, {len(lost)} dropped"
    if hidden:
        text += f" ({hidden} hidden from the AI)"
    detail = [f"dropped: {c.claim.text} (Code found: {c.found})" for c in lost]
    return TrailLine(CODE, text, detail)


def chat_trail(tool: str, insights: SavedInsights | None) -> list[TrailLine]:
    """The tagged lines under a chat answer: the router's pick (AI), then the claims check (code)
    for a Chart or SQL answer."""
    lines = [TrailLine(AI, f"Router picked {TOOL_NAMES.get(tool, tool)}")]
    if insights is not None and tool in ("chart", "sql"):
        lines.append(_claims_line(insights))
    return lines
