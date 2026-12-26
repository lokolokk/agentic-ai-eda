"""The full run's simple rules, and the careful manager beside "yes to all"."""

import json
from pathlib import Path

import duckdb
from fakes import config

from eda_agent.llm import Answer
from eda_agent.replay import replay_sender
from eda_agent.schemas import Impact, Operation, Pending
from eval.cleaners import both_policies, simple_rules
from eval.manager import careful

REPLIES = Path(__file__).parent / "replies" / "eval_tiny"


def _pending(
    op: str, count: int, *, issue_id: str = "I1", restore: bool = False, unit: str = "cells"
) -> Pending:
    extra = {"operator": "", "value": "", "method": "", "mapping": []}
    column = ""
    if op == "cap_outliers":
        column, extra["method"] = "x", "iqr"
    if op == "drop_rows_where":
        column, extra["operator"], extra["value"] = "x", "<", "0"
    operation = Operation(
        issue_id=issue_id, op=op, column=column, target_type="", reason="r", **extra
    )
    impact = Impact(issue_id=issue_id, count=count, unit=unit, pct=0)
    return Pending(
        issue_id=issue_id,
        operation=operation,
        impact=impact,
        severity="LOW",
        explanation="e",
        restore=restore,
    )


def _approved(pending: Pending, rows: int) -> bool:
    (decision,) = careful([pending], rows)
    assert (decision.issue_id, decision.source) == (pending.issue_id, "you")
    return decision.approved


def test_five_percent_of_the_rows_passes_and_one_row_more_does_not() -> None:
    assert _approved(_pending("cap_outliers", 5), rows=100)
    assert not _approved(_pending("cap_outliers", 6), rows=100)
    # 5,001 of 100,000 rounds to "5.00%", and is still over.
    assert _approved(_pending("cap_outliers", 5000), rows=100_000)
    assert not _approved(_pending("cap_outliers", 5001), rows=100_000)


def test_removing_exact_repeats_is_allowed_up_to_five_percent() -> None:
    assert _approved(_pending("drop_duplicates", 40, unit="rows"), rows=800)
    assert not _approved(_pending("drop_duplicates", 41, unit="rows"), rows=800)


def test_deleting_rows_by_a_condition_is_refused_at_any_size() -> None:
    assert not _approved(_pending("drop_rows_where", 1, unit="rows"), rows=10_000)


def test_an_issue_the_ai_set_aside_is_never_restored() -> None:
    assert not _approved(_pending("cap_outliers", 1, restore=True), rows=10_000)


def _decisions(folder: Path) -> dict:
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    return {
        o["operation"]["issue_id"]: (o["decision"]["approved"], o["decision"]["source"])
        for o in plan["operations"]
    }


def test_one_answer_from_the_ai_and_two_policies(tmp_path: Path) -> None:
    # The tiny table of test_eval_system.py: 8 messy rows, so any fix on 1 cell is over 5%.
    messy = tmp_path / "messy.csv"
    messy.write_text(
        "day,temp,weather\n2020-01-01,10.0,rain \n2020-01-02,11.0,RAIN\n2020-01-03,120.0,sun\n"
        "2020-01-04,13.0,sunn\n2020-01-05,14.0,rain\n2020-01-06,-1.0,sun\n2020-01-07,15.0,fgo\n"
        "2020-01-05,14.0,rain\n",
        encoding="utf-8",
        newline="\n",
    )
    replay = replay_sender(REPLIES)
    asked: list[str] = []

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        asked.append(name)
        return replay(messages, name, schema)

    yes, strict = tmp_path / "yes", tmp_path / "careful"
    yes.mkdir()
    strict.mkdir()

    both_policies(messy, yes, strict, config=config(), send=send)

    assert asked == ["inspector", "planner"]  # asked once for both
    trim = {"I2": (True, "auto")}  # lossless: it runs by itself under either policy
    assert _decisions(yes) == trim | {
        "I1": (True, "--yes"),
        "I3": (True, "--yes"),
        "I4": (True, "--yes"),
        "F2": (False, "--yes"),
    }
    assert _decisions(strict) == trim | {
        "I1": (False, "you"),
        "I3": (False, "you"),
        "I4": (False, "you"),
        "F2": (False, "you"),
    }
    with duckdb.connect() as con:
        rows = con.execute(
            "SELECT weather FROM read_parquet(?)", [str(strict / "cleaned.parquet")]
        ).fetchall()
    assert [w for (w,) in rows] == ["rain", "RAIN", "sun", "sunn", "rain", "sun", "fgo", "rain"]


def _cleaned(folder: Path) -> list[tuple]:
    with duckdb.connect() as con:
        sql = "SELECT * FROM read_parquet(?)"
        return con.execute(sql, [str(folder / "cleaned.parquet")]).fetchall()


def test_words_that_differ_in_capitals_become_the_most_common_form(tmp_path: Path) -> None:
    kinds = ["WINE", "WINE", "Wine", "wine ", "Beer", "beer", "Asia"]
    text = "n,kind\n" + "".join(f"{n},{kind}\n" for n, kind in enumerate(kinds))
    (tmp_path / "messy.csv").write_text(text, encoding="utf-8", newline="\n")

    log = simple_rules(tmp_path / "messy.csv", tmp_path)

    # WINE is the most common; Beer and beer tie, so lowercase; a lone "Asia" stays as it is.
    expected = ["WINE", "WINE", "WINE", "WINE", "beer", "beer", "Asia"]
    assert [kind for _, kind in _cleaned(tmp_path)] == expected
    assert "blank_to_missing" not in [o.description for o in log.operations]
    assert not any("blank" in o.description for o in log.operations)


def test_only_spaces_cells_become_missing(tmp_path: Path) -> None:
    text = 'n,kind\n1,sun\n2,"   "\n3,sun \n'
    (tmp_path / "messy.csv").write_text(text, encoding="utf-8", newline="\n")

    log = simple_rules(tmp_path / "messy.csv", tmp_path)

    assert [kind for _, kind in _cleaned(tmp_path)] == ["sun", None, "sun"]
    assert "turn blank kind values into missing" in [o.description for o in log.operations]
