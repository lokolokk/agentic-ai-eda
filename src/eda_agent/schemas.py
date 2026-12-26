"""Pydantic models passed between pipeline steps."""

from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ValueCount(BaseModel):
    """A value and how many rows hold it. Values are cut to 50 characters (ADR-0009)."""

    value: str
    count: int


class ColumnProfile(BaseModel):
    """Stats for one column. Dates in min and max are stored as text so they survive JSON.

    The extra checks are None (or empty) when they do not apply: number checks only for number
    columns, text checks only for text columns.
    """

    name: str
    dtype: str
    nulls: int
    null_pct: float
    distinct: int
    min: int | float | str | None = None
    max: int | float | str | None = None
    mean: float | None = None
    # Numbers. Counts and std cover finite values only; inf and nan are in `non_finite`.
    negatives: int | None = None
    zeros: int | None = None
    non_finite: int | None = None  # floats only
    std: float | None = None
    # Text. `padded` has content plus leading or trailing whitespace; `blanks` is whitespace only.
    padded: int | None = None
    blanks: int | None = None
    min_length: int | None = None
    max_length: int | None = None
    top_values: list[ValueCount] = Field(default_factory=list)  # all if <= 20 distinct, else 5
    shapes: list[ValueCount] = Field(default_factory=list)  # letters -> A, digits -> 9
    # Any column.
    constant: bool = False  # a single distinct value
    all_unique: bool = False  # no nulls and every row differs


class Profile(BaseModel):
    rows: int
    duplicate_rows: int
    columns: list[ColumnProfile]


IssueKind = Literal[
    "missing",
    "duplicate",
    "whitespace",
    "wrong_type",
    "spelling_variants",
    "outlier",
    "impossible_value",
    "blank",
]
Severity = Literal["HIGH", "MEDIUM", "LOW"]
OpName = Literal[
    "trim_whitespace",
    "parse_type",
    "drop_duplicates",
    "fill_missing",
    "merge_categories",
    "cap_outliers",
    "drop_rows_where",
    "blank_to_missing",
    "empty_cells_where",
]
CONDITION_OPERATIONS = ("drop_rows_where", "empty_cells_where")  # column, operator, value
FILL_METHODS = ("median", "mean", "most_common", "fixed")
CAP_METHODS = ("iqr", "percentile_1_99")
WHOLE_TABLE = ""  # a column of "" means the whole table
ROW_ID = "__row_id"  # hidden column Clean adds to match rows
# No input column may use these names, in any case: Clean adds `__row_id`, and DuckDB's
# `file_row_number` option (how Clean numbers the rows) fails if the file has such a column.
RESERVED_NAMES = (ROW_ID, "file_row_number")


def reserved_name(names: Iterable[str]) -> str | None:
    """The first column name that cleaning needs for itself (DuckDB ignores case), or None."""
    return next((name for name in names if name.lower() in RESERVED_NAMES), None)


class Reply(BaseModel):
    """Base for models Qwen answers in. Extra keys fail validation, so the schema stays closed."""

    model_config = ConfigDict(extra="forbid")


class Flag(BaseModel):
    """Found by a code rule. Its id lets the Inspector keep or dismiss it."""

    id: str
    kind: IssueKind
    column: str
    detail: str


class ColumnMeaning(Reply):
    column: str
    meaning: str = Field(description="what the column is, in a few words, e.g. 'customer id'")


class Issue(Reply):
    flag_id: str = Field(description="the flag this issue comes from, or '' if you found it")
    kind: IssueKind
    column: str = Field(description="column name, or '' for the whole table")
    severity: Severity
    explanation: str = Field(description="one line: why it matters")


class DismissedIssue(Reply):
    flag_id: str
    reason: str = Field(description="one line: why this flag is a false alarm")


class InspectorReply(Reply):
    column_meanings: list[ColumnMeaning]
    issues: list[Issue] = Field(description="most important first; HIGH before MEDIUM before LOW")
    dismissed: list[DismissedIssue]


class RankedIssue(Issue):
    """An Issue after the checks: numbered I1, I2... in rank order. Never sent to Qwen."""

    id: str


