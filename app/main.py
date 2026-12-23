"""The app (docs/design.md, ADR-0019): one page, top to bottom. This file only glues Streamlit to
the pipeline: every decision and every piece of text comes from `eda_agent`.

Streamlit reruns this whole script on each click, so the run's state lives in `st.session_state`:
the graph (one per run: its saved-reply or Qwen sender counts calls), the nodes that finished,
the questions waiting for the user. The pipeline starts only from the Run button.
Docs checked: https://docs.streamlit.io/develop/api-reference/execution-flow/st.form,
https://docs.streamlit.io/develop/api-reference/widgets/st.radio (index=None starts empty),
https://docs.langchain.com/oss/python/langgraph/streaming (stream_mode="updates"),
https://docs.langchain.com/oss/python/langgraph/checkpointers (resume with None, durability).
"""

import tempfile
from datetime import datetime
from pathlib import Path
from textwrap import wrap
from uuid import uuid4

import streamlit as st
from langgraph.types import Command
from streamlit.delta_generator import DeltaGenerator

from eda_agent.approval import (
    check_answers,
    describe,
    fix_title,
    impact_line,
    runs_alone,
)
from eda_agent.backend import backend, mode_line
from eda_agent.config import ConfigError
from eda_agent.graph import (
    build_chat_graph,
    build_graph,
    chat_message,
    chat_resume,
    chat_start,
    chat_state,
)
from eda_agent.lines import run_lines
from eda_agent.llm import LLMError, TooManySteps
from eda_agent.schemas import Decision, Pending, RedoAsk, SavedInsights
from eda_agent.stages.before_after import before_after
from eda_agent.stages.draw import PLOTLY_CONFIG, figure
from eda_agent.stages.ingest import IngestError, check_input
from eda_agent.stages.preview import preview, shape
from eda_agent.stages.report import TEMPLATES, followup_view, numbers_view, results_view
from eda_agent.stages.stations import chat_stations, stations
from eda_agent.stages.trail import chat_trail
from eda_agent.steps import PREVIEW, add_followup_step, followup_rows, rows_text

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "online_retail_5k.csv"
PREVIEW_ROWS = 10
BEFORE_AFTER_ROWS = 10
CHAT_WIDTH = 40  # percent of the results' row; the slider changes it
TITLE_CHARS = 30  # a chat chart's title wraps here, or the narrow column cuts it off
# After Run the upload card and the preview are hidden, not removed: a widget that is not drawn
# loses its value, and the file must stay.
FOLD = "<style>.st-key-upload_card, .st-key-preview_card { display: none; }</style>"
STYLE = Path(__file__).with_name("style.css")  # the app only: report.html never has it
State = st.session_state


def piece(name: str, **context: object) -> str:
    """One of the report's own template parts, wrapped in the class its CSS is scoped to."""
    html = TEMPLATES.get_template(f"parts/{name}.html.j2").render(**context)
    return f'<div class="lab part">{html}</div>'


def _reset() -> None:
    for key in (
        "pending", "error", "run_dir", "graph", "send", "config", "chat_graph", "chat_started",
        "turns", "redo", "redo_typed", "added",
    ):  # fmt: skip
        State.pop(key, None)
    State.phase, State.seen = "idle", []


def _new_csv(path: Path, name: str) -> None:
    _reset()
    State.csv_path = path
    State.csv_name = name  # the user's own name for it: an upload is saved as upload.csv


def busy() -> None:
    """Take away what a click could stop a working answer with: any widget click reruns the script.
    The next rerun draws them again."""
    for slot in [newfile, *slots]:
        slot.empty()


def scroll_chat(slot: DeltaGenerator, tag: str) -> None:
    """Bring the newest question to the top of the chat column, which has its own scroll. Not
    scrollIntoView: that would move the whole page. Fixed text; `tag` only makes it new."""
    slot.html(
        f"<script>/* {tag} */ setTimeout(() => {{ const box = document"
        ".querySelector('.st-key-side')"
        "?.parentElement; const asked = box && [...box.querySelectorAll('h3')].pop(); if (asked) "
        "box.scrollTop += asked.getBoundingClientRect().top - box.getBoundingClientRect().top - 8; "
        "}, 300);</script>",
        unsafe_allow_javascript=True,
    )


