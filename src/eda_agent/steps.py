"""The pipeline's steps as plain functions: state in, the keys to update out.

No LangGraph here, so the pipeline graph and the chat tools can both call them. Where a
step writes (`out_dir`) and which cleaned table it reads (`cleaned`) are arguments: a
follow-up or a re-clean attempt has its own folder. Config and the Qwen sender are
arguments too, never state: state is checkpointed, and the key must not be stored with it.
"""

import csv
import json
import re
from pathlib import Path
from typing import TypedDict

from eda_agent.agents.chart import order_charts
from eda_agent.agents.insight import write_insights
from eda_agent.agents.inspector import inspect_profile
from eda_agent.agents.planner import plan_operations
from eda_agent.agents.router import MAX_HISTORY, remember, route
from eda_agent.agents.summary import cleaning_notes, unfixed
from eda_agent.approval import (
    PlanChanges,
    check_answers,
    describe,
    plan_changes,
    sort_operations,
)
from eda_agent.config import Config
from eda_agent.llm import Sender
from eda_agent.schemas import (
    CONDITION_OPERATIONS,
    ChartSpec,
    CleaningLog,
    CleaningPlan,
    Decision,
    Flag,
    Impact,
    InsightResult,
    InspectorResult,
    Operation,
    Pending,
    Profile,
    Redo,
    RedoAsk,
    RouterReply,
    SavedFollowups,
    SavedInsights,
    SavedPlan,
    TotalsTable,
    Turn,
)
from eda_agent.stages.always import always_fix
from eda_agent.stages.clean import clean
from eda_agent.stages.draw import chart_page
from eda_agent.stages.impact import measure, same_rows
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import NUMBER_TYPES, profile
from eda_agent.stages.report import report, save_insights, write_plan
from eda_agent.stages.rules import flag
from eda_agent.stages.sql import (
    CANNOT_COUNT,
    MAX_ROWS,
    SqlError,
    picked_rows,
    row_ids,
    run_sql,
    shown_rows,
    sql_table,
)
from eda_agent.stages.tables import totals


class PipelineState(TypedDict):
    """Paths and small summaries only, never the rows (ADR-0004)."""

    csv_path: Path
    run_dir: Path
    question: str | None
    parquet_path: Path
    profile: Profile
    flags: list[Flag]
    inspected: InspectorResult
    plan: CleaningPlan
    impacts: list[Impact]
    decisions: list[Decision]
    cleaning: CleaningLog
    cleaned_profile: Profile
    charts: list[ChartSpec]
    tables: list[TotalsTable]  # one per chart, computed from the cleaned rows
    claims: InsightResult  # every table, the checked claims, and why a question went unanswered
    report_path: Path


class ChatState(TypedDict):
    """What a chat keeps between messages (ADR-0016): the finished run's summaries and the last
    few turns, never rows sent to Qwen. The last six keys belong to one message and are cleared for
    each. `reply` is a line for the user, never rows: a SQL answer's rows stay in the follow-up's
    `result.csv` (`followup_rows` reads them back)."""

    run_dir: Path
    question: str | None
    profile: Profile
    inspected: InspectorResult
    plan: CleaningPlan
    decisions: list[Decision]
    cleaning: CleaningLog
    cleaned_profile: Profile
    cleaned: Path  # the cleaned Parquet file the chat reads
    history: list[Turn]  # the last MAX_HISTORY messages, oldest first
    message: str
    picked: RouterReply | None
    followup: Path | None  # the folder a Chart or SQL message made
    reply: str  # a line for the user when there is no chart
    redo: Redo | None  # a Re-clean message: the new plan, waiting for the user's answer
    attempt: Path | None  # the folder a finished Re-clean wrote


def _log(out_dir: Path) -> Path:
    return out_dir / "llm_log.jsonl"


def _notes(state: PipelineState | ChatState) -> list[str]:
    """What cleaning did, in code's words: the extra lines of both agents' data."""
    return cleaning_notes(
        state["profile"], state["inspected"], state["plan"], state["decisions"], state["cleaning"]
    )


