"""The careful manager: a rule that stands in for a person who reads each fix before saying yes.

It refuses a fix that touches more than 5% of the rows, or deletes rows that are not exact repeats,
and never restores an issue the AI set aside (plan, "Full run"). Lossless fixes never reach it: they
run by themselves, as in the app.
"""

from eda_agent.schemas import Decision, Pending


def careful(pending: list[Pending], rows: int) -> list[Decision]:
    """One decision for each waiting fix. `rows` is the number of rows of the messy table."""
    return [
        Decision(issue_id=p.issue_id, approved=_allowed(p, rows), source="you") for p in pending
    ]


def _allowed(p: Pending, rows: int) -> bool:
    if p.restore or p.operation.op == "drop_rows_where":
        return False
    return p.impact.count * 20 <= rows  # 5%, counted in whole rows, not a rounded percentage