def _new_file() -> None:
    """The "New file" button (a callback, so it runs before the script): nothing of the last file
    stays, and a new key empties the upload box."""
    State.upload_key = State.get("upload_key", 0) + 1
    _reset()
    for key in ("csv_path", "csv_name", "uploaded"):
        State.pop(key, None)
    State.question = ""  # set, not removed: the browser would keep showing the old text


def stage_upload(data: bytes) -> Path:
    """A copy of the upload under a fixed file name. The folder goes when the next upload
    replaces it, or with the session or the server (TemporaryDirectory's finalizer)."""
    if "stage_dir" in State:
        State.stage_dir.cleanup()
    State.stage_dir = tempfile.TemporaryDirectory(prefix="eda_")
    path = Path(State.stage_dir.name) / "upload.csv"
    path.write_bytes(data)
    return path


def _use_sample() -> None:
    """A callback, so it runs before the script: the upload box is then drawn with a new key,
    which empties it, and cannot go on naming a file the run will not use."""
    State.upload_key = State.get("upload_key", 0) + 1
    _new_csv(SAMPLE, SAMPLE.name)


def scroll_to_map(slot: DeltaGenerator, tag: str) -> None:
    """Bring the station map to the top of the screen. The script is fixed text; `tag` (code-made)
    only makes each script new, or the browser would not run it twice.
    https://docs.streamlit.io/develop/api-reference/text/st.html"""
    slot.html(
        f"<script>/* {tag} */ setTimeout(() => document.querySelector('.stations')"
        "?.scrollIntoView({behavior: 'smooth', block: 'start'}), 300);</script>",
        unsafe_allow_javascript=True,
    )


def advance(graph_input: object, mapbox: DeltaGenerator) -> None:
    """Run the graph until it ends or pauses for the user, lighting the stations as nodes finish."""
    run = {"configurable": {"thread_id": State.run_dir.name}}
    try:
        # A click or a reconnect stops this script at its next st call, leaving the stream where
        # it is. "sync" saves each step before its update arrives, so the next run goes on from
        # it (`advance(None, ...)`) and no step, so no paid call, happens twice.
        with (
            working.container(),
            st.spinner("Working. A Qwen call can take a minute.", show_time=True),
        ):
            for chunk in State.graph.stream(
                graph_input, run, stream_mode="updates", durability="sync"
            ):
                State.seen += [node for node in chunk if node != "__interrupt__"]
                mapbox.html(piece("stations", stations=stations(State.seen)))
        tasks = State.graph.get_state(run).tasks
    except (IngestError, ConfigError, LLMError) as error:
        State.phase, State.error = "error", str(error)
        return
    except Exception as error:  # a crash ends the run too: left "running" it would be retried,
        # and paid for, on every click. The kind only: its text can quote a cell.
        State.phase, State.error = "error", type(error).__name__
        return
    interrupts = tasks[0].interrupts if tasks else ()
    if interrupts:
        State.pending = [Pending.model_validate(p) for p in interrupts[0].value]
        State.phase = "approve"
    else:
        State.phase = "done"


def _record(typed: str, result: dict) -> None:
    """Keep only pointers (folders, a line): every answer is rebuilt from its files."""
    picked = result.get("picked")
    State.turns.append(
        {
            "typed": typed,
            "tool": picked.tool if picked else "",
            "followup": result.get("followup"),
            "attempt": result.get("attempt"),
            "reply": result.get("reply") or "",
            "question": result.get("question"),
        }
    )


def _chat_failed(typed: str, error: Exception) -> None:
    """The chat's own error lines (as the terminal prints them): never the exception's text for
    a crash, which can quote a cell."""
    if isinstance(error, TooManySteps | LLMError):
        line = str(error) if isinstance(error, TooManySteps) else f"Error: {error}"
    else:
        line = f"Error: that message failed ({type(error).__name__}). The chat goes on."
    State.turns.append({"typed": typed, "tool": "", "error": line})
    State.scroll_chat = True


def _run_chat(typed: str, step) -> None:  # noqa: ANN001
    """One chat message or one answer to Redo?, with the terminal chat's rules: `start` goes with
    the first message only and is spent even by a message that fails."""
    graph = State.chat_graph
    thread = State.run_dir.name
    try:
        with st.spinner("Working. A Qwen call can take a minute.", show_time=True):
            result = step(graph, thread)
            if "__interrupt__" in result:  # a re-clean asks "Redo?" before it spends more calls
                State.redo = RedoAsk.model_validate(result["__interrupt__"][0].value)
                State.redo_typed = typed
                State.scroll_chat = True  # "Redo?" must be seen
                return
            State.redo = None
            _record(typed, result)  # inside: a rerun can stop the script as the spinner closes
            State.scroll_chat = True
            if result.get("attempt"):  # new results at the top of the page
                State.jump = result["attempt"].name
    except Exception as error:  # noqa: BLE001  a failed message never ends the chat
        State.redo = None
        _chat_failed(typed, error)


