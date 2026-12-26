"""The AI that writes any code. Its code runs only in the box; the retry rules use a fake box."""

import json
from pathlib import Path

import pytest
from fakes import config

from eda_agent import steps
from eda_agent.agents.summary import describe, shown_names
from eda_agent.llm import Answer, LLMError
from eda_agent.replay import replay_sender
from eval.box import BoxError, Failure, Table, image_ready, labels_for
from eval.coder import CallFailed, ai_code
from eval.recipes import RECIPES
from eval.score import score

REPLIES = Path(__file__).parent / "replies" / "eval_coder"
TABLES = Path(__file__).parents[1] / "eval" / "tables"
CLEAN = """day,temp,weather
2020-01-01,10.0,rain
2020-01-02,11.0,rain
2020-01-03,12.0,sun
2020-01-04,13.0,sun
2020-01-05,14.0,rain
2020-01-06,-1.0,sun
2020-01-07,15.0,fog
"""
# Row 0 a space, 1 capitals, 2 temperature times 10, 3 and 6 misspelled, 7 a copy of row 4.
MESSY = """day,temp,weather
2020-01-01,10.0,rain
2020-01-02,11.0,RAIN
2020-01-03,120.0,sun
2020-01-04,13.0,sunn
2020-01-05,14.0,rain
2020-01-06,-1.0,sun
2020-01-07,15.0,fgo
2020-01-05,14.0,rain
""".replace("10.0,rain", "10.0,rain ", 1)  # written apart: an editor strips a space at a line's end
KEY = [
    (0, "weather", "space", "rain ", None),
    (1, "weather", "capital", "RAIN", None),
    (2, "temp", "extreme", "120.0", None),
    (3, "weather", "misspelling", "sunn", None),
    (6, "weather", "misspelling", "fgo", None),
    (7, "", "repeated", "", 4),
]
COLUMNS = ["day", "temp", "weather"]


@pytest.fixture
def planted(tmp_path: Path) -> Path:
    (tmp_path / "clean.csv").write_text(CLEAN, encoding="utf-8", newline="\n")
    (tmp_path / "messy.csv").write_text(MESSY, encoding="utf-8", newline="\n")
    mistakes = [
        {"row": r, "column": c, "type": t, "original": "", "planted": p, "copies": o}
        for r, c, t, p, o in KEY
    ]
    (tmp_path / "answer_key.json").write_text(json.dumps({"seed": 0, "mistakes": mistakes}))
    (tmp_path / "row_map.json").write_text(json.dumps([0, 1, 2, 3, 4, 5, 6, 4]))
    (tmp_path / "out").mkdir()
    return tmp_path


def _sender(*codes: str, asked: list | None = None):
    """A stand-in for Qwen that gives these pieces of code, one per call."""
    left = list(codes)

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        if asked is not None:
            asked.append([m["content"] for m in messages])
        return Answer(json.dumps({"code": left.pop(0)}), 10, 5, "stop")

    return send


def _box(*results):
    """A stand-in for the box: it returns these, one per call, and runs nothing."""
    left = list(results)

    def run(code: str, messy_csv: Path):
        return left.pop(0)

    return run


def _same_table(rows: int = 8) -> Table:
    body = [line.split(",") for line in MESSY.splitlines()[1:]][:rows]
    return Table(COLUMNS, labels_for(rows), body)


@pytest.mark.skipif(not image_ready(), reason="the box image is not built here")
def test_a_crash_is_retried_and_good_code_is_scored(planted: Path) -> None:
    replay = replay_sender(REPLIES)
    asked: list = []

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        asked.append([m["content"] for m in messages])
        return replay(messages, name, schema)

    assert "10.0,rain \n" in (planted / "messy.csv").read_text(encoding="utf-8")

    worked = ai_code(planted / "messy.csv", planted / "out", config=config(), send=send)

    assert worked and len(asked) == 2
    error = asked[1][-1]
    assert "KeyError at line 3" in error
    assert "wether" not in error  # the error's text is never passed on
    result = score(planted / "clean.csv", planted, planted / "out")
    marks = {k: (s.planted, s.fixed, s.found) for k, s in result.types.items()}
    assert marks == {
        "repeated": (1, 1, 1),
        "space": (1, 1, 1),
        "capital": (1, 1, 1),
        "misspelling": (2, 2, 2),
        "extreme": (1, 1, 1),
    }
    assert (result.broken, result.lost, result.failed) == (0, 0, False)
    assert (planted / "out" / "code.py").read_text(encoding="utf-8").startswith("def clean(df):")


