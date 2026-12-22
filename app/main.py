"""The app (docs/design.md, ADR-0019): one page, top to bottom. This file only glues Streamlit to
the pipeline: every decision and every piece of text comes from `eda_agent`.

Streamlit reruns this whole script on each click, so the run's state lives in `st.session_state`:
the graph (one per run: its saved-reply or Qwen sender counts calls), the nodes that finished,
the questions waiting for the user. The pipeline starts only from the Run button.
Docs checked: https://docs.streamlit.io/develop/api-reference/execution-flow/st.form,
https://docs.streamlit.io/develop/api-reference/widgets/st.radio (index=None starts empty),
https://docs.langchain.com/oss/python/langgraph/streaming (stream_mode="updates").
"""

import tempfile
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import streamlit as st
from langgraph.types import Command
from streamlit.delta_generator import DeltaGenerator

from eda_agent.approval import action_text, check_answers
from eda_agent.backend import backend
from eda_agent.config import ConfigError
from eda_agent.graph import build_graph
from eda_agent.llm import LLMError
from eda_agent.schemas import Decision, Pending, SavedInsights
from eda_agent.stages.before_after import before_after
from eda_agent.stages.draw import figure
from eda_agent.stages.ingest import IngestError, check_input
from eda_agent.stages.preview import preview
from eda_agent.stages.report import TEMPLATES, results_view
from eda_agent.stages.stations import stations

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "online_retail_5k.csv"
PREVIEW_ROWS = 10
BEFORE_AFTER_ROWS = 10
State = st.session_state


def piece(name: str, **context: object) -> str:
    """One of the report's own template parts, wrapped in the class its CSS is scoped to."""
    html = TEMPLATES.get_template(f"parts/{name}.html.j2").render(**context)
    return f'<div class="lab part">{html}</div>'


def _reset() -> None:
    for key in ("pending", "error", "run_dir", "graph"):
        State.pop(key, None)
    State.phase, State.seen = "idle", []


def _new_csv(path: Path) -> None:
    _reset()
    State.csv_path = path


def advance(graph_input: object, mapbox: DeltaGenerator) -> None:
    """Run the graph until it ends or pauses for the user, lighting the stations as nodes finish."""
    run = {"configurable": {"thread_id": State.run_dir.name}}
    try:
        for chunk in State.graph.stream(graph_input, run, stream_mode="updates"):
            State.seen += [node for node in chunk if node != "__interrupt__"]
            mapbox.html(piece("stations", stations=stations(State.seen)))
        tasks = State.graph.get_state(run).tasks
    except (IngestError, ConfigError, LLMError) as error:
        State.phase, State.error = "error", str(error)
        return
    interrupts = tasks[0].interrupts if tasks else ()
    if interrupts:
        State.pending = [Pending.model_validate(p) for p in interrupts[0].value]
        State.phase = "approve"
    else:
        State.phase = "done"


def show_results() -> None:
    """The answer, trail, charts with their claims, before and after, downloads: the report's own
    parts (one view for both), with each chart drawn by `st.plotly_chart`. `st.html` would drop
    a chart's script (ADR-0019), so no chart goes through it."""
    run = {"configurable": {"thread_id": State.run_dir.name}}
    values = State.graph.get_state(run).values
    insights = SavedInsights.model_validate_json(
        (State.run_dir / "insights.json").read_text(encoding="utf-8")
    )
    view = results_view(
        values["question"],
        values["inspected"],
        values["plan"],
        values["decisions"],
        values["cleaning"],
        insights,
    )
    st.html(piece("answer", question=values["question"], **view))
    st.html(piece("trail", **view))
    st.html(piece("charts_heading"))
    for c in view["charts"]:
        st.html(piece("chart_head", c=c))
        if c["div"]:
            st.plotly_chart(
                figure(c["table"].spec, c["table"], c["form"]),
                theme=None,
                width="stretch",
                key=f"chart_{c['n']}",
            )
        elif not c["note"]:
            st.text("No rows to draw.")
        st.html(piece("chart_foot", c=c))
    st.html(piece("findings_tail", **view))
    cleaning = values["cleaning"]
    st.html(
        piece(
            "before_after",
            ba=before_after(State.run_dir, BEFORE_AFTER_ROWS, changed_only=True),
            rows_before=cleaning.rows_before,
            rows_after=cleaning.rows_after,
        )
    )
    st.html(piece("dropped", **view))
    for label, name, mime in (
        ("Download cleaned.csv", "cleaned.csv", "text/csv"),
        ("Download report.html", "report.html", "text/html"),
    ):
        # on_click="ignore": a click must not rerun the script. Streamlit 1.68's download_button.
        st.download_button(
            label,
            (State.run_dir / name).read_bytes(),
            file_name=name,
            mime=mime,
            on_click="ignore",
            key=f"download_{name}",
        )