def _add(folder: Path) -> None:
    graph = State.chat_graph
    try:
        State.added = add_followup_step(chat_state(graph, State.run_dir.name), folder)
    except Exception as error:  # the kind only: its text can quote a cell
        State.added = f"Error: adding to the report failed ({type(error).__name__})."


def new_message(message: str) -> None:
    if "chat_graph" not in State:
        State.chat_graph = build_chat_graph(State.config, State.send)
        State.turns = []
    values = State.graph.get_state({"configurable": {"thread_id": State.run_dir.name}}).values
    start = None if State.get("chat_started") else chat_start(values)
    State.chat_started = True
    _run_chat(message, lambda g, t: chat_message(g, t, message, start=start))


def answer_redo(answer: bool | list[Decision]) -> None:
    _run_chat(State.redo_typed, lambda g, t: chat_resume(g, t, answer))


def show_redo(ask: RedoAsk) -> None:
    """One card for each fix the re-clean would add, and one for each it would leave out."""
    covered = {p.operation.model_dump_json(exclude={"issue_id"}) for p in ask.keep}
    st.html(
        piece(
            "redo_head",
            stays=ask.stays,
            also=[describe(o) for o in ask.also_runs],
            replaced=[
                describe(o)
                for o in ask.dropped
                if o.model_dump_json(exclude={"issue_id"}) not in covered
            ],
        )
    )
    asked = [(p, "New", "Apply this fix?") for p in ask.pending]
    asked += [(p, "From your last cleaning", "Keep this fix?") for p in ask.keep]
    key = f"redo_{len(State.turns)}"  # a new key for each re-clean: no old answer is shown
    error = None
    slots.append(asking := st.empty())  # emptied by `busy`: a second click would stop the re-clean
    with asking.container(key="approve_screen"):
        with st.form(key, border=False):
            for p, tag, question in asked:
                with st.container(key=f"fix_{p.issue_id}", border=True):
                    st.html(
                        piece(
                            "fix_head",
                            tag=tag,
                            title=fix_title(p.operation, p.impact),
                            would=impact_line(p.operation, p.impact),
                        )
                    )
                    if tag == "New":
                        st.text(p.explanation)  # Qwen's words: plain text, never markdown
                    else:
                        st.html(piece("redo_note", line="The new plan leaves this out."))
                    st.radio(
                        question,
                        ["Yes", "No"],
                        index=None,
                        horizontal=True,
                        key=f"{key}_{p.issue_id}",
                    )
            yes = st.form_submit_button("Yes, redo the cleaning", type="primary")
        no = st.button("No, keep what I have")
        error = st.empty()
    if yes:
        answers = [State.get(f"{key}_{p.issue_id}") for p, _, _ in asked]
        if None in answers:
            error.error("Answer every fix first.")
            return
        decisions = [
            Decision(issue_id=p.issue_id, approved=a == "Yes", source="you")
            for (p, _, _), a in zip(asked, answers, strict=True)
        ]
    if yes or no:
        busy()  # a re-clean is a run too
        answer_redo(decisions if yes else False)
        st.rerun()


