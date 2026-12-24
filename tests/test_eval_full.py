"""The full-run command with a fake Qwen and a fake box: resume, the call limit, the summary."""

import json
import re
from pathlib import Path

import duckdb
import pytest
from fakes import config

from eda_agent.llm import Answer, LLMError
from eval import full
from eval.box import Table, labels_for

SMALL = ["--tables", "seattle-weather", "--seeds", "11", "12"]


class Qwen:
    """Answers any table: the Inspector names nothing, the Planner skips all, the coder's code is
    never run (the box is faked). `calls` holds what each request was sent."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.broken = ""  # an agent whose replies are never valid

    def send(self, messages: list[dict], name: str, schema: dict) -> Answer:
        self.calls.append(json.dumps(messages))
        if name == self.broken:
            return Answer("not json", 100, 20, "stop")
        if name == "inspector":
            reply: dict = {"column_meanings": [], "issues": [], "dismissed": []}
        elif name == "planner":
            ids = re.findall(r"^(I\d+) ", messages[1]["content"], re.MULTILINE)
            reply = {"operations": [], "skipped": [{"issue_id": i, "reason": "x"} for i in ids]}
        else:
            reply = {"code": "def clean(df):\n    return df\n"}
        return Answer(json.dumps(reply), 100, 20, "stop")


def _box(code: str, messy_csv: Path) -> Table:
    """What the box gives for code that returns the table unchanged."""
    with duckdb.connect() as con:
        data = con.read_csv(str(messy_csv), sample_size=-1, all_varchar=True)
        rows = [list(row) for row in data.fetchall()]
        columns = data.columns
    return Table(columns, labels_for(len(rows)), rows)


@pytest.fixture
def qwen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Qwen:
    fake = Qwen()
    monkeypatch.setattr(full, "HOME", tmp_path / "eval-full")
    monkeypatch.setattr(full, "load_config", config)
    monkeypatch.setattr(full, "real_sender", lambda _: fake.send)
    monkeypatch.setattr(full, "check_ready", lambda: None)
    monkeypatch.setattr(full, "run_box", _box)
    return fake


def _ledger() -> int:
    path = full.HOME / "calls.jsonl"
    return len(path.read_text(encoding="utf-8").splitlines()) if path.is_file() else 0


def _done() -> list[str]:
    return sorted(
        p.parent.relative_to(full.HOME).as_posix() for p in full.HOME.rglob("messy.sha256")
    )


ALL_EIGHT = [
    f"seattle-weather/seed-{seed}/{name}"
    for seed in (11, 12)
    for name in ("careful", "code", "rules", "yes")
]


def test_a_full_pass_then_nothing_left_to_do(qwen: Qwen, capsys: pytest.CaptureFixture) -> None:
    assert full.main(["run", *SMALL]) == 0

    assert _done() == ALL_EIGHT
    assert len(qwen.calls) == _ledger() == 6  # for each messy table: 2 for our AI, 1 for the code
    assert "Qwen calls so far: 6 of 60" in capsys.readouterr().out

    assert full.main(["run", *SMALL]) == 0  # all done
    assert len(qwen.calls) == _ledger() == 6


def test_it_stops_at_the_limit_and_goes_on_without_paying_twice(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert full.main(["run", *SMALL, "--limit", "4"]) == 1

    assert len(qwen.calls) == _ledger() == 4  # the fifth was not sent
    assert "limit of 4 Qwen calls" in capsys.readouterr().err
    assert "seattle-weather/seed-12/yes" not in _done()

    assert full.main(["run", *SMALL]) == 0
    assert len(qwen.calls) == _ledger() == 6
    assert len(set(qwen.calls)) == 6  # no request was made twice
    assert _done() == ALL_EIGHT


def test_the_limit_cannot_be_raised(qwen: Qwen) -> None:
    (full.HOME).mkdir(parents=True)
    (full.HOME / "calls.jsonl").write_text("{}\n" * 60, encoding="utf-8")

    assert full.main(["run", *SMALL, "--limit", "900"]) == 1
    assert qwen.calls == []


def test_a_saved_reply_that_no_longer_fits_stops_the_run(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert full.main(["run", *SMALL]) == 0
    folder = full.HOME / "seattle-weather" / "seed-11"
    saved = folder / "replies" / "system" / "inspector.1.json"
    reply = json.loads(saved.read_text(encoding="utf-8"))
    saved.write_text(json.dumps({**reply, "fingerprint": "0" * 64}), encoding="utf-8")
    (folder / "yes" / "messy.sha256").unlink()

    assert full.main(["run", *SMALL]) == 1

    assert "no longer fits" in capsys.readouterr().err
    assert len(qwen.calls) == _ledger() == 6  # nothing new was asked


def test_three_bad_answers_are_a_failed_run_and_asking_again_costs_nothing(qwen: Qwen) -> None:
    qwen.broken = "planner"

    assert full.main(["run", *SMALL, "--cleaners", "system"]) == 0

    folder = full.HOME / "seattle-weather" / "seed-11"
    assert (folder / "yes" / "failed.txt").is_file()
    assert (folder / "careful" / "failed.txt").is_file()
    assert len(qwen.calls) == 8  # per messy table: 1 inspector, 3 planner tries
    (folder / "yes" / "messy.sha256").unlink()
    assert full.main(["run", *SMALL, "--cleaners", "system"]) == 0
    assert len(qwen.calls) == 8


def test_a_failed_call_stops_the_run_and_marks_nothing_failed(
    qwen: Qwen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    def offline(messages: list[dict], name: str, schema: dict) -> Answer:
        raise LLMError("Qwen call failed: APIConnectionError")

    monkeypatch.setattr(full, "real_sender", lambda _: offline)

    assert full.main(["run", *SMALL]) == 1

    assert "APIConnectionError" in capsys.readouterr().err
    assert _ledger() == 1  # it may have reached Qwen, so it counts
    assert not list(full.HOME.rglob("failed.txt"))


def test_the_free_pass_needs_no_docker_and_no_qwen(
    qwen: Qwen, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_):
        raise AssertionError("not needed for simple rules")

    for name in ("load_config", "real_sender", "check_ready", "run_box"):
        monkeypatch.setattr(full, name, refuse)

    assert full.main(["run", *SMALL, "--cleaners", "rules"]) == 0
    assert _ledger() == 0


def test_saved_only_never_asks_qwen(qwen: Qwen, capsys: pytest.CaptureFixture) -> None:
    assert full.main(["run", *SMALL, "--saved-only"]) == 1

    assert qwen.calls == [] and _ledger() == 0
    assert "no saved reply" in capsys.readouterr().err


def test_the_summary_covers_the_messy_tables_every_cleaner_did(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert full.main(["run", *SMALL]) == 0
    assert full.main(["run", "--tables", "seattle-weather", "--seeds", "13", "--cleaners",
                      "rules"]) == 0  # fmt: skip
    capsys.readouterr()

    assert full.main(["summary", "--tables", "seattle-weather"]) == 0

    text = capsys.readouterr().out
    for name in ("Simple rules", "Yes to all", "Careful manager", "Any code"):
        assert name in text
    assert "Left out, not done by every cleaner: seattle-weather round 13" in text
    assert "rounds 11, 12 added together" in text
    assert "All tables" in text and "±" in text
    assert (full.HOME / "summary.txt").read_text(encoding="utf-8").strip() == text.strip()


def test_one_request_is_one_call(monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[dict] = []
    monkeypatch.setattr(full.openai, "OpenAI", lambda **kwargs: made.append(kwargs) or object())

    full.real_sender(config())

    assert [m["max_retries"] for m in made] == [0]  # one client, and the ledger sees each request
