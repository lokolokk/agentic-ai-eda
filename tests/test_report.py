"""Report: one row per column, honest placeholders, and user text never becomes HTML."""

import json
from pathlib import Path

from plotly.offline import get_plotlyjs_version

from eda_agent.schemas import (
    CellCheck,
    ChartSpec,
    CheckedClaim,
    Claim,
    CleanedOperation,
    CleaningLog,
    CleaningPlan,
    ColumnProfile,
    Decision,
    DismissedIssue,
    Impact,
    InspectorResult,
    Operation,
    Profile,
    RankedIssue,
    SavedInsights,
    SavedPlan,
    SkippedIssue,
    TotalsRow,
    TotalsTable,
)
from eda_agent.stages.report import report, write_plan

PROFILE = Profile(
    rows=5000,
    duplicate_rows=79,
    columns=[
        ColumnProfile(
            name="UnitPrice",
            dtype="DOUBLE",
            nulls=0,
            null_pct=0.0,
            distinct=135,
            min=0.0,
            max=607.49,
            mean=3.792314,
        ),
        ColumnProfile(
            name="<script>alert(1)</script>", dtype="VARCHAR", nulls=12, null_pct=0.24, distinct=7
        ),
    ],
)


def render(tmp_path: Path) -> str:
    path = report(PROFILE, tmp_path)
    assert path == tmp_path / "report.html"
    return path.read_text(encoding="utf-8")


def test_report_has_table_totals_and_one_row_per_column(tmp_path: Path) -> None:
    html = render(tmp_path)

    assert "5,000 rows" in html
    assert "2 columns" in html
    assert "79 duplicate rows" in html
    assert html.count('<th scope="row">') == 2
    # 0.0 is a real minimum, not a blank; the mean is rounded.
    assert "<td>0.0</td><td>607.49</td><td>3.79</td>" in html
    assert "<td></td><td></td><td></td>" in html


def test_a_report_without_insights_says_so_in_order(tmp_path: Path) -> None:
    html = render(tmp_path)

    sections = ("Charts", "Columns", "Issues", "Cleaning plan")
    places = [html.index(f"<h2>{section}</h2>") for section in sections]
    assert places == sorted(places)  # answer first, then charts, then the data
    assert "Not built yet" not in html
    assert "No insights." in html
    assert "No charts." in html
    assert "No issues found." in html
    assert "No operations proposed." in html


def test_column_names_are_shown_as_text(tmp_path: Path) -> None:
    html = render(tmp_path)

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def operation(issue_id: str, op: str, column: str = "", **fields: object) -> Operation:
    base = {
        "issue_id": issue_id,
        "op": op,
        "column": column,
        "operator": "",
        "value": "",
        "method": "",
        "target_type": "",
        "mapping": [],
        "reason": "because",
    }
    return Operation.model_validate({**base, **fields})


INSPECTED = InspectorResult(
    issues=[
        RankedIssue(
            id="I1",
            flag_id="F1",
            kind="duplicate",
            column="",
            severity="HIGH",
            explanation="Repeated rows count some sales twice.",
        ),
        RankedIssue(
            id="I2",
            flag_id="F3",
            kind="whitespace",
            column="Description",
            severity="LOW",
            explanation="Extra <b>spaces</b> split one product in two.",
        ),
    ],
    dismissed=[DismissedIssue(flag_id="F4", reason="A negative quantity is a return.")],
    column_meanings=[],
)
PLAN = CleaningPlan(
    operations=[
        operation("I1", "drop_duplicates"),
        operation("I2", "trim_whitespace", "Description"),
        operation("F4", "drop_rows_where", "Quantity", operator="<", value="0"),
    ]
)
IMPACTS = [
    Impact(issue_id="I1", count=79, unit="rows", pct=1.58),
    Impact(issue_id="I2", count=962, unit="cells", pct=19.24, lossless=True),
    Impact(issue_id="F4", count=72, unit="rows", pct=1.44),
]
YES = [
    Decision(issue_id="I1", approved=True, source="--yes"),
    Decision(issue_id="I2", approved=True, source="auto"),
    Decision(issue_id="F4", approved=False, source="--yes"),
]