def show_turn(index: int, turn: dict, *, latest: bool) -> None:
    """One chat answer, rebuilt from its folder: its short map, claims, chart or rows, tags."""
    tool = turn["tool"]
    # A failed message drew nothing a map could vouch for: heading only.
    shown = [] if turn.get("error") else chat_stations(tool)
    st.html(piece("chat_head", typed=turn["typed"], stations=shown))
    if turn.get("error"):
        st.text(turn["error"])
        return
    folder = turn["followup"]
    if folder:
        view = followup_view(folder, State.run_dir)
        saved = SavedInsights.model_validate_json((folder / "insights.json").read_text("utf-8"))
        st.html(piece("chat_claims", **view))
        if tool == "chart" and view["div"]:
            chart = figure(view["table"].spec, view["table"], view["form"])
            title = chart.layout.title.text or ""
            chart.update_layout(title_text="<br>".join(wrap(title, TITLE_CHARS)))
            st.plotly_chart(
                chart,
                theme=None,
                width="stretch",
                key=f"chat_chart_{index}",
                config=PLOTLY_CONFIG,
            )
        if tool == "sql":  # the rows are read from the file, never kept in the state
            columns, rows, count = followup_rows(folder)
            st.text(rows_text(columns, [], count, folder / "result.csv").splitlines()[0])
            if saved.rows_note:
                st.text(saved.rows_note)
            st.html(piece("preview", columns=columns, rows=rows[:PREVIEW]))
        st.html(piece("trail_lines", trail=chat_trail(tool, saved)))
        if latest:
            # A callback runs before the script, so the report's download below reads the new
            # file in the same run (on_click docs: https://docs.streamlit.io/develop/api-reference/widgets/st.button).
            slots.append(slot := st.empty())
            slot.button("Add to report", key=f"add_{index}", on_click=_add, args=(folder,))
        if latest and State.get("added"):
            st.text(State.added)
    elif turn.get("attempt"):
        attempt = turn["attempt"]
        st.text("\n".join(run_lines(attempt, attempt / "report.html", turn.get("question"))))
        st.text("The new results are at the top of the page.")
    if turn.get("reply"):
        st.text(turn["reply"])  # code's line, or Qwen's reason: plain text


def asked_heading(typed: str) -> None:
    """A message not answered yet gets its own heading, or what follows it (the spinner, "Redo?")
    reads as part of the answer above."""
    st.html(piece("chat_head", typed=typed, stations=[]))


def show_chat() -> None:
    st.html(piece("chat_heading"))
    for index, turn in enumerate(State.get("turns", [])):
        show_turn(index, turn, latest=index == len(State.turns) - 1)
    if State.get("redo") is not None:
        asked_heading(State.redo_typed)
        show_redo(State.redo)
    pending = st.container()  # above the box: the new question and its spinner show here
    # st.chat_input: https://docs.streamlit.io/develop/api-reference/chat/st.chat_input
    message = st.chat_input("Ask a follow-up", disabled=State.get("redo") is not None)
    if message:
        State.added = ""
        busy()
        with pending:
            asked_heading(message.strip())  # shown while the answer is being made
            new_message(message.strip())
        st.rerun()


def show_side(folder: Path) -> None:
    """The right column: the width slider, the chat and the two downloads."""
    with st.container(key="side"):
        slots.append(slot := st.empty())
        if "chat_width" not in State:  # a widget that was not drawn has lost its value
            State.chat_width = State.get("width", CHAT_WIDTH)
        State.width = slot.slider("Chat width", 30, 55, step=5, format="%d%%", key="chat_width")
        with st.container(key="chat_card", border=True):
            show_chat()
        for label, name, mime in (
            ("Download cleaned.csv", "cleaned.csv", "text/csv"),
            ("Download report.html", "report.html", "text/html"),
        ):
            # on_click="ignore": a click must not rerun the script. Streamlit 1.68:
            # https://docs.streamlit.io/develop/api-reference/widgets/st.download_button
            st.download_button(
                label,
                (folder / name).read_bytes(),
                file_name=name,
                mime=mime,
                on_click="ignore",
                key=f"download_{name}",
                width="stretch",
            )


def latest_cleaning() -> tuple[Path, dict]:
    """The folder and state the results show: the first run's, or after a re-clean the newest
    `attempt_<n>`, which the chat's state then holds."""
    if "chat_graph" in State:
        chat = chat_state(State.chat_graph, State.run_dir.name)
        if chat.get("cleaned") and chat["cleaned"].parent != State.run_dir:
            return chat["cleaned"].parent, chat
    run = {"configurable": {"thread_id": State.run_dir.name}}
    return State.run_dir, State.graph.get_state(run).values


