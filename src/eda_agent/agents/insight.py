"""Insight agent: reads the tables code computed, asks for more, writes claims; code checks them.

Qwen never computes a number (ADR-0007, ADR-0015). It reads the chart tables, may ask for up to 3
extra `table` specs (the first calls), then writes claims in one last call. Code computes the extra
tables, recomputes every claim from the table it cites, and keeps the claims that pass.
The number of Qwen calls is capped by `Config.insight_calls`: N calls are N-1 asks, then the write.
"""

from pathlib import Path

from eda_agent.agents.summary import (
    VALUE_MAX,
    Unfixed,
    clean,
    describe,
    shown_names,
    shown_profile,
    with_raw_names,
)
from eda_agent.config import Config
from eda_agent.llm import Sender, ask, load_prompt
from eda_agent.schemas import (
    AskReply,
    CheckedClaim,
    Claim,
    InsightResult,
    Profile,
    TotalsTable,
    WriteReply,
)
from eda_agent.stages.check import check_claim, find_row, show
from eda_agent.stages.mask import HIDDEN, mask_profile, mask_table
from eda_agent.stages.tables import check_spec, totals

MAX_EXTRA = 3  # extra tables in all, over every ask
MAX_CLAIMS = 10  # more than this in one reply is noise; the report keeps 5 findings
KEEP_FINDINGS = 5


def write_insights(
    cleaned_profile: Profile,
    question: str | None,
    notes: list[str],
    chart_tables: list[TotalsTable],
    parquet_path: Path,
    *,
    config: Config,
    log_path: Path,
    send: Sender | None = None,
    unfixed: tuple[Unfixed, ...] | list[Unfixed] = (),
) -> InsightResult:
    """`notes` come from `cleaning_notes`; `unfixed` from `unfixed()`. Tables are T1, T2, ..."""
    raw = {shown: name for name, shown in shown_names(cleaned_profile).items()}
    named = shown_profile(cleaned_profile)
    tables = list(chart_tables)

    def read(prompt: str, reply, check):
        data = describe(
            mask_profile(cleaned_profile),
            [],
            question,
            notes=notes + _table_lines(tables, cleaned_profile, len(chart_tables)),
        )
        return ask(
            load_prompt(prompt), data, reply, config=config, log_path=log_path, check=check,
            send=send,
        )  # fmt: skip

    for _ in range(config.insight_calls - 1):
        left = MAX_EXTRA - (len(tables) - len(chart_tables))
        if left <= 0:
            break
        wanted = read(
            "insight_ask_v1",
            AskReply,
            lambda r, left=left: _check_ask(r, named, left),
        )
        if not wanted.tables:
            break
        for spec in wanted.tables:
            tables.append(totals(parquet_path, with_raw_names(spec, raw, cleaned_profile)))

    ids = [f"T{n}" for n in range(1, len(tables) + 1)]
    reply = read("insight_write_v1", WriteReply, lambda r: _check_write(r, ids, bool(question)))
    checked = _check_claims(reply, tables, ids, bool(question), unfixed)
    return InsightResult(
        tables=tables, checked=checked, cannot_answer=reply.cannot_answer if question else ""
    )


def _check_ask(reply: AskReply, named: Profile, left: int) -> None:
    if len(reply.tables) > left:
        raise ValueError(
            f"ask for at most {left} more tables ({MAX_EXTRA} in all), not {len(reply.tables)}"
        )
    problems = []
    for number, spec in enumerate(reply.tables, start=1):
        if spec.type != "table":
            problems.append(f"table {number}: type must be table, not {spec.type}")
        elif problem := check_spec(spec, named):
            problems.append(f"table {number}: {problem}")
    if problems:
        raise ValueError("\n".join(f"- {p}" for p in problems))


