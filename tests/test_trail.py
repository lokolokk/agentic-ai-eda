"""Trail: the 5 lines under an answer, each with a Who-did-it tag, built by code from the run's
own objects (plan, decisions, cleaning log, insights). Counts are made by hand here."""

from eda_agent.schemas import (
    CellCheck,
    ChartSpec,
    CheckedClaim,
    Claim,
    CleanedOperation,
    CleaningLog,
    CleaningPlan,
    Decision,
    InspectorResult,
    Operation,
    RankedIssue,
    SavedInsights,
    TotalsRow,
    TotalsTable,
)
from eda_agent.stages.mask import HIDDEN
from eda_agent.stages.trail import AI, CODE, YOU, TrailLine, trail


def spec() -> ChartSpec:
    return ChartSpec.model_validate(
        {
            "type": "bar", "by": "Country", "time_step": "", "measure": "Quantity", "times": "",
            "total": "sum", "top": 10, "filter_column": "", "operator": "", "value": "",
            "log_scale": False, "title": "Units sold by Country",
        }
    )  # fmt: skip


def op(issue_id: str, kind: str = "drop_duplicates", column: str = "", **fields: str) -> Operation:
    base = dict(
        issue_id=issue_id, op=kind, column=column, operator="", value="", method="",
        target_type="", mapping=[], reason="r",
    )  # fmt: skip
    return Operation.model_validate({**base, **fields})


DUPES = op("I1")
TRIM = op("I2", "trim_whitespace", "Description")
NEG = op("F4", "drop_rows_where", "Quantity", operator="<", value="0")
PLAN = CleaningPlan(operations=[DUPES, TRIM, NEG])
ASKED = [
    Decision(issue_id="I1", approved=True, source="you"),
    Decision(issue_id="I2", approved=True, source="auto"),
    Decision(issue_id="F4", approved=False, note="returns are real", source="you"),
]


def issue(i: str) -> RankedIssue:
    return RankedIssue(
        id=i, flag_id="", kind="duplicate", column="", severity="HIGH", explanation="why"
    )


INSPECTED = InspectorResult(
    issues=[issue("I1"), issue("I2"), issue("I3")], dismissed=[], column_meanings=[]
)


def applied(issue_id: str, description: str, planned: int, actual: int, **fields: object):
    return CleanedOperation.model_validate(
        {
            "issue_id": issue_id, "description": description, "unit": "rows",
            "planned": planned, "actual": actual, "check": CellCheck().model_dump(), **fields,
        }
    )  # fmt: skip


LOG = CleaningLog(
    rows_before=5000,
    rows_after=4921,
    operations=[applied("I1", "drop duplicate rows", 79, 79), applied("I2", "trim", 962, 962)],
)


def claim(text: str, *, answer: bool = False, table: str = "T1") -> Claim:
    return Claim(kind="total", table=table, group="UK", value="1", text=text, answer=answer)


def insights(*checked: CheckedClaim, charts: int = 3) -> SavedInsights:
    t = TotalsTable(
        spec=spec(),
        measure_name="sum of Quantity",
        rows=[TotalsRow(label="A", value=1, kind="group")],
    )
    return SavedInsights(
        question=None, charts=charts, tables=[t, t, t, t], claims=list(checked), cannot_answer=""
    )


def kept(text: str) -> CheckedClaim:
    return CheckedClaim(claim=claim(text), kept=True, found="1")


def lost(text: str, found: str = "value 2 does not match: found 1") -> CheckedClaim:
    return CheckedClaim(claim=claim(text), kept=False, found=found)


def lines(**kw) -> list[TrailLine]:
    args = dict(
        question=None, inspected=INSPECTED, plan=PLAN, decisions=ASKED, cleaning=LOG, insights=None
    )
    return trail(**{**args, **kw})


def test_a_full_run_has_five_lines_with_three_kinds_of_tag() -> None:
    got = lines(insights=insights(kept("a"), kept("b"), kept("c"), lost("d")))
    assert [x.tag for x in got] == [AI, YOU, CODE, AI, CODE]
    assert {AI, YOU, CODE} == {"AI decided", "You decided", "Code checked"}