def show_results(folder: Path, values: dict) -> None:
    """The answer, trail, charts with their claims, before and after, downloads: the report's own
    parts (one view for both), with each chart drawn by `st.plotly_chart`. `st.html` would drop
    a chart's script (ADR-0019), so no chart goes through it."""
    insights = SavedInsights.model_validate_json(
        (folder / "insights.json").read_text(encoding="utf-8")
    )
    view = results_view(
        values["question"],
        values["inspected"],
        values["plan"],
        values["decisions"],
        values["cleaning"],
        insights,
    )
    cleaning = values["cleaning"]
    # An attempt folder has no data.parquet: the input stays with the first run.
    changes = before_after(
        folder, BEFORE_AFTER_ROWS, data=State.run_dir / "data.parquet", changed_only=True
    )
    numbers = numbers_view(cleaning, insights, changes.changed_cells)
    with st.container(key="results"):
        st.html(piece("answer", question=values["question"], numbers=numbers, **view))
        st.html(piece("trail", **view))
        st.html(piece("charts_heading"))
        for c in view["charts"]:
            with st.container(key=f"chart_card_{c['n']}", border=True):
                st.html(piece("chart_head", c=c))
                if c["div"]:
                    st.plotly_chart(
                        figure(c["table"].spec, c["table"], c["form"]),
                        theme=None,
                        width="stretch",
                        key=f"chart_{c['n']}",
                        config=PLOTLY_CONFIG,
                    )
                elif not c["note"]:
                    st.text("No rows to draw.")
                st.html(piece("chart_foot", c=c))
        st.html(piece("findings_tail", **view))
        st.html(
            piece(
                "before_after",
                ba=changes,
                rows_before=cleaning.rows_before,
                rows_after=cleaning.rows_after,
            )
        )
        st.html(piece("dropped", **view))


st.set_page_config(page_title="Agentic EDA", layout="wide")
st.html(piece("style"))
st.html(STYLE)
State.setdefault("phase", "idle")
State.setdefault("seen", [])

with st.container(key="topbar", horizontal=True, vertical_alignment="center"):
    bar = st.empty()  # filled once an upload has named the file
    newfile = st.empty()  # filled at the end of a run, so no click can cut a run short
fold = st.empty()
if State.phase != "idle":
    fold.html(FOLD)
mapbox = st.empty()  # one slot, replaced at every update (a container would stack them)
working = st.empty()  # the spinner with its seconds, while the graph runs
top, preview_box = st.container(), st.container()
scroller = st.empty()  # the one script that scrolls to the map after Run
chat_scroller = st.empty()  # and the one that scrolls the chat column to the newest question
just_ran = False
form_box, result_box = st.container(), st.container()
slots: list[DeltaGenerator] = []  # filled by the right column, emptied by `busy`

with top:
    st.html(piece("mode", line=mode_line()))
    with st.container(key="upload_card", border=True):
        st.html(piece("upload_head"))
        upload = st.file_uploader(
            "Choose a CSV",
            type="csv",
            key=f"upload_{State.get('upload_key', 0)}",
            label_visibility="collapsed",
        )
        # file_id, not name and size: a file added again, or edited, is a new upload.
        if upload is not None and State.get("uploaded") != upload.file_id:
            State.uploaded = upload.file_id
            _new_csv(stage_upload(upload.getvalue()), upload.name)
        st.button("Use the sample file", on_click=_use_sample)
        chosen = st.empty()
        question = st.text_input("Your question (optional)", key="question")
        run = st.empty()
    csv_path = State.get("csv_path")
    bar.html(piece("topbar", file=State.get("csv_name")))
    size = None
    if csv_path is not None and State.phase == "idle":
        try:
            size = shape(csv_path)
        except Exception:  # noqa: BLE001  the preview below says why
            pass
    if size:
        chosen.html(
            piece(
                "chosen", file=State.get("csv_name", csv_path.name), rows=size[0], columns=size[1]
            )
        )
    if run.button("Run", type="primary", disabled=csv_path is None or State.phase != "idle"):
        try:
            check_input(csv_path)
            config, send = backend()
            State.run_dir = Path("runs") / f"{datetime.now():%Y-%m-%d_%H%M%S}_{uuid4().hex[:4]}"
            State.run_dir.mkdir(parents=True)
            State.config, State.send = config, send  # the chat continues with this same sender
            State.graph = build_graph(config, send)
            State.phase = "running"
            # Fold, draw the map and bring it to the top of the screen.
            fold.html(FOLD)
            mapbox.html(piece("stations", stations=stations([])))
            scroll_to_map(scroller, State.run_dir.name)
            just_ran = True
            advance(
                {"csv_path": csv_path, "run_dir": State.run_dir, "question": question or None},
                mapbox,
            )
        except (IngestError, ConfigError, LLMError) as error:
            State.phase, State.error = "error", str(error)
            fold.html(FOLD)

if State.phase == "running":  # an earlier run of this script was stopped in the middle
    advance(None, mapbox)

