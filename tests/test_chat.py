"""Chat graph: one message is one run of router -> tool (ADR-0016). Qwen is faked throughout.

The table is tests/fixtures/tiny.csv after cleaning (5 rows): HOLDER 12, MUG 10, LANTERN -2,
no name 4, Total 24. Most tests turn the hiding of small groups off (T3 has its own tests).
"""

import json
import warnings
from pathlib import Path

import pytest
from fakes import KEY, FakeSend, config
from langgraph.types import Command

from eda_agent import llm
from eda_agent.approval import approve_all
from eda_agent.graph import build_chat_graph, build_graph, chat_message, chat_start
from eda_agent.llm import CallLimit, LLMError, TooManySteps
from eda_agent.replay import replay_sender
from eda_agent.schemas import RouterReply, SavedInsights, Turn

TINY = Path(__file__).parent / "fixtures" / "tiny.csv"
REPLIES = Path(__file__).parent / "replies" / "tiny"
TOO_MANY = "This took too many steps. Try a simpler question."


@pytest.fixture(autouse=True)
def _show_every_group(no_masking: None) -> None:
    """Toy tables: see test_mask.py for the hiding rule."""


def pipeline_state(run_dir: Path) -> dict:
    """The state of a finished pipeline run on tiny.csv: what a chat starts from."""
    graph = build_graph(config(), replay_sender(REPLIES))
    run = {"configurable": {"thread_id": "pipeline"}}
    graph.invoke({"csv_path": TINY, "run_dir": run_dir, "question": None}, run)
    [interrupt] = graph.get_state(run).tasks[0].interrupts
    from eda_agent.schemas import Pending

    pending = [Pending.model_validate(p) for p in interrupt.value]
    graph.invoke(Command(resume=[d.model_dump() for d in approve_all(pending)]), run)
    return graph.get_state(run).values


def spec(**fields: object) -> dict:
    base = {
        "type": "bar", "by": "Description", "time_step": "", "measure": "Quantity", "times": "",
        "total": "sum", "top": 10, "filter_column": "", "operator": "", "value": "",
        "log_scale": False, "title": "Units sold (Quantity) by Description",
    }  # fmt: skip
    return base | fields


def pick(tool: str, chart: tuple = (), sql: str = "", reason: str = "") -> str:
    return json.dumps({"tool": tool, "chart": list(chart), "sql": sql, "reason": reason})


CHART = pick("chart", (spec(),))
CANT = pick("cant_do", reason="The data has no weather.")
SQL = pick("sql", sql="SELECT 1")
RECLEAN = pick("reclean", reason="needs other cleaning")


def write(value: str = "12", group: str = "HOLDER") -> str:
    claim = {
        "kind": "total", "table": "T1", "group": group, "value": value,
        "text": f"{group} sold {value} units.", "answer": True,
    }  # fmt: skip
    return json.dumps({"cannot_answer": "", "claims": [claim]})


class Chat:
    """A chat on the tiny run: send messages, look at the state and the files."""

    def __init__(self, run_dir: Path, send: FakeSend, thread: str = "chat") -> None:
        self.run_dir = run_dir
        self.send = send
        self.thread = thread
        self.graph = build_chat_graph(config(), send)
        self.start = chat_start(pipeline_state(run_dir))

    def say(self, message: str, thread: str | None = None, first: bool = True) -> dict:
        start = self.start if first else None
        return chat_message(self.graph, thread or self.thread, message, start=start)

    def state(self, thread: str | None = None) -> dict:
        return self.graph.get_state({"configurable": {"thread_id": thread or self.thread}}).values


def files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


# --- the Chart tool ---


def test_a_chart_message_makes_a_follow_up_folder_with_checked_claims_and_a_chart(
    tmp_path: Path,
) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))

    state = chat.say("units by product")

    folder = tmp_path / "followups" / "1"
    assert state["followup"] == folder and state["reply"] == ""
    assert sorted(p.name for p in folder.iterdir()) == [
        "chart.html",
        "insights.json",
        "llm_log.jsonl",
    ]
    saved = SavedInsights.model_validate_json((folder / "insights.json").read_text("utf-8"))
    assert saved.question == "units by product" and saved.charts == 1
    assert [(r.label, r.value) for r in saved.tables[0].rows] == [
        ("HOLDER", 12), ("MUG", 10), ("LANTERN", -2), ("(missing)", 4), ("Total", 24),
    ]  # fmt: skip
    assert [(c.claim.group, c.kept) for c in saved.claims] == [("HOLDER", True)]
    page = (folder / "chart.html").read_text("utf-8")
    assert "plotly" in page and "HOLDER" in page


def test_a_message_costs_one_router_call_and_one_write(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))

    chat.say("units by product")

    assert len(chat.send.calls) == 2


def test_the_insight_write_is_asked_the_message_as_the_question(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))

    chat.say("units by product")

    assert "<question>units by product</question>" in chat.send.calls[1][1]["content"]


def test_the_pipeline_report_is_never_touched(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))
    before = files(tmp_path)

    chat.say("units by product")

    after = files(tmp_path)
    assert {k: v for k, v in after.items() if k != "llm_log.jsonl"} == {
        k: v for k, v in before.items() if k != "llm_log.jsonl"
    }