def render_plan(tmp_path: Path, decisions: list[Decision], question: str | None = None) -> str:
    path = report(
        PROFILE,
        tmp_path,
        question=question,
        inspected=INSPECTED,
        plan=PLAN,
        impacts=IMPACTS,
        decisions=decisions,
    )
    return path.read_text(encoding="utf-8")


def test_issues_show_their_label_and_dismissed_ones_show_the_reason(tmp_path: Path) -> None:
    html = render_plan(tmp_path, YES)

    assert (
        "<td>I1</td><td>HIGH</td><td>(whole table)</td><td>duplicate</td>"
        "<td>Repeated rows count some sales twice.</td>"
    ) in html
    assert "<td>I2</td><td>LOW</td><td>Description</td><td>whitespace</td>" in html
    assert "F4: A negative quantity is a return." in html
    assert "Not built yet (milestone 3)" not in html


def test_each_operation_shows_its_size_and_how_it_was_decided(tmp_path: Path) -> None:
    html = render_plan(tmp_path, YES)

    assert (
        "<td>I1</td><td>drop duplicate rows</td><td>79 rows (1.58%)</td>"
        "<td>approved</td><td>--yes</td><td></td>"
    ) in html
    assert (
        "<td>I2</td><td>trim spaces in Description</td><td>962 cells (19.24%)</td>"
        "<td>approved</td><td>code, lossless</td>"
    ) in html
    assert (
        "<td>F4</td><td>drop rows where Quantity &lt; 0</td><td>72 rows (1.44%)</td>"
        "<td>stays dismissed</td><td>--yes</td>"
    ) in html


def test_a_restored_issue_shows_your_note(tmp_path: Path) -> None:
    mine = [
        YES[0],
        YES[1],
        Decision(issue_id="F4", approved=True, note="returns <script> are real", source="you"),
    ]

    html = render_plan(tmp_path, mine, question="which <i>countries</i> buy the most?")

    assert (
        "<td>restored and approved</td><td>you</td><td>returns &lt;script&gt; are real</td>"
    ) in html
    assert "which &lt;i&gt;countries&lt;/i&gt; buy the most?" in html
    assert "answered after cleaning" in html
    assert "<script>" not in html and "<i>" not in html


def test_a_no_from_you_shows_not_approved_and_the_note(tmp_path: Path) -> None:
    mine = [
        Decision(issue_id="I1", approved=False, note="keep them", source="you"),
        *YES[1:],
    ]

    html = render_plan(tmp_path, mine)

    assert "<td>not approved</td><td>you</td><td>keep them</td>" in html


def test_without_a_question_the_report_does_not_mention_one(tmp_path: Path) -> None:
    assert "Your question" not in render_plan(tmp_path, YES)


def test_plan_json_holds_operations_with_size_decision_and_note(tmp_path: Path) -> None:
    mine = [YES[0], YES[1], Decision(issue_id="F4", approved=True, note="ok", source="you")]

    path = write_plan(tmp_path, "which countries?", PLAN, IMPACTS, mine)

    assert path == tmp_path / "plan.json"
    saved = SavedPlan.model_validate_json(path.read_text(encoding="utf-8"))
    assert saved.question == "which countries?"
    assert [
        (o.operation.issue_id, o.impact.count, o.decision.approved) for o in saved.operations
    ] == [
        ("I1", 79, True),
        ("I2", 962, True),
        ("F4", 72, True),
    ]
    assert json.loads(path.read_text(encoding="utf-8"))["operations"][2]["decision"] == {
        "issue_id": "F4",
        "approved": True,
        "note": "ok",
        "source": "you",
    }