def ingest_step(state: PipelineState, *, out_dir: Path) -> dict:
    return {"parquet_path": ingest(state["csv_path"], out_dir)}


def profile_step(state: PipelineState, *, out_dir: Path) -> dict:
    return {"profile": profile(state["parquet_path"], out_dir)}


def rules_step(state: PipelineState) -> dict:
    return {"flags": flag(state["profile"])}


def inspector_step(state: PipelineState, *, out_dir: Path, config: Config, send: Sender) -> dict:
    inspected = inspect_profile(
        state["profile"],
        state["flags"],
        state["question"],
        config=config,
        log_path=_log(out_dir),
        send=send,
    )
    return {"inspected": inspected}


def planner_step(state: PipelineState, *, out_dir: Path, config: Config, send: Sender) -> dict:
    plan = plan_operations(
        state["profile"],
        state["flags"],
        state["inspected"],
        state["question"],
        config=config,
        log_path=_log(out_dir),
        send=send,
    )
    plan, inspected = always_fix(plan, state["flags"], state["inspected"])
    return {"plan": plan, "inspected": inspected}


def measure_step(state: PipelineState) -> dict:
    return {"impacts": measure(state["parquet_path"], state["plan"])}


def sort_step(state: PipelineState) -> tuple[list[Pending], list[Decision]]:
    """The operations that wait for the user, and the decisions code takes on its own."""
    return sort_operations(state["plan"], state["impacts"], state["inspected"])


def decisions_step(
    state: PipelineState, pending: list[Pending], auto: list[Decision], answers: list[Decision]
) -> dict:
    """One decision per operation, in plan order. Refuses answers that don't fit `pending`."""
    if pending:
        check_answers(pending, answers)
    by_id = {d.issue_id: d for d in [*auto, *answers]}
    return {"decisions": [by_id[op.issue_id] for op in state["plan"].operations]}


def cleaner_step(state: PipelineState, *, out_dir: Path) -> dict:
    """Save plan.json, then clean from what was saved: that file is the contract."""
    path = write_plan(
        out_dir, state["question"], state["plan"], state["impacts"], state["decisions"]
    )
    saved = SavedPlan.model_validate_json(path.read_text(encoding="utf-8"))
    log = clean(state["parquet_path"], saved, out_dir)
    return {
        "cleaning": log,
        "cleaned_profile": profile(out_dir / "cleaned.parquet", out_dir, "profile_clean.json"),
    }


def chart_step(state: PipelineState, *, out_dir: Path, config: Config, send: Sender) -> dict:
    charts = order_charts(
        state["cleaned_profile"],
        state["question"],
        _notes(state),
        config=config,
        log_path=_log(out_dir),
        send=send,
    )
    return {"charts": charts}


def totals_step(state: PipelineState, *, cleaned: Path) -> dict:
    return {"tables": [totals(cleaned, spec) for spec in state["charts"]]}


def insight_step(
    state: PipelineState,
    *,
    cleaned: Path,
    out_dir: Path,
    config: Config,
    send: Sender,
    extra_notes: list[str] | None = None,
) -> dict:
    """Qwen asks and writes; code computes every extra table and checks every claim."""
    result = write_insights(
        state["cleaned_profile"],
        state["question"],
        _notes(state) + (extra_notes or []),
        state["tables"],
        cleaned,
        config=config,
        log_path=_log(out_dir),
        send=send,
        unfixed=unfixed(
            state["plan"], state["decisions"], state["cleaning"], inspected=state["inspected"]
        ),
    )
    save_insights(out_dir, state["question"], len(state["tables"]), result)
    return {"claims": result}