def test_the_next_message_gets_the_next_folder_and_the_first_stays(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write(), CHART, write()))
    chat.say("units by product")
    first = files(tmp_path / "followups" / "1")

    state = chat.say("again", first=False)

    assert state["followup"] == tmp_path / "followups" / "2"
    assert files(tmp_path / "followups" / "1") == first


def test_a_claim_about_a_hidden_group_is_dropped_in_chat_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("eda_agent.stages.mask.MIN_ROWS", 5)  # the real rule: HOLDER has 1 row
    chat = Chat(tmp_path, FakeSend(CHART, write()))

    chat.say("units by product")

    saved = SavedInsights.model_validate_json(
        (tmp_path / "followups" / "1" / "insights.json").read_text("utf-8")
    )
    assert [c.kept for c in saved.claims] == [False]
    assert "hidden from the AI" in saved.claims[0].found


# --- Can't do, and the tools that are not built yet ---


def test_cant_do_saves_what_was_typed_and_why_and_answers_in_one_line(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CANT))

    state = chat.say("will it rain?")

    assert state["reply"] == "The data has no weather." and state["followup"] is None
    lines = (tmp_path / "cant_do.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(line) for line in lines] == [
        {"typed": "will it rain?", "reason": "The data has no weather."}
    ]
    assert not (tmp_path / "followups").exists()
    assert len(chat.send.calls) == 1


def test_every_cant_do_adds_a_line(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CANT, CANT))
    chat.say("will it rain?")

    chat.say("and tomorrow?", first=False)

    assert len((tmp_path / "cant_do.jsonl").read_text("utf-8").splitlines()) == 2


@pytest.mark.parametrize("answer", [RECLEAN])  # SQL was built in T7: see test_chat_sql.py
def test_a_tool_that_is_not_built_yet_says_so_and_is_not_logged_as_a_cant_do(
    tmp_path: Path, answer: str
) -> None:
    chat = Chat(tmp_path, FakeSend(answer))

    state = chat.say("repeat buyers?")

    assert "not built yet" in state["reply"] and state["followup"] is None
    assert not (tmp_path / "cant_do.jsonl").exists()


# --- memory ---


def test_one_message_after_another_is_not_mixed_up(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write(), CANT))
    chat.say("units by product")

    state = chat.say("will it rain?", first=False)

    assert state["followup"] is None and state["reply"] == "The data has no weather."


def test_the_router_reads_the_messages_before(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write(), CANT))
    chat.say("units by product")

    chat.say("now just France", first=False)

    text = chat.send.calls[2][1]["content"]
    assert "<message>units by product</message> → chart: bar: sum of <col>Quantity</col>" in text
    assert text.endswith("<message>now just France</message>")


def test_only_the_last_five_messages_are_kept(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(*[CANT] * 8))

    for n in range(1, 8):
        state = chat.say(f"question {n}", first=n == 1)

    assert [t.typed for t in state["history"]] == [f"question {n}" for n in range(3, 8)]
    assert all(isinstance(t, Turn) for t in state["history"])


def test_another_chat_starts_with_no_memory(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CANT, CANT))
    chat.say("question one")

    chat.say("question two", thread="another", first=True)

    assert "question one" not in chat.send.calls[1][1]["content"]
    assert chat.state("another")["history"][0].typed == "question two"


def test_what_code_found_about_a_claim_is_never_sent_back_to_qwen(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write(value="13"), CANT))
    chat.say("units by product")  # the claim is dropped: found says 12

    chat.say("will it rain?", first=False)

    text = chat.send.calls[2][1]["content"]
    assert "does not match" not in text and "found 12" not in text and "Found" not in text


def test_the_state_holds_real_objects_and_no_key(tmp_path: Path) -> None:
    chat = Chat(tmp_path, FakeSend(CHART, write()))

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # an unlisted class would warn, or come back as a dict
        chat.say("units by product")
        state = chat.state()

    assert isinstance(state["picked"], RouterReply) and isinstance(state["history"][0], Turn)
    assert KEY not in repr(state)


# --- the cap of 8 calls per message ---


class Inner:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, messages: list[dict], name: str, schema: dict):
        self.calls += 1
        return self.calls


def test_the_cap_is_eight_calls_per_message() -> None:
    assert llm.MAX_CALLS == 8


def test_the_ninth_call_never_reaches_qwen() -> None:
    inner = Inner()
    limited = CallLimit(inner)

    for _ in range(8):
        limited([], "x", {})
    with pytest.raises(TooManySteps) as stop:
        limited([], "x", {})

    assert str(stop.value) == TOO_MANY and isinstance(stop.value, LLMError)
    assert inner.calls == 8


def test_a_reset_starts_a_new_message() -> None:
    inner = Inner()
    limited = CallLimit(inner, limit=2)
    limited([], "x", {})
    limited([], "x", {})

    limited.reset()
    limited([], "x", {})

    assert inner.calls == 3


def test_a_message_that_needs_too_many_calls_stops_and_the_chat_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "MAX_CALLS", 1)  # a chart message needs 2
    chat = Chat(tmp_path, FakeSend(CHART, CANT))

    with pytest.raises(TooManySteps, match="too many steps"):
        chat.say("units by product")
    state = chat.say("will it rain?", first=False)  # starts fresh, gets its own 1 call

    assert state["reply"] == "The data has no weather."
    assert [t.typed for t in state["history"]] == ["will it rain?"]
    assert state["followup"] is None
