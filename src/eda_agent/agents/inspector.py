"""Inspector agent: ranks and explains rule-based data-quality flags, and adds what they miss.

Qwen decides. Code then checks (ADR-0013): a bad reply is retried with the error, an invented
column is dropped, and a flag Qwen forgot is added back, so a real problem never vanishes.
"""

from pathlib import Path

from eda_agent.agents.summary import describe
from eda_agent.config import Config
from eda_agent.llm import Sender, ask, load_prompt
from eda_agent.schemas import (
    DismissedIssue,
    Flag,
    InspectorReply,
    InspectorResult,
    Issue,
    Profile,
    RankedIssue,
)

SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


def inspect_profile(
    profile: Profile,
    flags: list[Flag],
    question: str | None,
    *,
    config: Config,
    log_path: Path,
    send: Sender | None = None,
) -> InspectorResult:
    reply = ask(
        load_prompt("inspector_v1"),
        describe(profile, flags, question),
        InspectorReply,
        config=config,
        log_path=log_path,
        check=lambda r: _check(r, {f.id for f in flags}),
        send=send,
    )
    return _tidy(reply, profile, flags)


def _check(reply: InspectorReply, flag_ids: set[str]) -> None:
    """Rules a reply must follow. A broken one is retried with this message."""
    kept = [i.flag_id for i in reply.issues if i.flag_id]
    dismissed = [d.flag_id for d in reply.dismissed]
    unknown = sorted({*kept, *dismissed} - flag_ids)
    if unknown:
        raise ValueError(
            f"flag_id {', '.join(unknown)} does not exist; use only {', '.join(sorted(flag_ids))}"
            " or '' for a problem you add"
        )
    both = sorted(set(kept) & set(dismissed))
    if both:
        raise ValueError(f"{', '.join(both)} is in both issues and dismissed; pick one")
    ranks = [SEVERITY_ORDER[i.severity] for i in reply.issues]
    for number, (before, after) in enumerate(zip(ranks, ranks[1:], strict=False), start=1):
        if after < before:
            first, second = reply.issues[number - 1], reply.issues[number]
            raise ValueError(
                f"issues must go HIGH, then MEDIUM, then LOW, but issue {number} "
                f"({first.severity}) comes before issue {number + 1} ({second.severity})"
            )


def _tidy(reply: InspectorReply, profile: Profile, flags: list[Flag]) -> InspectorResult:
    """Code has the last word: rule data wins, invented columns go, forgotten flags return."""
    by_id = {f.id: f for f in flags}
    names = {c.name for c in profile.columns}
    issues: list[Issue] = []
    for issue in reply.issues:
        if issue.flag_id:
            flag = by_id[issue.flag_id]
            issues.append(issue.model_copy(update={"kind": flag.kind, "column": flag.column}))
        elif issue.column in names or (issue.column == "" and issue.kind == "duplicate"):
            issues.append(issue)
    handled = {i.flag_id for i in issues} | {d.flag_id for d in reply.dismissed}
    for flag in flags:
        if flag.id not in handled:
            issues.append(
                Issue(
                    flag_id=flag.id,
                    kind=flag.kind,
                    column=flag.column,
                    severity="LOW",
                    explanation=flag.detail,
                )
            )
    ranked = [RankedIssue(id=f"I{n}", **i.model_dump()) for n, i in enumerate(issues, start=1)]
    dismissed: list[DismissedIssue] = list(reply.dismissed)
    meanings = [m for m in reply.column_meanings if m.column in names]
    return InspectorResult(issues=ranked, dismissed=dismissed, column_meanings=meanings)


def inspector(profile: Profile) -> list[Issue]:
    """Stub the graph still calls; T10 wires `inspect_profile` in and removes it."""
    return []