st.set_page_config(page_title="Agentic EDA", layout="centered")
st.html(piece("style"))
State.setdefault("phase", "idle")
State.setdefault("seen", [])

top, preview_box = st.container(), st.container()
mapbox = st.empty()  # one slot, replaced at every update (a container would stack them)
form_box, result_box = st.container(), st.container()

with top:
    st.html('<div class="lab"><h1>Agentic EDA</h1></div>')
    upload = st.file_uploader("Choose a CSV", type="csv")
    if upload is not None and State.get("uploaded") != (upload.name, upload.size):
        State.stage = Path(tempfile.mkdtemp(prefix="eda_")) / "upload.csv"  # a fixed file name
        State.stage.write_bytes(upload.getvalue())
        State.uploaded = (upload.name, upload.size)
        _new_csv(State.stage)
    if st.button("Use the sample file"):
        _new_csv(SAMPLE)
    question = st.text_input("Your question (optional)")
    csv_path = State.get("csv_path")
    if st.button("Run", type="primary", disabled=csv_path is None or State.phase != "idle"):
        try:
            check_input(csv_path)
            config, send = backend()
            State.run_dir = Path("runs") / f"{datetime.now():%Y-%m-%d_%H%M%S}_{uuid4().hex[:4]}"
            State.run_dir.mkdir(parents=True)
            State.graph = build_graph(config, send)
            State.phase = "running"
            advance(
                {"csv_path": csv_path, "run_dir": State.run_dir, "question": question or None},
                mapbox,
            )
        except (IngestError, ConfigError, LLMError) as error:
            State.phase, State.error = "error", str(error)

if csv_path is not None:
    try:
        columns, rows = preview(csv_path, PREVIEW_ROWS)
        preview_box.html(piece("preview", columns=columns, rows=rows))
    except Exception as error:  # a file DuckDB cannot read as CSV: say so, the run would too
        preview_box.error("This file could not be read as a CSV.")
        preview_box.code(type(error).__name__)

if State.phase != "idle":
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
    result_box.code(State.error)  # plain text: an error line can quote the data

if State.phase == "approve":
    with form_box.form("approve", border=False):
        st.text("These fixes need your answer. A fix is never applied without a yes.")
        for p in State.pending:
            heading = f"{p.issue_id} dismissed" if p.restore else f"{p.issue_id} {p.severity}"
            st.text(f"{heading}: {p.explanation}")  # Qwen's words: plain text, never markdown
            st.text(action_text(p))
            st.radio(
                "Restore and apply?" if p.restore else "Apply this fix?",
                ["Yes", "No"],
                index=None,
                horizontal=True,
                key=f"answer_{p.issue_id}",
            )
            st.text_input("Note (optional)", key=f"note_{p.issue_id}")
        submitted = st.form_submit_button("Approve fixes", type="primary")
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
            advance(Command(resume=[d.model_dump() for d in decisions]), mapbox)
            st.rerun()

if State.phase == "done":
    result_box.text(f"Done. The report is {(State.run_dir / 'report.html').as_posix()}")
    with result_box:
        show_results()