def report_step(state: PipelineState, *, out_dir: Path) -> dict:
    """Show what insights.json holds: that file is the contract, as plan.json is."""
    saved = (out_dir / "insights.json").read_text(encoding="utf-8")
    return {
        "report_path": report(
            state["profile"],
            out_dir,
            question=state["question"],
            inspected=state["inspected"],
            plan=state["plan"],
            impacts=state["impacts"],
            decisions=state["decisions"],
            insights=SavedInsights.model_validate_json(saved),
            cleaning=state["cleaning"],
            cleaned_profile=state["cleaned_profile"],
        )
    }


# --- chat: one message = a router step, then one tool step (ADR-0016) ---


def route_step(state: ChatState, *, config: Config, send: Sender) -> dict:
    return {"picked": _route(state, config, send)}


def _route(
    state: ChatState, config: Config, send: Sender, failed: tuple[str, str] | None = None
) -> RouterReply:
    return route(
        state["cleaned_profile"],
        state["question"],
        _notes(state),
        state["history"],
        state["message"],
        config=config,
        log_path=_log(state["run_dir"]),
        send=send,
        failed=failed,
    )


def _kept(state: ChatState, picked: RouterReply | None = None) -> list[Turn]:
    """The history with this message added. Only `remember` makes a Turn: it cleans the texts."""
    turn = remember(state["message"], picked or state["picked"], state["cleaned_profile"])
    return [*state["history"], turn][-MAX_HISTORY:]


def chart_tool_step(state: ChatState, *, config: Config, send: Sender) -> dict:
    """The Chart tool: totals for the form, one insight write on that one table, and a chart.

    Everything goes in a new folder, `followups/<n>`: the first report is never overwritten.
    """
    spec = state["picked"].chart[0]
    out_dir = _next_followup(state["run_dir"])
    step: dict = {**state, "question": state["message"], "charts": [spec]}
    step |= totals_step(step, cleaned=state["cleaned"])
    step |= insight_step(
        step,
        cleaned=state["cleaned"],
        out_dir=out_dir,
        config=config.model_copy(update={"insight_calls": 1}),  # no ask: write only
        send=send,
    )
    (out_dir / "chart.html").write_text(chart_page(spec, step["tables"][0]), encoding="utf-8")
    return {"followup": out_dir, "reply": "", "history": _kept(state)}


def _next_followup(run_dir: Path) -> Path:
    """The next free `followups/<n>`, made now. It fails rather than reuse a folder."""
    base = run_dir / "followups"
    base.mkdir(exist_ok=True)
    taken = [int(p.name) for p in base.iterdir() if p.name.isdigit()]
    folder = base / str(max(taken, default=0) + 1)
    folder.mkdir()
    return folder


def cant_do_step(state: ChatState) -> dict:
    """Can't do: say why in one line, and save it, so real use shows which tool to build next."""
    reason = _save_cant_do(state, state["picked"].reason)
    return {"followup": None, "reply": reason, "history": _kept(state)}


def _save_cant_do(state: ChatState, reason: str) -> str:
    reason = " ".join(reason.split())
    line = json.dumps({"typed": state["message"], "reason": reason}, ensure_ascii=False)
    with (state["run_dir"] / "cant_do.jsonl").open("a", encoding="utf-8") as log:
        log.write(line + "\n")
    return reason


SQL_NOTE = (
    "T1 is the rows your SQL query picked, counted by code: its Total is how many rows came "
    "back (one for each customer, order, and so on, as you chose them). The rows themselves "
    "are never shown to you. Write at most one claim, about the Total. The Total is the only "
    'number you may write: say any condition in words ("two or more invoices", not "2 or more").'
)
# A SQL answer's cells are read back from result.csv, and a cell may pass csv's 131,072 limit.
# The largest value every platform takes: https://docs.python.org/3/library/csv.html#csv.field_size_limit
csv.field_size_limit(2**31 - 1)
COUNTS_NOTE = (
    "The values in this table come from the AI's query. Code checked how many rows it lists, "
    "not what each row says."
)
PREVIEW = 10  # rows of a SQL result printed for the user; all of them go to result.csv