def _check_write(reply: WriteReply, ids: list[str], has_question: bool) -> None:
    problems = []
    if len(reply.claims) > MAX_CLAIMS:
        problems.append(f"write at most {MAX_CLAIMS} claims, not {len(reply.claims)}")
    for number, claim in enumerate(reply.claims, start=1):
        if claim.table not in ids:
            problems.append(
                f"claim {number}: table {claim.table} does not exist; use only {', '.join(ids)}"
            )
    if has_question:
        answers = sum(1 for c in reply.claims if c.answer)
        if answers > 1:
            problems.append("only one claim may have answer true")
        if answers and reply.cannot_answer:
            problems.append("give an answer claim or a cannot_answer reason, not both")
        if not answers and not reply.cannot_answer:
            problems.append(
                "there is a question: give one claim with answer true, or say why in cannot_answer"
            )
    if problems:
        raise ValueError("\n".join(f"- {p}" for p in problems))


def _check_claims(
    reply: WriteReply,
    tables: list[TotalsTable],
    ids: list[str],
    has_question: bool,
    unfixed: tuple[Unfixed, ...] | list[Unfixed],
) -> list[CheckedClaim]:
    """Code checks every claim. Dropped ones all stay; kept findings stop at KEEP_FINDINGS."""
    result: list[CheckedClaim] = []
    findings = 0
    for claim in reply.claims:
        if not has_question and claim.answer:
            claim = claim.model_copy(update={"answer": False})  # nothing to answer
        checked = _check_visible(claim, tables[ids.index(claim.table)], unfixed)
        if checked.kept and not claim.answer:
            findings += 1
            if findings > KEEP_FINDINGS:
                continue
        result.append(checked)
    return result


def _check_visible(
    claim: Claim, table: TotalsTable, unfixed: tuple[Unfixed, ...] | list[Unfixed]
) -> CheckedClaim:
    """A claim must be about a row Qwen was shown, and must also hold in the full table: a hidden
    group may be bigger than the one it calls the top."""
    masked = mask_table(table)
    if find_row(table, claim.group) is not None and find_row(masked, claim.group) is None:
        return CheckedClaim(claim=claim, kept=False, found=HIDDEN)
    checked = check_claim(claim, masked, unfixed)
    return check_claim(claim, table, unfixed) if checked.kept else checked


def _table_lines(tables: list[TotalsTable], profile: Profile, charts: int) -> list[str]:
    """The tables as text for Qwen. Names and labels from the file are cleaned and marked."""
    names = shown_names(profile)

    def col(name: str) -> str:
        return f"<col>{names.get(name, clean(name, 60))}</col>"

    lines: list[str] = []
    for number, table in enumerate(tables, start=1):
        spec = table.spec
        what = col(spec.measure) if spec.measure else "rows"
        if spec.times:
            what += f" × {col(spec.times)}"
        how = (
            "count of rows"
            if spec.type != "histogram" and spec.total == "count"
            else (f"{spec.total} of {what}" if spec.type != "histogram" else f"rows by {what}")
        )
        if spec.type != "histogram":
            step = f"{spec.time_step} of " if spec.time_step else ""
            how += f" by {step}{col(spec.by)}"
            if spec.type != "line":
                how += f", top {spec.top}"
        if spec.filter_column:
            value = f"<v>{clean(spec.value, VALUE_MAX)}</v>"
            how += f", only where {col(spec.filter_column)} {spec.operator} {value}"
        source = "chart" if number <= charts else "extra table"
        lines.append(f"T{number} ({source}, {spec.type}): {how}")
        if spec.type == "histogram":
            lines.append("  (hidden from you)")
            continue
        masked = mask_table(table)
        total = next((r for r in masked.rows if r.kind == "total"), None)
        if not table.rows:
            lines.append("  (no rows)")
        for row in masked.rows:
            label = (
                f"<v>{clean(row.label, VALUE_MAX)}</v>"
                if row.kind in ("group", "bin")
                else row.label
            )
            text = f"  {label} = {show(row.value)}"
            if total is not None and total.value and row.kind != "total" and row.value is not None:
                text += f" ({show(100 * row.value / total.value)}% of total)"
            lines.append(text)
        if hidden := len(table.rows) - len(masked.rows):
            lines.append(f"  ({hidden} row{'s' if hidden != 1 else ''} hidden: small groups)")
    return lines