def test_plan_json_is_written_even_when_nothing_is_proposed(tmp_path: Path) -> None:
    path = write_plan(tmp_path, None, CleaningPlan(), [], [])

    assert json.loads(path.read_text(encoding="utf-8")) == {"question": None, "operations": []}


def test_issues_with_no_fix_show_the_planner_reason(tmp_path: Path) -> None:
    plan = PLAN.model_copy(
        update={
            "skipped": [
                SkippedIssue(issue_id="I9", reason="An id: never invent one."),
                SkippedIssue(issue_id="I8", reason="Needs <b>a human</b>."),
            ]
        }
    )

    path = report(PROFILE, tmp_path, inspected=INSPECTED, plan=plan, impacts=IMPACTS, decisions=YES)

    html = path.read_text(encoding="utf-8")
    assert "<h3>No fix proposed</h3>" in html
    assert "<li>I9: An id: never invent one.</li>" in html
    assert "<li>I8: Needs &lt;b&gt;a human&lt;/b&gt;.</li>" in html


def test_no_fix_heading_is_left_out_when_every_issue_has_one(tmp_path: Path) -> None:
    assert "No fix proposed" not in render_plan(tmp_path, YES)


# --- the Cleaning section (T7) ---


def cleaned_op(issue: str, what: str, planned: int, actual: int, **fields: object):
    unit = "rows" if "rows" in what else "cells"
    return CleanedOperation(
        issue_id=issue,
        description=what,
        unit=unit,
        planned=planned,
        actual=actual,
        check=fields.pop("check", CellCheck()),
        **fields,
    )


LOG = CleaningLog(
    rows_before=5000,
    rows_after=4909,
    operations=[
        cleaned_op("I2", "trim spaces in Description", 962, 962),
        cleaned_op("I1", "drop duplicate rows", 79, 79),
        cleaned_op("I5", "drop rows where Quantity < 0", 1, 3, more_than_planned=True),
        cleaned_op(
            "I6",
            "convert Quantity to integer",
            4900,
            4900,
            column="Quantity",
            lost=2,
        ),
        cleaned_op(
            "I7",
            "trim spaces in <b>Country</b>",
            10,
            12,
            status="undone",
            check=CellCheck(in_scope=False, problem="changed other columns (Quantity: 4) <script>"),
        ),
    ],
)
CLEANED = Profile(
    rows=4909,
    duplicate_rows=0,
    columns=[
        ColumnProfile(name="UnitPrice", dtype="DOUBLE", nulls=0, null_pct=0.0, distinct=130),
        ColumnProfile(
            name="<script>alert(1)</script>", dtype="VARCHAR", nulls=0, null_pct=0.0, distinct=7
        ),
    ],
)


def render_cleaning(tmp_path: Path, log: CleaningLog = LOG, cleaned: Profile = CLEANED) -> str:
    path = report(PROFILE, tmp_path, cleaning=log, cleaned_profile=cleaned)
    return path.read_text(encoding="utf-8")