def sql_tool_step(state: ChatState, *, config: Config, send: Sender) -> dict:
    """The SQL tool (ADR-0017): run Qwen's query locked down, then count what it picked.

    A query that fails gets one retry with the error line; a second failure is a Can't do. A result
    that only picks rows (`file_row_number`) becomes a table of real rows that code counts, and
    Qwen writes about it; any other result is shown to the user and never to Qwen.
    """
    cleaned = state["cleaned"]
    picked = state["picked"]
    try:
        result = run_sql(cleaned, picked.sql)
    except SqlError as error:  # one retry, with the line that says why
        retry = _route(state, config, send, failed=(picked.sql, str(error)))
        if retry.tool != "sql":
            return _sql_gave_up(state, str(error))
        picked = retry
        try:
            result = run_sql(cleaned, picked.sql)
        except SqlError as second:
            return _sql_gave_up(state, str(second))

    out_dir = _next_followup(state["run_dir"])
    ids = row_ids(result)
    if ids is None:  # code cannot count the rows behind it: nothing for Qwen to read
        table, columns, rows = (
            sql_table(len(result.rows), counted=False),
            result.columns,
            result.rows,
        )
        insights = InsightResult(tables=[table], checked=[], cannot_answer=CANNOT_COUNT)
        save_insights(out_dir, state["message"], 1, insights)
        in_all = len(rows)
    else:
        found = picked_rows(cleaned, ids, MAX_ROWS)
        columns, rows, in_all = found.columns, found.rows, found.count
        shown = shown_rows(result)
        # One line for each row code found, or the rows themselves (an id that is no row).
        if shown and len(shown[1]) == in_all:
            columns, rows = shown
        step: dict = {
            **state,
            "question": state["message"],
            "tables": [sql_table(in_all, counted=True)],
        }
        insight_step(
            step,
            cleaned=cleaned,
            out_dir=out_dir,
            config=config.model_copy(update={"insight_calls": 1}),  # no ask: write only
            send=send,
            extra_notes=[SQL_NOTE],
        )
        path = out_dir / "insights.json"
        saved = SavedInsights.model_validate_json(path.read_text(encoding="utf-8"))
        changes = {}
        if columns != found.columns:
            changes["rows_note"] = COUNTS_NOTE
        # Qwen never sees the rows, so it may say it cannot name them: the table does that.
        if rows:
            changes["cannot_answer"] = ""
        noted = saved.model_copy(update=changes)
        path.write_text(noted.model_dump_json(indent=2), encoding="utf-8")
    _write_csv(out_dir / "result.csv", columns, rows[:MAX_ROWS])
    # No row goes into the chat state: they are in result.csv, and `followup_rows` reads them.
    return {"picked": picked, "followup": out_dir, "reply": "", "history": _kept(state, picked)}


def _sql_gave_up(state: ChatState, problem: str) -> dict:
    """The query did not run, even after one retry. Code's line only, never Qwen's words."""
    reason = _save_cant_do(state, f"I could not run a query for that: {problem}")
    gave_up = RouterReply(tool="cant_do", chart=[], sql="", reason=reason)
    return {"picked": gave_up, "followup": None, "reply": reason, "history": _kept(state, gave_up)}


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _defused(cell: object) -> object:
    """A text cell that a spreadsheet would run as a formula gets a leading quote. Numbers stay."""
    if isinstance(cell, str) and cell.startswith(_FORMULA_START):
        return "'" + cell
    return cell