class InspectorResult(BaseModel):
    issues: list[RankedIssue]
    dismissed: list[DismissedIssue]
    column_meanings: list[ColumnMeaning]


class MergePair(Reply):
    old: str
    new: str


class Operation(Reply):
    """One whitelisted operation. Every field is always present; unused ones are '' or []."""

    issue_id: str = Field(description="the issue (I1, I2...) or dismissed flag (F1...) it fixes")
    op: OpName
    column: str = Field(description="column name, or '' for drop_duplicates (whole table)")
    operator: Literal["", "==", "!=", "<", "<=", ">", ">=", "is_missing"] = Field(
        description="drop_rows_where and empty_cells_where only; is_missing is for drop_rows_where"
    )
    value: str = Field(
        description="drop_rows_where or empty_cells_where value, or fill_missing fixed value"
    )
    method: Literal["", *FILL_METHODS, *CAP_METHODS] = Field(
        description="fill_missing: median, mean, most_common or fixed; cap_outliers: iqr or "
        "percentile_1_99 (code computes the limits)"
    )
    target_type: Literal["", "integer", "decimal", "date", "timestamp", "text"] = Field(
        description="parse_type only"
    )
    mapping: list[MergePair] = Field(description="merge_categories only: old value -> new value")
    reason: str = Field(description="one line: why this operation")

    @model_validator(mode="after")
    def _check_parameters(self) -> "Operation":
        needs = _PARAMETERS[self.op]
        if self.op == "drop_duplicates":
            if self.column != WHOLE_TABLE:
                raise ValueError("drop_duplicates works on the whole table: column must be ''")
        elif not self.column:
            raise ValueError(f"{self.op} needs column")
        for name in needs:
            if not getattr(self, name):
                raise ValueError(f"{self.op} needs {name}")
        if self.op == "fill_missing" and self.method not in FILL_METHODS:
            raise ValueError(f"fill_missing method must be one of {', '.join(FILL_METHODS)}")
        if self.op == "cap_outliers" and self.method not in CAP_METHODS:
            raise ValueError(f"cap_outliers method must be one of {', '.join(CAP_METHODS)}")
        if self.op == "fill_missing" and self.method == "fixed" and not self.value:
            raise ValueError("fill_missing with fixed needs value")
        if self.op == "empty_cells_where" and self.operator == "is_missing":
            raise ValueError("empty_cells_where cannot use is_missing: the cell is already empty")
        if self.op in CONDITION_OPERATIONS and self.operator != "is_missing" and not self.value:
            raise ValueError(f"{self.op} with {self.operator} needs value")
        # Clear what this operation does not use: noise, not worth a paid retry.
        uses_value = self.op in CONDITION_OPERATIONS or (
            self.op == "fill_missing" and self.method == "fixed"
        )
        for name, empty in (("operator", ""), ("method", ""), ("target_type", ""), ("mapping", [])):
            if name not in needs:
                object.__setattr__(self, name, empty)
        if not uses_value or self.operator == "is_missing":
            object.__setattr__(self, "value", "")
        return self


_PARAMETERS: dict[str, tuple[str, ...]] = {
    "trim_whitespace": (),
    "parse_type": ("target_type",),
    "drop_duplicates": (),
    "fill_missing": ("method",),
    "merge_categories": ("mapping",),
    "cap_outliers": ("method",),
    "drop_rows_where": ("operator",),
    "blank_to_missing": (),
    "empty_cells_where": ("operator",),
}


class SkippedIssue(Reply):
    issue_id: str
    reason: str = Field(description="one line: why no operation, e.g. 'returns are real sales'")


class PlannerReply(Reply):
    operations: list[Operation] = Field(description="at most one per issue")
    skipped: list[SkippedIssue] = Field(description="issues you chose not to fix")


class CleaningPlan(BaseModel):
    """What the Planner proposes. `skipped` holds the issues it chose not to fix."""

    operations: list[Operation] = Field(default_factory=list)
    skipped: list[SkippedIssue] = Field(default_factory=list)


class Decision(BaseModel):
    """The answer for one operation, keyed by its issue or dismissed flag id."""

    issue_id: str
    approved: bool
    note: str = ""
    source: Literal["auto", "you", "--yes"] = "you"  # how it was decided