def test_issues_and_plan_is_one_ai_line() -> None:
    first = lines()[0]
    assert first.text == "Found 3 issues and planned 3 fixes"
    assert lines(question="which countries buy the most?")[0].text == (
        "Found 3 issues and planned 3 fixes for your question"
    )
    assert first.detail == ["drop duplicate rows", "trim spaces in Description",
                            "drop rows where Quantity < 0"]  # fmt: skip


def test_one_fix_reads_in_the_singular() -> None:
    one = lines(plan=CleaningPlan(operations=[DUPES]), inspected=InspectorResult(
        issues=[issue("I1")], dismissed=[], column_meanings=[]))[0]  # fmt: skip
    assert one.text == "Found 1 issue and planned 1 fix"


def test_approve_counts_only_the_fixes_you_were_asked_about() -> None:
    second = lines()[1]
    assert second.tag == YOU
    assert second.text == "Approved 1 of 2"  # I2 was lossless: code ran it without asking
    assert second.detail == [
        "drop duplicate rows: approved",
        "drop rows where Quantity < 0: not approved (returns are real)",
    ]


def test_approving_everything_reads_short() -> None:
    yes = [Decision(issue_id=d.issue_id, approved=True, source="--yes") for d in ASKED]
    second = lines(decisions=yes)[1]
    assert second.text == "Approved 3 with --yes"
    assert second.tag == YOU


def test_all_asked_and_approved_by_you() -> None:
    yes = [Decision(issue_id=d.issue_id, approved=True, source="you") for d in ASKED]
    assert lines(decisions=yes)[1].text == "Approved 3"


def test_no_question_asked_means_no_approve_line() -> None:
    auto = [Decision(issue_id="I2", approved=True, source="auto")]
    got = lines(plan=CleaningPlan(operations=[TRIM]), decisions=auto)
    assert [x.tag for x in got] == [AI, CODE]  # plan, then the cell check
    assert not any(x.tag == YOU for x in got)


def test_cell_check_says_as_planned_with_the_row_counts() -> None:
    third = lines()[2]
    assert third.tag == CODE
    assert third.text == "2 of 2 fixes applied, as planned (5,000 → 4,921 rows)"
    assert third.detail == [
        "drop duplicate rows: planned 79 rows, changed 79 rows",
        "trim: planned 962 rows, changed 962 rows",
    ]


def test_cell_check_names_an_undone_fix() -> None:
    log = CleaningLog(
        rows_before=10, rows_after=9,
        operations=[applied("I1", "drop", 1, 1),
                    applied("I5", "cap", 2, 5, status="undone", check={"problem": "p"})],
    )  # fmt: skip
    third = lines(cleaning=log)[2]
    assert third.text == "1 of 2 fixes applied, 1 undone (10 → 9 rows)"
    assert "cap: undone, p" in third.detail


def test_cell_check_names_more_than_planned() -> None:
    log = CleaningLog(
        rows_before=10,
        rows_after=7,
        operations=[applied("I5", "drop neg", 1, 3, more_than_planned=True)],
    )
    assert lines(cleaning=log)[2].text == "1 of 1 fix applied, 1 more than planned (10 → 7 rows)"


def test_charts_and_claims_lines() -> None:
    got = lines(insights=insights(kept("a"), kept("b"), kept("c"), lost("d")))
    assert got[3].text == "Picked 3 charts"
    assert got[4].text == "3 claims ✓, 1 dropped"
    assert got[4].detail == ["dropped: d (Code found: value 2 does not match: found 1)"]


def test_one_claim_and_hidden_claims() -> None:
    got = lines(insights=insights(kept("a"), lost("d", HIDDEN), lost("e"), charts=1))
    assert got[3].text == "Picked 1 chart"
    assert got[4].text == "1 claim ✓, 2 dropped (1 hidden from the AI)"


def test_a_run_with_no_insights_has_no_charts_or_claims_line() -> None:
    assert [x.tag for x in lines(insights=None)] == [AI, YOU, CODE]


def test_nothing_ran_nothing_shown() -> None:
    assert (
        trail(question=None, inspected=None, plan=None, decisions=[], cleaning=None, insights=None)
        == []
    )


def test_hostile_text_stays_plain_text() -> None:
    evil = "<script>x</script>"
    got = lines(insights=insights(lost(evil)))
    assert evil in got[4].detail[0]  # plain text; the template escapes it, never |safe