if State.phase != "idle":
    newfile.button("New file", on_click=_new_file)

if csv_path is not None and State.phase == "idle":
    with preview_box, st.container(key="preview_card", border=True):
        try:
            columns, rows = preview(csv_path, PREVIEW_ROWS)
            st.html(piece("preview_head", count=len(rows)))
            numbers = size[2] if size else []
            st.html(piece("preview", columns=columns, rows=rows, numeric=numbers))
        except Exception as error:  # a file DuckDB cannot read as CSV: say so, the run would too
            st.error("This file could not be read as a CSV.")
            st.code(type(error).__name__, language=None)

mapbox.html(
    piece(
        "stations",
        stations=stations(
            State.seen, waiting=State.phase == "approve", finished=State.phase == "done"
        ),
    )
)

if State.phase == "error":
    result_box.error("The run stopped.")
    result_box.code(State.error, language=None, wrap_lines=True)  # plain text: it can quote data

if State.phase == "approve":
    paused = State.graph.get_state({"configurable": {"thread_id": State.run_dir.name}}).values
    alone = runs_alone(paused["plan"], paused["impacts"], paused["inspected"])
    with form_box.container(key="approve_screen"):
        left, side = st.columns([3, 1], gap="medium") if alone else (st.container(), None)
        if side is not None:
            with side, st.container(key="alone", border=True):
                st.html(piece("alone", items=alone))
        with left, st.form("approve", border=False):
            st.html(piece("approve_head", count=len(State.pending)))
            for p in State.pending:
                with st.container(key=f"fix_{p.issue_id}", border=True):
                    tag = "" if p.restore else f"{p.severity.capitalize()} issue"
                    st.html(
                        piece(
                            "fix_head",
                            tag=tag,
                            title=fix_title(p.operation, p.impact),
                            would=impact_line(p.operation, p.impact),
                        )
                    )
                    label = "AI set this aside" if p.restore else "AI suggests"
                    st.html(piece("fix_why", label=label))
                    st.text(p.explanation)  # Qwen's words: plain text, never markdown
                    with st.container(horizontal=True, vertical_alignment="bottom"):
                        st.radio(
                            "Restore and apply?" if p.restore else "Apply this fix?",
                            ["Yes", "No"],
                            index=None,
                            horizontal=True,
                            key=f"answer_{p.issue_id}",
                            label_visibility="visible" if p.restore else "collapsed",
                            width="content",
                        )
                        st.text_input(
                            "Note (optional)",
                            key=f"note_{p.issue_id}",
                            label_visibility="collapsed",
                            placeholder="Note (optional)",
                        )
            with st.container(horizontal=True, horizontal_alignment="right"):
                submitted = st.form_submit_button("Send answers", type="primary")
    if submitted:
        answers = [State.get(f"answer_{p.issue_id}") for p in State.pending]
        if None in answers:
            form_box.error("Answer every fix first.")
        else:
            decisions = [
                Decision(
                    issue_id=p.issue_id,
                    approved=answer == "Yes",
                    note=State.get(f"note_{p.issue_id}", "").strip(),
                    source="you",
                )
                for p, answer in zip(State.pending, answers, strict=True)
            ]
            check_answers(State.pending, decisions)
            State.phase = "running"
            busy()  # the button drawn above: a click now would drop the run
            advance(Command(resume=[d.model_dump() for d in decisions]), mapbox)
            st.rerun()

if State.phase == "done":
    folder, values = latest_cleaning()
    result_box.text(f"Done. The report is {(folder / 'report.html').as_posix()}")
    if folder != State.run_dir:
        result_box.text(
            "These are the re-cleaned results. The first report is still in "
            f"{(State.run_dir / 'report.html').as_posix()}"
        )
    with result_box:
        width = State.get("chat_width", State.get("width", CHAT_WIDTH))
        left, right = st.columns([100 - width, width], gap="medium")
        with left:
            show_results(folder, values)
        with right:
            show_side(folder)
    if State.pop("scroll_chat", False):
        scroll_chat(chat_scroller, f"{State.run_dir.name} {len(State.get('turns', []))}")
    if jump := State.pop("jump", None):
        scroll_to_map(scroller, f"{State.run_dir.name} {jump}")

# Again once the form or the results are under the map: the first scroll had a short page and
# could not bring the map all the way up.
if just_ran:
    scroll_to_map(scroller, f"{State.run_dir.name} shown")