class Impact(BaseModel):
    """What one operation would touch, counted by code before the user answers."""

    issue_id: str
    count: int
    unit: Literal["rows", "cells"]
    pct: float  # of all rows in the table
    detail: str = ""  # e.g. "limits 1 to 9" or "fill with 5"
    all_convert: bool = False  # parse_type only: every value survives a round trip
    lossless: bool = False  # code's call, from the operation and all_convert
    # What the prompt promised. Clean writes exactly these and never recomputes them (ADR-0014).
    fill_value: int | float | str | None = None  # fill_missing: the value written; None if none
    cap_low: float | None = None  # cap_outliers: pull values below this up to it
    cap_high: float | None = None  # cap_outliers: pull values above this down to it
    lost: int = 0  # parse_type only: values that do not convert and would become missing


class Pending(BaseModel):
    """An operation that waits for the user, with what a prompt needs to show."""

    issue_id: str
    operation: Operation
    impact: Impact
    severity: str  # "" for a dismissed issue
    explanation: str  # the issue's explanation, or the reason it was dismissed
    restore: bool  # True: the issue was dismissed, so approving also restores it


class PlannedOperation(BaseModel):
    """One line of plan.json: the operation, what it touches, and how it was decided."""

    operation: Operation
    impact: Impact
    decision: Decision


class SavedPlan(BaseModel):
    """The contents of plan.json. Milestone 4 reads it back to apply the approved operations."""

    question: str | None
    operations: list[PlannedOperation]


class CellCheck(BaseModel):
    """What code found comparing every cell before and after one operation."""

    changed_cells: dict[str, int] = Field(default_factory=dict)  # column -> cells that changed
    rows_removed: int = 0
    rows_added: int = 0  # rows that were not there before: never in scope
    in_scope: bool = True
    problem: str = ""  # one line, set when the operation went out of scope


class CleanedOperation(BaseModel):
    """One line of the cleaning log: an approved operation that ran."""

    issue_id: str
    description: str
    column: str = ""  # the column it works on ("" for the whole table)
    unit: Literal["rows", "cells"]
    planned: int  # what the prompt said, counted on the input data
    actual: int  # what it changed when it ran (rows removed, or cells changed)
    status: Literal["applied", "undone"] = "applied"
    more_than_planned: bool = False  # actual is above planned: shown with a warning
    lost: int = 0  # parse_type only: values that did not convert and became missing
    check: CellCheck


class CleaningLog(BaseModel):
    """What Clean did: the operations in the order they ran, and the table size before and after."""

    rows_before: int
    rows_after: int
    operations: list[CleanedOperation]


def code_fix(issue_id: str) -> bool:
    """A fix code added on its own (`stages/always.py`): C1, C2. The AI's ids are I and F."""
    return issue_id.startswith("C")


def is_lossless(operation: Operation, *, all_convert: bool) -> bool:
    """Code decides, never the LLM. `all_convert` comes from measuring the data."""
    if operation.op == "trim_whitespace":
        return True
    return operation.op == "parse_type" and all_convert


