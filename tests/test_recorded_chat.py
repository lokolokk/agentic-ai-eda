"""Checkpoint B, replayed free: the chat recorded from real Qwen on the sample (test_live_chat.py).

The numbers below are plain DuckDB on the cleaned rows (4,921 of the 5,000), checked by hand:
- money spent (Quantity x UnitPrice) by country: United Kingdom 97,878.97 (96.06%), Norway
  1,919.14, France 855.86, EIRE 570.38, Germany 122.18; Netherlands has 2 rows, so Qwen was never
  shown it;
- 33 customers with a CustomerID have more than one invoice;
- the re-clean drops the 1,205 rows with no CustomerID (24.1% of 5,000): 3,716 rows are left, all
  in December 2010, 88,881.23 spent. Customer 15061 spent 9,407.34 and customer 17850 has 297 lines;
  the United Kingdom is 95.48% of the money and the customers outside the top 10 are 57.89%.
If a prompt or the data changes, replay says "stale": re-record with pytest -m live.
"""

from pathlib import Path

import pytest
from fakes import config

from eda_agent.approval import approve_all
from eda_agent.graph import (
    build_chat_graph,
    chat_message,
    chat_resume,
    chat_start,
    run_pipeline_state,
)
from eda_agent.replay import replay_sender
from eda_agent.schemas import RedoAsk, SavedInsights

ROOT = Path(__file__).parent
RECORDED = ROOT / "replies" / "recorded" / "sample_chat"
SAMPLE = ROOT.parent / "samples" / "online_retail_5k.csv"
MESSAGES = (
    "which countries buy the most?",
    "which customers bought on more than one invoice?",
    "which customers will leave?",
)


@pytest.fixture(scope="module")
def chat(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """The recorded chat, played once: the run folder, each message's state and Qwen calls."""
    run_dir = tmp_path_factory.mktemp("run")
    calls: list[str] = []
    replay = replay_sender(RECORDED)

    def send(messages: list[dict], name: str, schema: dict):
        calls.append(name)
        return replay(messages, name, schema)

    state = run_pipeline_state(SAMPLE, run_dir, config=config(), decide=approve_all, send=send)
    graph = build_chat_graph(config(), send)
    start: dict | None = chat_start(state)
    played = []
    for message in MESSAGES:
        before = len(calls)
        result = chat_message(graph, "recorded", message, start=start)
        start = None
        asked = None
        while "__interrupt__" in result:
            asked = RedoAsk.model_validate(result["__interrupt__"][0].value)
            result = chat_resume(graph, "recorded", True)
        played.append({"result": result, "asked": asked, "calls": len(calls) - before})
    return {"run_dir": run_dir, "played": played}


def claims(folder: Path) -> list[tuple[str, str, bool]]:
    saved = SavedInsights.model_validate_json((folder / "insights.json").read_text("utf-8"))
    return [(c.claim.group, c.claim.value, c.kept) for c in saved.claims]


def test_the_router_picks_chart_then_sql_then_reclean(chat: dict) -> None:
    tools = [p["result"]["history"][-1].tool for p in chat["played"]]

    assert tools == ["chart", "sql", "reclean"]


def test_the_chart_answer_is_checked_and_the_hidden_group_is_never_claimed(chat: dict) -> None:
    folder = chat["played"][0]["result"]["followup"]

    found = claims(folder)

    assert all(kept for *_, kept in found)
    assert {(g, v) for g, v, _ in found} >= {
        ("United Kingdom", "97878.97"), ("United Kingdom", "96.06"), ("Norway", "1919.14"),
        ("France", "855.86"), ("EIRE", "570.38"), ("Germany", "122.18"),
    }  # fmt: skip
    assert "Netherlands" not in {g for g, _, _ in found}  # 2 rows: hidden from Qwen


def test_the_sql_answer_is_the_count_code_made(chat: dict) -> None:
    folder = chat["played"][1]["result"]["followup"]
    saved = SavedInsights.model_validate_json((folder / "insights.json").read_text("utf-8"))

    assert [(r.label, r.value, r.n) for r in saved.tables[0].rows] == [("Total", 33, 33)]
    assert claims(folder) == [("Total", "33", True)]
    assert len((folder / "result.csv").read_text("utf-8").splitlines()) == 34  # header + 33


def test_the_re_clean_asks_to_drop_the_rows_with_no_customer_and_keeps_the_old_answers(
    chat: dict,
) -> None:
    played = chat["played"][2]
    attempt = played["result"]["attempt"]

    ask = played["asked"]
    assert [
        (p.operation.op, p.operation.column, p.impact.count, p.impact.pct) for p in ask.pending
    ] == [("drop_rows_where", "CustomerID", 1205, 24.1)]
    assert [(o.op, o.column) for o in ask.dropped] == [("parse_type", "CustomerID")]
    plan = [(o.issue_id, o.op, d.source) for o, d in _plan(attempt)]
    assert plan == [
        ("I1", "drop_rows_where", "you"), ("I3", "trim_whitespace", "auto"),
        ("I4", "empty_cells_where", "--yes"),
        ("I5", "drop_duplicates", "--yes"),
    ]  # fmt: skip
    assert played["result"]["cleaning"].rows_after == 3716
    assert not (chat["run_dir"] / "attempt_2").exists()


def test_the_re_clean_answers_are_checked_against_the_new_data(chat: dict) -> None:
    attempt = chat["played"][2]["result"]["attempt"]

    found = claims(attempt)

    assert all(kept for *_, kept in found)
    assert {(g, v) for g, v, _ in found} >= {
        ("15061", "9407.34"), ("17850", "297"), ("United Kingdom", "95.48"),
        ("Others", "57.89"), ("2010-12", "88881.23"),
    }  # fmt: skip


def test_the_calls_per_message_stay_under_the_cap(chat: dict) -> None:
    # chart: router + write; sql: router + write; re-clean: router, inspector, planner, chart, write
    assert [p["calls"] for p in chat["played"]] == [2, 2, 5]


def _plan(folder: Path):
    from eda_agent.schemas import SavedPlan

    saved = SavedPlan.model_validate_json((folder / "plan.json").read_text("utf-8"))
    return [(line.operation, line.decision) for line in saved.operations]
