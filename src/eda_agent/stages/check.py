"""Check: code recomputes what a claim says, from the table it cites. No LLM (ADR-0007).

A claim names a table and a row. Code finds the row, computes the number the claim's kind needs,
and checks the claim's `value` and every number in its sentence against it.

Which kinds each table allows:
- total: any row of any table (a histogram bin, Others, (missing) and Total included).
- share: the row's percent of the Total row. Needs a Total row (bar or table with sum or count),
  and not for the Total row itself or a zero total.
- top: the row is a group with the biggest value. Ties for first all count as first. A line ranks
  its time steps by value, never by time. Not for a histogram, Others, (missing) or Total.

The numbers in the sentence (plan rule 6). Each must match a number code found, at the digits the
sentence shows ("65%" passes for 64.7; "4,909" for 4909; "66%" fails):
- a number with a % or "percent" after it must match the share;
- another number must match the row's value. The table's Total is accepted only as what the row
  is out of ("110 of 160", "of all 160"), never as the row's own number;
- a number followed by "million", "k" and the like fails: the tables hold plain numbers;
- "#2", "2nd" must be the row's real rank;
- numbers inside the filter value or a column name ("Q1 sales") are not checked, and neither are
  numbers inside the group label ("2011", "85123A") the first time it appears in the sentence;
- anything else fails and the claim is dropped.
"""

import math
import re
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from eda_agent.schemas import CheckedClaim, Claim, TotalsRow, TotalsTable
from eda_agent.shared import VALUE_MAX, Unfixed, clean

NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
PERCENT = re.compile(r"\s?(?:%|percent\b)")
ORDINAL = re.compile(r"(?:st|nd|rd|th)\b")
MAGNITUDE = re.compile(r"(?:[kKmMbB]|bn)\b|\s?(?i:thousand|million|billion|trillion)\b")
OUT_OF = re.compile(r"\bof\s+(?:all\s+|the\s+)?$", re.IGNORECASE)
WRITTEN = re.compile(r"[+-]?\s*\d+(?:,\d{3})*(?:\.\d+)?\s*%?|[+-]?\s*\.\d+\s*%?")
ROW_ORDER = ("group", "bin", "others", "missing", "total")  # a group named "Total" beats the row


def _round(actual: int | float, places: int) -> Decimal:
    """Round half up on the number as printed (repr), so 2.125 gives 2.13 at 2 places."""
    exact = Decimal(actual) if isinstance(actual, int) else Decimal(repr(actual))
    with localcontext() as context:
        context.prec = 400  # the default 28 digits cannot hold a very large total
        return exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def show(value: int | float | None) -> str:
    """How a number is written for Qwen and in `found`: whole numbers as they are, others to 2
    places, rounded half up. The same rounding as `shown_matches`, so a copied number matches."""
    if value is None:
        return "none"
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return str(value) if isinstance(value, int) else f"{_round(value, 2):f}"


def shown_matches(written: str, actual: int | float, *, signed: bool = False) -> bool:
    """Does `actual`, rounded half up to the decimals `written` shows, equal `written`?

    Signs are ignored unless `signed`, so "80" matches -80 in a sentence ("returned 80") but not
    in a claim's `value`.
    """
    if isinstance(actual, float) and not math.isfinite(actual):
        return False
    text = written.replace(",", "").replace("%", "").strip()
    negative = text.startswith("-")
    text = text.lstrip("+-").strip()
    try:
        shown = Decimal(text)
    except InvalidOperation:
        return False
    places = len(text.split(".")[1]) if "." in text else 0
    rounded = _round(abs(actual), places)
    if signed and rounded != 0 and negative != (actual < 0):
        return False
    return rounded == shown


def check_claim(claim: Claim, table: TotalsTable, unfixed: Sequence[Unfixed] = ()) -> CheckedClaim:
    """Kept, or dropped with what code found. `unfixed` adds ⚠ notes (plan rule 9)."""
    problem, facts = _check(claim, table)
    return CheckedClaim(
        claim=claim,
        kept=not problem,
        found=problem or facts,
        notes=_notes(table, unfixed),
    )


def _notes(table: TotalsTable, unfixed: Sequence[Unfixed]) -> list[str]:
    spec = table.spec
    used = {spec.by, spec.measure, spec.times, spec.filter_column} - {""}
    notes: list[str] = []
    for fix in unfixed:
        note = f"⚠ the fix for {fix.column} was {fix.status}"
        if fix.column in used and note not in notes:
            notes.append(note)
    return notes