def test_the_cleaning_section_shows_planned_and_actual_for_each_operation(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert "<h2>Cleaning</h2>" in html
    assert "5,000 rows → 4,909 rows" in html
    assert (
        "<td>I2</td><td>trim spaces in Description</td><td>962 cells</td><td>962 cells</td>"
        "<td>✓ applied</td>"
    ) in html
    assert "<td>I1</td><td>drop duplicate rows</td><td>79 rows</td><td>79 rows</td>" in html


def test_more_than_planned_is_marked_but_stays_applied(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert (
        "<td>I5</td><td>drop rows where Quantity &lt; 0</td><td>1 rows</td><td>3 rows</td>"
        "<td>⚠ more than planned</td>"
    ) in html


def test_an_undone_operation_shows_the_reason_in_red(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert '<tr class="undone">' in html
    assert "undone: changed other columns (Quantity: 4) &lt;script&gt;" in html
    assert "<b>Country</b>" not in html and "<script>" not in html.replace(
        "<script>alert(1)</script>", ""
    )


def test_a_convert_says_how_many_values_became_missing(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert "<td>✓ applied, 2 values became missing</td>" in html


def test_the_before_and_after_table_shows_missing_and_distinct_per_column(tmp_path: Path) -> None:
    html = render_cleaning(tmp_path)

    assert '<th scope="row">UnitPrice</th><td>0 → 0</td><td>135 → 130</td>' in html
    assert (
        '<th scope="row">&lt;script&gt;alert(1)&lt;/script&gt;</th><td>12 → 0</td><td>7 → 7</td>'
    ) in html


def test_what_is_left_after_cleaning_is_listed(tmp_path: Path) -> None:
    left = CLEANED.model_copy(update={"duplicate_rows": 3})

    html = render_cleaning(tmp_path, cleaned=left)

    assert "<h3>Left after cleaning</h3>" in html
    assert "3 duplicate rows" in html
    assert "2 values became missing in the convert of Quantity" in html


def test_a_column_name_with_to_in_it_is_named_whole(tmp_path: Path) -> None:
    log = CleaningLog(
        rows_before=5000,
        rows_after=5000,
        operations=[
            cleaned_op("I1", "convert Ship to to integer", 10, 10, column="Ship to", lost=1),
        ],
    )

    html = render_cleaning(tmp_path, log=log)

    assert "1 value became missing in the convert of Ship to" in html
    assert "convert of Ship<" not in html


def test_nothing_is_left_when_cleaning_is_complete(tmp_path: Path) -> None:
    clean_log = CleaningLog(
        rows_before=5000,
        rows_after=4909,
        operations=[cleaned_op("I1", "drop duplicate rows", 79, 79)],
    )

    html = render_cleaning(tmp_path, log=clean_log)

    assert "Left after cleaning" not in html


def test_without_cleaning_the_report_has_no_cleaning_section(tmp_path: Path) -> None:
    assert "<h2>Cleaning</h2>" not in render(tmp_path)


# --- the top of the report, charts and dropped claims (T7) ---


def spec(**fields: object) -> ChartSpec:
    base = {
        "type": "bar", "by": "Country", "time_step": "", "measure": "Quantity", "times": "",
        "total": "sum", "top": 10, "filter_column": "", "operator": "", "value": "",
        "log_scale": False, "title": "Quantity by Country",
    }  # fmt: skip
    return ChartSpec.model_validate({**base, **fields})


def table(s: ChartSpec, name: str, *rows: tuple[str, float, str]) -> TotalsTable:
    return TotalsTable(
        spec=s, measure_name=name, rows=[TotalsRow(label=a, value=b, kind=c) for a, b, c in rows]
    )


# T1 and T2 are charts; T3 is a table the insight agent asked for. France 110 + Spain 55 = 165.
BAR = table(
    spec(),
    "sum of Quantity",
    ("France", 110, "group"),
    ("Spain", 55, "group"),
    ("Total", 165, "total"),
)
LINE = table(
    spec(
        type="line",
        by="InvoiceDate",
        time_step="day",
        measure="",
        total="count",
        title="Rows per day",
    ),
    "count of rows",
    ("2011-03-07", 3, "group"),
    ("2011-03-08", 2, "group"),
)
EXTRA = table(
    spec(type="table", measure="", total="count", title="Rows by Country"),
    "count of rows",
    ("France", 4, "group"),
    ("Spain", 1, "group"),
    ("Total", 5, "total"),
)


def checked(
    kind: str,
    table_id: str,
    group: str,
    text: str,
    *,
    kept: bool = True,
    answer: bool = False,
    found: str = "found it",
    notes: tuple[str, ...] = (),
) -> CheckedClaim:
    claim = Claim(kind=kind, table=table_id, group=group, value="0", text=text, answer=answer)
    return CheckedClaim(claim=claim, kept=kept, found=found, notes=list(notes))


ANSWER = checked("top", "T1", "France", "France sold the most: 110 units.", answer=True)
SHARE = checked("share", "T1", "France", "France is 66.67% of all 165 units.")
DAY = checked("total", "T2", "2011-03-07", "On 2011-03-07 there were 3 rows.")
SMALL = checked("total", "T3", "France", "France has 4 rows.")


def insights(
    *claims: CheckedClaim,
    tables: tuple[TotalsTable, ...] = (BAR, LINE, EXTRA),
    cannot_answer: str = "",
    question: str | None = None,
) -> SavedInsights:
    return SavedInsights(
        question=question, charts=2, tables=list(tables), claims=list(claims),
        cannot_answer=cannot_answer,
    )  # fmt: skip


def render_insights(tmp_path: Path, saved: SavedInsights, **more: object) -> str:
    path = report(PROFILE, tmp_path, question=saved.question, insights=saved, **more)
    return path.read_text(encoding="utf-8")


def test_the_checked_answer_comes_first_and_is_not_repeated_in_the_findings(tmp_path: Path) -> None:
    saved = insights(ANSWER, SHARE, question="which countries buy the most?")

    html = render_insights(tmp_path, saved)

    assert "<strong>Your question:</strong> which countries buy the most?" in html
    assert '<p class="answer">✓ France sold the most: 110 units.</p>' in html
    assert '<p class="claim">✓ France is 66.67% of all 165 units.' in html
    places = [
        html.index("Your question"),
        html.index("✓ France sold the most"),
        html.index("<h2>Charts</h2>"),
        html.index("France is 66.67%"),
    ]
    assert places == sorted(places)
    assert html.count("France sold the most") == 1
    assert "answered after cleaning" not in html


def test_a_question_the_tables_cannot_answer_gives_the_reason_then_the_findings(
    tmp_path: Path,
) -> None:
    saved = insights(SHARE, cannot_answer="The tables hold no dates.", question="which month?")

    html = render_insights(tmp_path, saved)

    assert "Can't answer from these tables: The tables hold no dates." in html
    assert "No checked answer" not in html
    assert html.index("Can't answer") < html.index("<h2>Charts</h2>")
    assert "France is 66.67%" in html


def test_a_dropped_answer_says_no_checked_answer_and_shows_what_code_found(tmp_path: Path) -> None:
    lost = checked(
        "top", "T1", "Spain", "Spain sold the most: 75 units.",
        kept=False, answer=True, found="value 75 does not match: found 55.",
    )  # fmt: skip
    saved = insights(lost, SHARE, question="which countries buy the most?")

    html = render_insights(tmp_path, saved)

    assert "No checked answer." in html
    assert "Spain sold the most: 75 units." in html
    assert "Code found: value 75 does not match: found 55." in html
    assert html.index("No checked answer") < html.index("<h2>Charts</h2>")
    assert "✓ Spain sold the most" not in html
    assert "<h2>Dropped claims</h2>" not in html  # shown once, at the top


def test_without_a_question_the_report_opens_with_its_charts_and_their_claims(
    tmp_path: Path,
) -> None:
    html = render_insights(tmp_path, insights(SHARE, DAY))

    assert "Your question" not in html
    assert 'class="answer"' not in html
    assert "Key findings" not in html
    assert html.index("<h2>Charts</h2>") < html.index("France is 66.67%")
    assert html.count('<p class="claim">✓ ') == 2


def test_fewer_findings_than_wanted_show_only_those_that_passed(tmp_path: Path) -> None:
    html = render_insights(tmp_path, insights(SHARE))

    assert html.count('<p class="claim">✓ ') == 1


def test_no_finding_passing_is_said_plainly(tmp_path: Path) -> None:
    bad = checked("total", "T1", "France", "France sold 5 units.", kept=False)

    html = render_insights(tmp_path, insights(bad))

    assert "No finding passed the check." in html


def test_a_claim_from_a_chart_sits_under_that_chart(tmp_path: Path) -> None:
    html = render_insights(tmp_path, insights(DAY))

    assert '<h3 id="chart-2">Chart 2: Rows per day</h3>' in html
    assert html.index('<h3 id="chart-2">') < html.index("On 2011-03-07 there were 3 rows.")
    assert html.index("On 2011-03-07 there were 3 rows.") < html.index("<h2>Columns</h2>")


def test_a_claim_from_an_extra_table_shows_that_table_under_it(tmp_path: Path) -> None:
    html = render_insights(tmp_path, insights(SMALL))

    assert "<td>France</td><td>4</td>" in html
    assert "<td>Total</td><td>5</td>" in html
    assert 'href="#chart-3"' not in html
    more = html.split("<h2>More findings</h2>")[1].split("<h2>Columns</h2>")[0]
    assert '<th scope="row">' not in more


def test_a_warning_note_stays_with_its_claim(tmp_path: Path) -> None:
    warned = checked(
        "total", "T1", "France", "France sold 110 units.",
        notes=("⚠ the fix for Quantity was not approved",),
    )  # fmt: skip

    html = render_insights(tmp_path, insights(warned))

    assert "⚠ the fix for Quantity was not approved" in html


def test_a_dropped_claim_sits_under_its_chart_with_what_code_found(tmp_path: Path) -> None:
    lost = checked(
        "total", "T1", "France", "France sold <b>99</b> units.",
        kept=False, found="value 99 does not match: found 110.",
    )  # fmt: skip

    html = render_insights(tmp_path, insights(SHARE, lost), cleaning=LOG, cleaned_profile=CLEANED)

    assert "✗ Dropped: France sold &lt;b&gt;99&lt;/b&gt; units." in html
    assert "Code found: value 99 does not match: found 110." in html
    assert (
        html.index('id="chart-1"')
        < html.index("✗ Dropped: France sold &lt;b&gt;")
        < html.index('id="chart-2"')
    )
    assert "✓ France sold" not in html


def test_there_is_no_dropped_section_when_nothing_was_dropped(tmp_path: Path) -> None:
    assert "Dropped claims" not in render_insights(tmp_path, insights(SHARE))


def test_the_sections_come_in_the_planned_order(tmp_path: Path) -> None:
    lost = checked("total", "T1", "France", "France sold 5 units.", kept=False)
    saved = insights(ANSWER, SHARE, lost, question="which countries buy the most?")

    html = render_insights(
        tmp_path, saved, inspected=INSPECTED, plan=PLAN, impacts=IMPACTS, decisions=YES,
        cleaning=LOG, cleaned_profile=CLEANED,
    )  # fmt: skip

    marks = [
        "Your question",
        "<h2>Charts</h2>",
        "<h2>Columns</h2>",
        "<h2>Issues</h2>",
        "<h2>Cleaning plan</h2>",
        "<h2>Cleaning</h2>",
    ]
    places = [html.index(m) for m in marks]
    assert places == sorted(places)


def test_charts_load_plotly_once_from_the_web(tmp_path: Path) -> None:
    html = render_insights(tmp_path, insights(SHARE))

    assert html.count(f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js") == 1
    assert html.count("plotly-graph-div") >= 2  # one div per chart
    assert '<h3 id="chart-1">Chart 1: Quantity by Country</h3>' in html


def test_a_report_with_no_charts_loads_no_plotly(tmp_path: Path) -> None:
    assert "cdn.plot.ly" not in render(tmp_path)


def test_a_chart_with_no_rows_says_so(tmp_path: Path) -> None:
    empty = TotalsTable(spec=spec(title="Nothing here"), measure_name="sum of Quantity", rows=[])
    saved = insights(SHARE, tables=(BAR, empty, EXTRA))

    html = render_insights(tmp_path, saved)

    assert "No rows to draw." in html


def test_text_from_the_file_or_qwen_cannot_break_out_of_the_page(tmp_path: Path) -> None:
    evil = "</script><script>x"
    bad_table = table(
        spec(title=evil), "sum of Quantity", (evil, 1, "group"), ("Total", 1, "total")
    )
    claim = checked("total", "T1", evil, f"{evil} sold 1 unit.")

    html = render_insights(tmp_path, insights(claim, tables=(bad_table, LINE, EXTRA)))

    assert "<script>x" not in html
    assert "&lt;/script&gt;&lt;script&gt;x" in html


def banners(html: str) -> list[str]:
    return [line for line in html.splitlines() if 'class="banner"' in line]


def test_a_whole_table_fix_that_was_not_approved_gets_one_banner_above_the_insights(
    tmp_path: Path,
) -> None:
    no_dupes = [Decision(issue_id="I1", approved=False, source="you"), *YES[1:]]

    html = render_insights(
        tmp_path, insights(SHARE, DAY, question="q"), plan=PLAN, impacts=IMPACTS, decisions=no_dupes
    )

    [line] = banners(html)
    assert "⚠ drop duplicate rows was not approved" in line
    assert "the numbers below still include what it would have changed" in line
    assert html.index('class="banner"') < html.index("Your question")


def test_a_whole_table_fix_that_was_undone_gets_a_banner(tmp_path: Path) -> None:
    undone = CleaningLog(
        rows_before=5000,
        rows_after=5000,
        operations=[
            cleaned_op(
                "I1",
                "drop duplicate rows",
                79,
                79,
                status="undone",
                check=CellCheck(in_scope=False, problem="rows added"),
            )  # fmt: skip
        ],
    )

    html = render_insights(
        tmp_path, insights(SHARE), plan=PLAN, impacts=IMPACTS, decisions=YES, cleaning=undone
    )

    [line] = banners(html)
    assert "⚠ drop duplicate rows was undone" in line


def test_no_banner_when_the_whole_table_fixes_ran(tmp_path: Path) -> None:
    html = render_insights(tmp_path, insights(SHARE), plan=PLAN, impacts=IMPACTS, decisions=YES)

    # F4 (Quantity) was not approved, but it names a column: claims on it get their own note.
    assert banners(html) == []


def test_a_whole_table_fix_left_dismissed_gets_no_banner(tmp_path: Path) -> None:
    # F4 was dismissed by the Inspector (INSPECTED) and stays so: not a warning.
    plan = CleaningPlan(operations=[operation("F4", "drop_duplicates")])
    stays = [Decision(issue_id="F4", approved=False, source="--yes")]

    html = render_insights(
        tmp_path, insights(SHARE), inspected=INSPECTED, plan=plan, impacts=[], decisions=stays
    )

    assert banners(html) == []


# --- Others is said in words under its chart, not drawn ---


def test_the_rest_of_the_groups_is_one_line_under_the_chart(tmp_path: Path) -> None:
    patients = table(
        spec(by="Diagnosis", measure="", total="count", title="Patients by Diagnosis"),
        "count of rows",
        ("Flu", 30, "group"),
        ("Asthma", 20, "group"),
        ("Others", 150, "others"),
        ("Total", 200, "total"),
    )

    html = render_insights(tmp_path, insights(tables=(patients, LINE, EXTRA)))

    line = "All other values of Diagnosis together: 150 (75.00% of the total)"
    assert html.count(line) == 1
    assert html.index('id="chart-1"') < html.index(line) < html.index('id="chart-2"')


def test_a_chart_that_shows_every_group_has_no_such_line(tmp_path: Path) -> None:
    assert "All other values" not in render_insights(tmp_path, insights(SHARE))


def test_no_percent_under_a_chart_whose_total_is_negative(tmp_path: Path) -> None:
    returns = table(
        spec(by="Product", title="Units returned by Product"),
        "sum of Quantity",
        ("Mug", -10, "group"),
        ("Others", -990, "others"),
        ("Total", -1000, "total"),
    )

    html = render_insights(tmp_path, insights(tables=(returns, LINE, EXTRA)))

    assert "<p>All other values of Product together: -990</p>" in html
