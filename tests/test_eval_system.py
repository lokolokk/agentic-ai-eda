"""Our system in the eval, on hand-written replies: no Qwen, no cost.

The tiny table, counted by hand. Planted: row 0 an extra space, row 1 `RAIN`, row 2 a temperature
of 120 for 12, row 3 `sunn`, row 6 `fgo`, row 7 a copy of row 4. Row 5 is really below zero.

The replies keep the rules' flags F1 and F3, add spelling and outlier issues, and dismiss F2
(below zero). They fix `RAIN` and `sunn` but not `fgo`. The limits are computed on the messy
temperatures -1, 10, 11, 13, 14, 14, 15, 120: quarters 10.75 and 14.25, so 5.5 and 19.5. So 120
becomes 19.5 (softened, 7.5 off) and the real -1 becomes 5.5 (the one good cell broken).
"""

import json
import re
from pathlib import Path

import pytest
from fakes import config

from eda_agent.llm import Answer
from eda_agent.replay import replay_sender
from eval import run
from eval import score as scoring
from eval.cleaners import our_system

REPLIES = Path(__file__).parent / "replies" / "eval_tiny"
CLEAN = """day,temp,weather
2020-01-01,10.0,rain
2020-01-02,11.0,rain
2020-01-03,12.0,sun
2020-01-04,13.0,sun
2020-01-05,14.0,rain
2020-01-06,-1.0,sun
2020-01-07,15.0,fog
"""
MESSY = """day,temp,weather
2020-01-01,10.0,rain 
2020-01-02,11.0,RAIN
2020-01-03,120.0,sun
2020-01-04,13.0,sunn
2020-01-05,14.0,rain
2020-01-06,-1.0,sun
2020-01-07,15.0,fgo
2020-01-05,14.0,rain
"""
KEY = [
    (0, "weather", "space", "rain ", None),
    (1, "weather", "capital", "RAIN", None),
    (2, "temp", "extreme", "120.0", None),
    (3, "weather", "misspelling", "sunn", None),
    (6, "weather", "misspelling", "fgo", None),
    (7, "", "repeated", "", 4),
]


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
    return tmp_path


def test_our_system_gives_the_score_counted_by_hand(planted: Path) -> None:
    out = planted / "system"
    out.mkdir()
    replay = replay_sender(REPLIES)
    asked: list[str] = []

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        asked.append(name)
        return replay(messages, name, schema)

    log = our_system(planted / "messy.csv", out, config=config(), send=send)

    assert asked == ["inspector", "planner"]  # two calls: no chart, no insight
    assert (log.rows_before, log.rows_after) == (8, 7)
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    decided = {
        o["operation"]["issue_id"]: (o["decision"]["approved"], o["decision"]["source"])
        for o in plan["operations"]
    }
    assert decided == {
        "I1": (True, "--yes"),
        "I2": (True, "auto"),  # trimming loses nothing
        "I3": (True, "--yes"),
        "I4": (True, "--yes"),
        "F2": (False, "--yes"),  # set aside by the AI: never restored
    }

    result = scoring.score(planted / "clean.csv", planted, out)
    marks = {
        kind: (s.planted, s.fixed, s.softened, s.missed, s.removed, s.found)
        for kind, s in result.types.items()
    }
    assert marks == {
        "repeated": (1, 1, 0, 0, 0, 1),
        "space": (1, 1, 0, 0, 0, 1),
        "capital": (1, 1, 0, 0, 0, 1),
        "misspelling": (2, 1, 0, 1, 0, 1),
        "extreme": (1, 0, 1, 0, 0, 1),
    }
    assert (result.broken, result.lost) == (1, 0)
    assert result.far_off == {"temp": (7.5, 1)}
    assert result.named == dict.fromkeys(["repeated", "space", "spelling", "extreme"], (1, 1))


def _answers_anything(messages: list[dict], name: str, schema: dict) -> Answer:
    """A stand-in for Qwen on any table: the Inspector names nothing (so code puts the rules'
    flags back as issues) and the Planner skips each issue."""
    if name == "inspector":
        reply: dict = {"column_meanings": [], "issues": [], "dismissed": []}
    else:
        ids = re.findall(r"^(I\d+) ", messages[1]["content"], re.MULTILINE)
        reply = {"operations": [], "skipped": [{"issue_id": i, "reason": "test"} for i in ids]}
    return Answer(text=json.dumps(reply), input_tokens=100, output_tokens=20, finish_reason="stop")


def test_a_real_run_saves_the_replies_and_can_be_repeated_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.chdir(tmp_path)
    command = ["seattle-weather", "--cleaner", "system"]
    with monkeypatch.context() as real:  # "real Qwen", faked
        real.setattr(run, "backend", lambda: (config(), None))
        real.setattr(run, "qwen_sender", lambda _: _answers_anything)
        assert run.main(command) == 0
        assert "Qwen: 2 calls, 200 input tokens, 40 output tokens" in capsys.readouterr().out
        assert run.main(command) == 1  # a second run would ask again and lose the replies
        assert "already holds Qwen replies" in capsys.readouterr().err

    out = tmp_path / "runs" / "eval" / "seattle-weather" / "seed-1" / "system"
    replies = sorted(p.name for p in (out / "replies").iterdir())
    assert replies == [
        "inspector.1.json",
        "inspector.1.sha256",
        "planner.1.json",
        "planner.1.sha256",
    ]
    first = (out / "cleaned.csv").read_bytes()

    monkeypatch.setenv("EDA_AGENT_REPLIES", str(out / "replies"))
    assert run.main(command) == 0
    assert "saved replies: no Qwen calls" in capsys.readouterr().out
    assert (out / "cleaned.csv").read_bytes() == first
    assert sorted(p.name for p in (out / "replies").iterdir()) == replies

    assert scoring.main(["seattle-weather"]) == 0
    text = capsys.readouterr().out
    assert "Our system" in text
    assert "Did the Inspector name it?" in text
    # It named nothing: the flags code put back as issues must not count for it.
    said = " ".join(text.split())
    assert "Repeated rows no Extra spaces no Spelling variants no" in said
    assert "Extreme numbers 0 of 4 columns" in said


def test_a_missing_setting_is_one_line_and_deletes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "runs" / "eval" / "seattle-weather" / "seed-1" / "system"
    out.mkdir(parents=True)
    (out / "cleaned.csv").write_text("older run", encoding="utf-8")

    assert run.main(["seattle-weather", "--cleaner", "system"]) == 1

    assert "missing setting" in capsys.readouterr().err
    assert (out / "cleaned.csv").read_text(encoding="utf-8") == "older run"