def find_row(table: TotalsTable, group: str) -> TotalsRow | None:
    matches = [r for r in table.rows if group in (r.label, clean(r.label, VALUE_MAX))]
    matches.sort(key=lambda r: ROW_ORDER.index(r.kind))
    return matches[0] if matches else None


def _rank(row: TotalsRow, table: TotalsTable) -> int | None:
    """1 + the groups with a bigger value. Only groups rank, and a histogram has no ranks."""
    if row.kind != "group" or table.spec.type == "histogram" or row.value is None:
        return None
    return 1 + sum(
        1 for r in table.rows if r.kind == "group" and r.value is not None and r.value > row.value
    )


def _check(claim: Claim, table: TotalsTable) -> tuple[str, str]:
    """(problem, facts): the problem is "" when the claim holds."""
    kind, spec = claim.kind, table.spec
    row = find_row(table, claim.group)
    if row is None:
        return f"{claim.group!r} is not a row of the table", ""
    if row.value is None:
        return f"{row.label}: the table has no value for it", ""
    total = next((r for r in table.rows if r.kind == "total"), None)
    share = None
    if total is not None and total.value and row.kind != "total":
        share = 100 * row.value / total.value
    rank = _rank(row, table)
    facts = f"{row.label}: {show(row.value)}"
    if share is not None:
        facts += f", {show(share)}% of the total {show(total.value)}"
    if rank is not None:
        facts += f", rank {rank}"

    if spec.type == "histogram" and kind != "total":
        return f"a histogram table allows total claims only, not {kind}. Found {facts}", ""
    if kind == "share":
        if total is None:
            return f"this table has no Total row, so no share. Found {facts}", ""
        if share is None:
            return f"no share for {row.label}: the Total is 0 or the row is the Total", ""
        expected: int | float = share
    else:
        expected = row.value
    if kind == "top":
        if rank is None:
            return f"{row.label} is not a ranked group of the table. Found {facts}", ""
        if rank != 1:
            best = max(
                (r for r in table.rows if r.kind == "group" and r.value is not None),
                key=lambda r: r.value,
            )
            return f"{row.label} is not first: {best.label} is. Found {facts}", ""

    if not WRITTEN.fullmatch(claim.value.strip()):
        return f"value {claim.value!r} is not a number. Found {facts}", ""
    if not shown_matches(claim.value, expected, signed=True):
        return f"value {claim.value} does not match: found {show(expected)}. Found {facts}", ""
    problem = _text_problem(claim, table, row, total, share, rank)
    return (f"{problem}. Found {facts}", "") if problem else ("", facts)


def _text_problem(
    claim: Claim,
    table: TotalsTable,
    row: TotalsRow,
    total: TotalsRow | None,
    share: float | None,
    rank: int | None,
) -> str:
    text, spec = claim.text, table.spec
    labels = {claim.group, row.label, clean(row.label, VALUE_MAX)}
    protected = {spec.filter_column, spec.value, spec.by, spec.measure, spec.times}
    protected |= {table.measure_name}
    spans = [m.span() for part in protected if part for m in re.finditer(re.escape(part), text)]
    # A label is exempt once, where it names the row: "Store 999 sold 999 units" checks the second.
    named = [re.search(re.escape(label), text) for label in labels if label]
    spans += [m.span() for m in named if m]
    for number in NUMBER.finditer(text):
        start, end = number.span()
        if any(a <= start and end <= b for a, b in spans):
            continue
        word = number.group()
        if scale := MAGNITUDE.match(text, end):
            return f"{scale.group().strip()!r} in the text multiplies {word}; write the full number"
        if text[start - 1 : start] == "#" or ORDINAL.match(text, end):
            if rank is None or not shown_matches(word, rank) or "." in word:
                return f"rank {word} in the text is not the real rank ({rank})"
        elif PERCENT.match(text, end):
            if share is None or not shown_matches(word, share):
                return f"{word}% in the text does not match the share ({show(share)})"
        elif not shown_matches(word, row.value):
            if total is not None and total.value is not None and shown_matches(word, total.value):
                if OUT_OF.search(text[:start]):
                    continue
                return f"the number {word} is the Total, not the number for {row.label}"
            other = next(
                (r for r in table.rows if r.value is not None and shown_matches(word, r.value)),
                None,
            )
            if other is not None:
                return (
                    f"the number {word} is from another row ({other.label}); "
                    "a claim may only use its own row or the Total"
                )
            return f"the number {word} in the text matches nothing code found"
    return ""