@pytest.mark.parametrize(
    ("bad", "said"),
    [
        (Table(COLUMNS, list(range(8)), _same_table().rows), "row labels"),
        (Table(COLUMNS, [1_000_003] * 8, _same_table().rows), "row labels"),
        (Table(COLUMNS, labels_for(9), _same_table().rows + [["d", 1, "w"]]), "row labels"),
        (Table(["day", "temp"], labels_for(8), [r[:2] for r in _same_table().rows]), "weather"),
        (
            Table([*COLUMNS, "rian"], labels_for(8), [[*r, 1] for r in _same_table().rows]),
            "new columns",
        ),
        (Failure("TimeLimit"), "TimeLimit"),
    ],
    ids=["reset labels", "repeated labels", "new rows", "missing column", "new column", "too slow"],
)
def test_a_result_that_cannot_be_scored_is_sent_back(planted: Path, bad, said: str) -> None:
    asked: list = []
    run = _box(bad, _same_table())

    worked = ai_code(
        planted / "messy.csv",
        planted / "out",
        config=config(),
        send=_sender("a", "b", asked=asked),
        run=run,
    )

    assert worked and len(asked) == 2
    assert said in asked[1][-1]
    assert "rian" not in asked[1][-1]  # a new column's name could be a cell's value


def test_rows_may_be_removed_and_columns_reordered(planted: Path) -> None:
    rows = _same_table().rows
    swapped = Table(
        ["weather", "day", "temp"],
        labels_for(8)[1:][::-1],
        [[r[2], r[0], r[1]] for r in rows[1:]][::-1],
    )

    ai_code(
        planted / "messy.csv",
        planted / "out",
        config=config(),
        send=_sender("a"),
        run=_box(swapped),
    )

    result = score(planted / "clean.csv", planted, planted / "out")
    assert result.types["space"].removed == 1
    assert (result.lost, result.broken) == (1, 2)  # row 0 gone: its day and temperature


def test_an_unknown_error_name_is_not_passed_on(planted: Path) -> None:
    asked: list = []

    ai_code(
        planted / "messy.csv",
        planted / "out",
        config=config(),
        send=_sender("a", "b", asked=asked),
        run=_box(Failure("sunn_is_a_cell", 2), _same_table()),
    )

    assert "an error at line 2" in asked[1][-1]
    assert "sunn_is_a_cell" not in asked[1][-1]


def test_three_bad_tries_mean_failed_and_nothing_cleaned(planted: Path) -> None:
    asked: list = []
    run = _box(*[Failure("KeyError", 1)] * 3)

    worked = ai_code(
        planted / "messy.csv",
        planted / "out",
        config=config(),
        send=_sender("a", "b", "c", asked=asked),
        run=run,
    )

    assert not worked and len(asked) == 3
    result = score(planted / "clean.csv", planted, planted / "out")
    assert result.failed
    assert all(s.found == 0 and s.fixed == 0 for s in result.types.values())
    assert (result.broken, result.lost) == (0, 0)


def test_a_broken_box_or_a_failed_call_stops_the_run_and_is_no_fail(planted: Path) -> None:
    def no_docker(code: str, messy_csv: Path):
        raise BoxError("Docker is not running")

    with pytest.raises(BoxError):
        ai_code(
            planted / "messy.csv",
            planted / "out",
            config=config(),
            send=_sender("a"),
            run=no_docker,
        )

    def no_network(messages: list[dict], name: str, schema: dict) -> Answer:
        raise LLMError("Qwen call failed: APIConnectionError")

    with pytest.raises(CallFailed):
        ai_code(planted / "messy.csv", planted / "out", config=config(), send=no_network)
    assert not (planted / "out" / "failed.txt").exists()


def test_it_is_sent_the_same_summary_and_flags_as_our_inspector(planted: Path) -> None:
    asked: list = []
    ai_code(
        planted / "messy.csv",
        planted / "out",
        config=config(),
        send=_sender("a", asked=asked),
        run=_box(_same_table()),
    )

    state = steps.ingest_step({"csv_path": planted / "messy.csv"}, out_dir=planted)
    state |= steps.profile_step(state, out_dir=planted)
    state |= steps.rules_step(state)
    system, data = asked[0]
    assert data == describe(state["profile"], state["flags"], None)
    assert "clean(df)" in system


@pytest.mark.parametrize("table", [n for n in RECIPES if (TABLES / f"{n}.csv").is_file()])
def test_qwen_is_shown_each_tables_own_column_names(table: str, tmp_path: Path) -> None:
    state = steps.ingest_step({"csv_path": TABLES / f"{table}.csv"}, out_dir=tmp_path)
    state |= steps.profile_step(state, out_dir=tmp_path)

    names = shown_names(state["profile"])

    assert names == {column: column for column in names}  # its code uses them