def _write_csv(path: Path, columns: list[str], rows: list[tuple]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([_defused(column) for column in columns])
        writer.writerows([_defused(cell) for cell in row] for row in rows)


def followup_rows(folder: Path) -> tuple[list[str], list[tuple[str, ...]], int]:
    """The rows of a SQL answer, read back from `result.csv`, and how many rows the query picked
    (the Total row of `insights.json`: the csv may hold fewer). Text, as the csv holds it, except
    that the quote `_defused` put in front of a formula-like cell is taken off again."""
    with (folder / "result.csv").open(encoding="utf-8", newline="") as file:
        table = list(csv.reader(file))
    rows = [tuple(_refused(cell) for cell in row) for row in table[1:]]
    saved = SavedInsights.model_validate_json((folder / "insights.json").read_text("utf-8"))
    return table[0], rows, int(saved.tables[0].rows[0].value or 0)


def _refused(cell: str) -> str:
    """Undo `_defused`: a leading quote before a formula start character."""
    if cell.startswith("'") and cell[1:].startswith(_FORMULA_START):
        return cell[1:]
    return cell


def rows_text(columns: list[str], rows: list[tuple], in_all: int, saved: Path) -> str:
    """The first rows as plain lines for the terminal, and where all of them are."""

    def cell(value: object) -> str:
        text = "" if value is None else "".join(c if c.isprintable() else " " for c in str(value))
        return text if len(text) <= 40 else text[:39] + "…"

    unit = "row" if in_all == 1 else "rows"
    head = f"{in_all:,} {unit}" + (f" (first {PREVIEW})" if in_all > PREVIEW else "")
    lines = [f"{head}, all in {saved.as_posix()}", " | ".join(columns)]
    lines += [" | ".join(cell(v) for v in row) for row in rows[:PREVIEW]]
    return "\n".join(lines)


QUESTION_WORDS = (
    "which", "what", "how", "who", "when", "where", "why",
    "is", "are", "do", "does", "did", "can", "could", "show", "list", "compare",
)  # fmt: skip


def is_question(message: str) -> bool:
    """A question has a `?` or starts with a question word ("what's" counts, "can't" does not)."""
    first = re.match(r"\s*([a-z'’]*)", message.lower()).group(1)
    return "?" in message or first.removesuffix("'s").removesuffix("’s") in QUESTION_WORDS


def reclean_plan_step(state: ChatState, *, config: Config, send: Sender) -> dict:
    """Re-clean, part 1 (plan rule 9): inspector and planner run again with the new message as the
    question, and code compares the new plan with the one the chat is reading.

    No pause here: the pause is its own node, because a node runs again from its first line when
    it resumes, and Qwen must not be called twice (ADR-0004).
    """
    run_dir, question = state["run_dir"], state["message"]
    step: dict = {**state, "question": question, "parquet_path": run_dir / "data.parquet"}
    step["flags"] = flag(state["profile"])  # the input's flags: the profile is the input's
    step |= inspector_step(step, out_dir=run_dir, config=config, send=send)
    step |= planner_step(step, out_dir=run_dir, config=config, send=send)
    step |= measure_step(step)
    # The plan the chat is reading is the one next to its cleaned file: the first run's, or the
    # last re-clean's.
    old = SavedPlan.model_validate_json(
        (state["cleaned"].parent / "plan.json").read_text(encoding="utf-8")
    )
    numbers = {c.name for c in state["profile"].columns if c.dtype in NUMBER_TYPES}
    changes = plan_changes(old.operations, step["plan"], step["impacts"], numbers)
    changes = _same_rows_keep_their_yes(changes, old, step["parquet_path"])
    pending, auto = sort_operations(
        CleaningPlan(operations=changes.changed), step["impacts"], step["inspected"]
    )
    runs_alone = {d.issue_id for d in auto}
    # A step that never ran (not approved, or undone) is no change to list. `cleaning` belongs to
    # the same folder as the plan.json read above, so the old ids match.
    ran = {o.issue_id for o in state["cleaning"].operations if o.status == "applied"}
    dropped = [o for o in changes.dropped if o.issue_id in ran]
    approved = {d.issue_id for d in changes.kept if d.approved}
    ask = RedoAsk(
        pending=[p for p in pending if not p.restore],  # y never restores a dismissed issue
        also_runs=[o for o in changes.changed if o.issue_id in runs_alone],
        dropped=dropped,
        keep=_left_out(dropped, changes.changed, old),
        stays=[describe(o) for o in step["plan"].operations if o.issue_id in approved],
    )
    redo = Redo(
        inspected=step["inspected"],
        plan=step["plan"],
        impacts=step["impacts"],
        kept=changes.kept,
        auto=auto,
        pending=pending,
        ask=ask,
    )
    return {"redo": redo}


def _same_rows_keep_their_yes(changes: PlanChanges, old: SavedPlan, data: Path) -> PlanChanges:
    """A new condition that hits exactly the rows an approved old one hit is the same fix in other
    words ("wind < 0" for "wind < -0.0001"): it keeps the yes. One to one, after the exact matches
    of `plan_changes`. An old no is asked again."""
    lines = {line.operation.issue_id: line for line in old.operations}
    changed, dropped, kept = [], list(changes.dropped), list(changes.kept)
    for new in changes.changed:
        match = next(
            (
                o
                for o in dropped
                if new.op in CONDITION_OPERATIONS
                and (o.op, o.column) == (new.op, new.column)
                and lines[o.issue_id].decision.approved
                and same_rows(data, o, new)
            ),
            None,
        )
        if match is None:
            changed.append(new)
            continue
        dropped.remove(match)
        decision = lines[match.issue_id].decision
        kept.append(decision.model_copy(update={"issue_id": new.issue_id}))
    return PlanChanges(kept, changed, dropped)


def _left_out(dropped: list[Operation], changed: list[Operation], old: SavedPlan) -> list[Pending]:
    """The left-out fixes that can still be kept. One the new plan replaces (same operation on the
    same column, another setting) cannot: the two would run on top of each other. The counts are the
    old plan's, measured on the same input. New ids, because the new plan uses I1, I2... again."""
    lines = {line.operation.issue_id: line for line in old.operations}
    # Two conditions on one column can both run; any other operation is one setting per column.
    replaced = {(o.op, o.column) for o in changed if o.op not in CONDITION_OPERATIONS}
    out: list[Pending] = []
    for operation in dropped:
        if (operation.op, operation.column) in replaced:
            continue
        new_id = f"K{len(out) + 1}"
        impact = lines[operation.issue_id].impact
        out.append(
            Pending(
                issue_id=new_id,
                operation=operation.model_copy(update={"issue_id": new_id}),
                impact=impact.model_copy(update={"issue_id": new_id}),
                severity="",
                explanation="",
                restore=False,
            )
        )
    return out


def redo_changes_nothing(redo: Redo) -> bool:
    """Card answers that leave the cleaning as it is: no new fix, every left-out one kept."""
    said = {a.issue_id: a.approved for a in redo.answers or []}
    return (
        not redo.ask.also_runs
        and not any(said[p.issue_id] for p in redo.ask.pending)
        and len(redo.ask.keep) == len(redo.ask.dropped)
        and all(said[p.issue_id] for p in redo.ask.keep)
    )


def reclean_run_step(state: ChatState, *, config: Config, send: Sender) -> dict:
    """Re-clean, part 2, after the user said y: clean from the input into `attempt_<n>`, then
    chart, totals, insight and report, as in the first run. The first report is never touched.

    The chat then reads the new cleaning: these keys are replaced. One insight write (no ask) keeps
    the message to 5 Qwen calls with the router's.
    """
    redo = state["redo"]
    out_dir = _next_attempt(state["run_dir"])
    # An instruction ("empty the cells above 15") is not something to answer: the answer stays
    # about the question from before.
    question = state["message"] if is_question(state["message"]) else state["question"]
    step: dict = {
        **state,
        "question": question,
        "parquet_path": state["run_dir"] / "data.parquet",
        "inspected": redo.inspected,
        "plan": redo.plan,
        "impacts": redo.impacts,
    }
    # `y` approves what was proposed and restores nothing, like `--yes`; it is the user's answer.
    # With cards, each fix has its own answer, and a kept left-out fix joins the plan again.
    said = {a.issue_id: a for a in redo.answers or []}
    answers = [
        said.get(p.issue_id) or Decision(issue_id=p.issue_id, approved=not p.restore, source="you")
        for p in redo.pending
    ]
    kept = [p for p in redo.ask.keep if p.issue_id in said and said[p.issue_id].approved]
    if kept:
        operations = [*redo.plan.operations, *(p.operation for p in kept)]
        step["plan"] = redo.plan.model_copy(update={"operations": operations})
        step["impacts"] = [*redo.impacts, *(p.impact for p in kept)]
    before = [*redo.kept, *redo.auto, *(said[p.issue_id] for p in kept)]
    step |= decisions_step(step, redo.pending, before, answers)
    step |= cleaner_step(step, out_dir=out_dir)
    cleaned = out_dir / "cleaned.parquet"
    step |= chart_step(step, out_dir=out_dir, config=config, send=send)
    step |= totals_step(step, cleaned=cleaned)
    step |= insight_step(
        step,
        cleaned=cleaned,
        out_dir=out_dir,
        config=config.model_copy(update={"insight_calls": 1}),  # no ask: write only
        send=send,
    )
    step |= report_step(step, out_dir=out_dir)
    return {
        "inspected": step["inspected"],
        "plan": step["plan"],
        "decisions": step["decisions"],
        "cleaning": step["cleaning"],
        "cleaned_profile": step["cleaned_profile"],
        "cleaned": cleaned,
        "question": question,
        "attempt": out_dir,
        "followup": None,
        "reply": "",
        "history": _kept(state),
    }


def _next_attempt(run_dir: Path) -> Path:
    """The next free `attempt_<n>`, made now. It fails rather than reuse a folder."""
    taken = [
        int(p.name.removeprefix("attempt_"))
        for p in run_dir.glob("attempt_*")
        if p.name.removeprefix("attempt_").isdigit()
    ]
    folder = run_dir / f"attempt_{max(taken, default=0) + 1}"
    folder.mkdir()
    return folder


def redo_skip_step(state: ChatState) -> dict:
    """Re-clean ends here: nothing to change, or the user said n. The cleaning stays as it was."""
    if state["redo"].ask.empty:
        reply = "The current cleaning already fits this question: nothing was redone."
    else:
        reply = "Nothing was redone. Your cleaning and report stay as they were."
    return {"followup": None, "attempt": None, "reply": reply, "history": _kept(state)}


def add_followup_step(state: ChatState, folder: Path) -> str:
    """`add`: put one chat answer into the report the chat reads, and say so in one line.

    That report is the run folder's, or the last re-clean's `attempt_<n>/`. The report is
    rendered again with a Follow-ups section; `followups.json` next to it lists the answers added.
    Plain code, no Qwen. Everything else comes from the files and the state of that cleaning.
    """
    report_dir = state["cleaned"].parent
    name = folder.relative_to(state["run_dir"]).as_posix()
    listed = report_dir / "followups.json"
    folders = (
        SavedFollowups.model_validate_json(listed.read_text(encoding="utf-8")).folders
        if listed.is_file()
        else []
    )
    if name in folders:
        return "Already in the report."
    folders = [*folders, name]
    plan = SavedPlan.model_validate_json((report_dir / "plan.json").read_text(encoding="utf-8"))
    insights = SavedInsights.model_validate_json(
        (report_dir / "insights.json").read_text(encoding="utf-8")
    )
    path = report(
        state["profile"],
        report_dir,
        question=state["question"],
        inspected=state["inspected"],
        plan=state["plan"],
        impacts=[line.impact for line in plan.operations],
        decisions=state["decisions"],
        insights=insights,
        cleaning=state["cleaning"],
        cleaned_profile=state["cleaned_profile"],
        followups=[state["run_dir"] / f for f in folders],
    )
    listed.write_text(SavedFollowups(folders=folders).model_dump_json(indent=2), encoding="utf-8")
    plural = "" if len(folders) == 1 else "s"
    return f"Added to the report: {path.as_posix()} ({len(folders)} follow-up{plural})"