def strict_schema(model: type[BaseModel]) -> dict:
    """The JSON schema sent to Qwen: refs inlined, titles and defaults dropped, all closed."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def clean(node: dict) -> dict:
        if "$ref" in node:
            node = defs[node["$ref"].rsplit("/", 1)[1]]
        out = {k: v for k, v in node.items() if k not in ("title", "default")}
        if "properties" in out:
            out["properties"] = {k: clean(v) for k, v in out["properties"].items()}
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        if "items" in out:
            out["items"] = clean(out["items"])
        return out

    return clean(schema)


ChartType = Literal["bar", "line", "histogram", "table"]
TimeStep = Literal["", "day", "week", "month", "year"]
TotalKind = Literal["sum", "count", "mean"]
FilterOperator = Literal["", "==", "!=", "<", "<=", ">", ">="]
MAX_TOP = 10
BINS = 20


class ChartSpec(Reply):
    """A chart or table to compute (ADR-0006). Flat, every field required: '' / 0 / false if unused.

    `table` is the insight agent's extra table: the same form, never drawn. Fields a type does not
    use are cleared (noise, not worth a paid retry); a missing needed field fails validation.
    """

    type: ChartType
    by: str = Field(description="column to group by ('' for a histogram)")
    time_step: TimeStep = Field(description="group a date column by day, week, month or year")
    measure: str = Field(description="number column to total or average ('' when counting rows)")
    times: str = Field(description="second number column, to total measure x times (or '')")
    total: TotalKind = Field(description="sum, count (rows) or mean")
    top: int = Field(description="bar and table: how many groups to show, 1 to 10 (0 means 10)")
    filter_column: str = Field(description="column for the one filter, or ''")
    operator: FilterOperator = Field(description="filter operator, or ''")
    value: str = Field(description="filter value, or ''")
    log_scale: bool = Field(description="draw the value axis on a log scale")
    title: str = Field(description="chart title; it must name the measure")

    @model_validator(mode="after")
    def _check_fields(self) -> "ChartSpec":
        if self.top < 0:
            raise ValueError("top must be 0 or more")
        if self.type == "histogram":
            if not self.measure:
                raise ValueError("histogram needs measure")
            self._clear(by="", time_step="", top=0, total="count")
        else:
            if not self.by:
                raise ValueError(f"{self.type} needs by")
            if self.type == "line" and not self.time_step:
                raise ValueError("line needs time_step")
            if self.total != "count" and not self.measure:
                raise ValueError(f"total {self.total} needs measure")
            if self.total == "count":
                self._clear(measure="", times="")
            if self.type == "line":
                self._clear(top=0)
            elif self.top == 0:
                self._clear(top=MAX_TOP)
        if self.times and not self.measure:
            raise ValueError("times needs measure")
        if bool(self.filter_column) != bool(self.operator):
            raise ValueError("a filter needs both filter_column and operator")
        if self.filter_column and not self.value:
            raise ValueError("a filter needs value")
        if not self.filter_column:
            self._clear(operator="", value="")
        return self

    def _clear(self, **fields: object) -> None:
        for name, value in fields.items():
            object.__setattr__(self, name, value)


RowKind = Literal["group", "bin", "missing", "others", "total"]


class TotalsRow(BaseModel):
    """One line of a totals table. `kind` says what it is, so a group named "Total" is not one."""

    label: str
    value: int | float | None  # full precision: later checks round to the digits they show
    kind: RowKind
    n: int | None = (
        None  # rows behind the value, counted by code; None = unknown, so hidden (ADR-0009)
    )


class TotalsTable(BaseModel):
    """What code computed for one spec. Rows are empty if the filter left no rows."""

    spec: ChartSpec
    measure_name: str  # e.g. "sum of Quantity × UnitPrice": every answer names its measure
    rows: list[TotalsRow]


class ChartReply(Reply):
    charts: list[ChartSpec] = Field(description="3 to 6 charts, the most useful first")


ClaimKind = Literal["total", "share", "top"]


class Claim(Reply):
    """One insight sentence that cites a number in a table code computed (ADR-0007, ADR-0015).

    total: the group's value. share: the group's percent of the table's Total row.
    top: the group ranks first by value. Code recomputes `value` from the table.
    """

    kind: ClaimKind
    table: str = Field(description="the table the claim cites, e.g. 'T2'")
    group: str = Field(description="the row label in that table, copied exactly")
    value: str = Field(
        description="the number for this claim exactly as you write it in text, e.g. 64.7 or 4909"
    )
    text: str = Field(description="one sentence; write every number in digits, as in the table")
    answer: bool = Field(description="true if this sentence answers the user's question")


class CheckedClaim(BaseModel):
    """A claim after code recomputed it: kept, or dropped with what code found."""

    claim: Claim
    kept: bool
    found: str  # what code found in the table: the numbers, or what did not match
    notes: list[str] = Field(default_factory=list)  # ⚠ notes: a fix on a column it uses did not run


ToolName = Literal["chart", "sql", "reclean", "cant_do"]


class RouterReply(Reply):
    """The router's pick for one chat message (ADR-0016). Flat: every field is required, and
    [] / '' when the tool does not use it. Fields a tool does not use are cleared (noise); a
    missing needed field fails validation, so Qwen is asked again."""

    tool: ToolName = Field(description="chart, sql, reclean or cant_do")
    chart: list[ChartSpec] = Field(description="tool chart: exactly one chart form; else []")
    sql: str = Field(description="tool sql: one SELECT query over the table data; else ''")
    reason: str = Field(
        description="tool reclean: what must change; tool cant_do: why. One short line; else ''"
    )

    @model_validator(mode="after")
    def _check_fields(self) -> "RouterReply":
        if self.tool == "chart":
            if len(self.chart) != 1:
                raise ValueError("tool chart needs exactly one chart")
            self._clear(sql="", reason="")
        elif self.tool == "sql":
            if not self.sql.strip():
                raise ValueError("tool sql needs sql")
            self._clear(chart=[], reason="")
        else:
            if not self.reason.strip():
                raise ValueError(f"tool {self.tool} needs reason")
            self._clear(chart=[], sql="")
        return self

    def _clear(self, **fields: object) -> None:
        for name, value in fields.items():
            object.__setattr__(self, name, value)


class Turn(BaseModel):
    """One chat message and what was done with it, kept for the next messages (ADR-0016). Both
    texts are cleaned and marked, so they are safe to put in the next prompt."""

    typed: str
    tool: ToolName
    detail: str  # code's words for a chart, Qwen's line for the others


class RedoAsk(BaseModel):
    """What a re-clean would change, for the one question "Redo?". Only what `y` will do: the
    destructive steps it approves, the lossless ones that run alone, and the steps no longer
    planned (rows they dropped before are kept)."""

    pending: list[Pending] = Field(default_factory=list)
    also_runs: list[Operation] = Field(default_factory=list)
    dropped: list[Operation] = Field(default_factory=list)
    # For the app's cards. `keep`: left-out fixes the user can keep, under new ids (K1, ...), with
    # the counts of the first time. `stays`: approved fixes the new plan still has, in words.
    keep: list[Pending] = Field(default_factory=list)
    stays: list[str] = Field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.pending or self.also_runs or self.dropped)


class Redo(BaseModel):
    """A re-clean waiting for its answer (plan rule 9). Summaries and a plan, never rows."""

    inspected: InspectorResult
    plan: CleaningPlan
    impacts: list[Impact]
    kept: list[Decision]  # answers carried over from the old plan, under the new ids
    auto: list[Decision]  # lossless changes code takes on its own
    pending: list[Pending]  # destructive changes, and dismissed issues a step would restore
    ask: RedoAsk
    yes: bool | None = None  # the user's answer; None until asked
    answers: list[Decision] | None = None  # one for each card; None for a plain y/n


class AskReply(Reply):
    """The insight agent's first call: the extra tables it wants, or none."""

    tables: list[ChartSpec] = Field(
        description="up to 3 extra tables (type table) to read before writing; [] if the "
        "tables you have are enough"
    )


class WriteReply(Reply):
    """The insight agent's last call: the claims, answer first."""

    cannot_answer: str = Field(
        description="if the question cannot be answered from the tables: one line why, else ''"
    )
    claims: list[Claim] = Field(
        description="the answer claim first (answer true) if there is a question and it can be "
        "answered, then 3 to 5 findings, strongest first"
    )


class InsightResult(BaseModel):
    """What the insight agent leaves: every table (charts first, then extras), the checked
    claims, and why the question could not be answered, if so."""

    tables: list[TotalsTable]  # T1, T2, ... in this order
    checked: list[CheckedClaim]
    cannot_answer: str = ""


class SavedFollowups(BaseModel):
    """followups.json: the chat answers the user added to a report, in the order added. Each is a
    follow-up folder, written as a posix path relative to the run folder ("followups/1")."""

    folders: list[str]


class SavedInsights(BaseModel):
    """insights.json: what the chart and insight agents left, for the report and the CLI."""

    question: str | None
    charts: int  # the first `charts` tables are the charts; the rest the insight agent asked for
    tables: list[TotalsTable]
    claims: list[CheckedClaim]  # kept and dropped, each with what code found
    cannot_answer: str = ""
    rows_note: str = ""  # said above a SQL answer's rows
