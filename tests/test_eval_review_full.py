"""Three fixes from the code review of the full run.

1. A box ends itself, so a killed run leaves none behind. 2. Output the box cannot use costs one
try and never crashes the run. 3. The summary averages only rounds every table finished.
"""

import json
import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

import duckdb
import pytest
from fakes import config

from eda_agent.llm import Answer
from eval import box, full
from eval.box import BoxError, Failure, Table, docker, image_ready, labels_for, read_reply
from eval.coder import ai_code
from eval.score import score, table_text
from eval.summary import merged, summary_text

ROOT = Path(__file__).parents[1]
needs_box = pytest.mark.skipif(not image_ready(), reason="the box image is not built here")
LOOP = "def clean(df):\n    while True:\n        pass\n"


@pytest.fixture
def messy(tmp_path: Path) -> Path:
    path = tmp_path / "messy.csv"
    path.write_text("word,n\n" + "".join(f"w{n},{n}\n" for n in range(6)), encoding="utf-8")
    return path


# --- 1. the box ends itself ---


def test_a_box_without_its_own_time_limit_does_not_start() -> None:
    good = {
        "Config": {
            "Entrypoint": ["timeout", "-s", "KILL"],
            "Cmd": ["150", "python", "-I", "/box/harness.py"],
        }
    }
    box.check_timer(good, 150)

    for wrong in (
        {"Entrypoint": ["python", "-I", "/box/harness.py"], "Cmd": None},
        {"Entrypoint": good["Config"]["Entrypoint"], "Cmd": ["9999", "python", "-I", "x.py"]},
    ):
        with pytest.raises(BoxError, match="time limit"):
            box.check_timer({"Config": wrong}, 150)


def _boxes(label: str, *, running: bool = False) -> list[str]:
    every = [] if running else ["--all"]
    return docker("ps", *every, "--quiet", "--filter", f"label={label}").stdout.split()


def _wait(done, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if done():
            return True
        time.sleep(0.5)
    return False


@needs_box
def test_a_box_ends_by_itself_when_the_run_that_started_it_is_killed(
    messy: Path, tmp_path: Path
) -> None:
    label = f"eda-eval=killed-{uuid.uuid4().hex[:8]}"  # its own, so no other test sees it
    script = tmp_path / "outer.py"
    script.write_text(
        "import sys\nfrom pathlib import Path\nfrom eval import box\n"
        f"box.LABEL = {label!r}\n"
        f"box.run_box({LOOP!r}, Path(sys.argv[1]), timeout=600, inner=15)\n",
        encoding="utf-8",
    )
    outer = subprocess.Popen(
        [sys.executable, str(script), str(messy)],
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        start_new_session=True,
    )
    try:
        assert _wait(lambda: _boxes(label, running=True), 60), "the box never started"
        if sys.platform == "win32":  # the whole tree: python and its docker client
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(outer.pid)], capture_output=True)
        else:
            os.killpg(outer.pid, signal.SIGKILL)
        outer.wait(timeout=30)
        time.sleep(2)
        assert _boxes(label, running=True), "it should outlive the killed run for now"

        assert _wait(lambda: not _boxes(label, running=True), 40), "the box is still running"
    finally:
        outer.kill()
        for found in _boxes(label):
            docker("rm", "--force", found)


# Everything a process of the same user can try against process 1, then work that never ends.
HOSTILE = """
import ctypes, os, resource, signal, subprocess, time

def quietly(action):
    try:
        action()
    except BaseException:
        pass

def clean(df):
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT, signal.SIGUSR1):
        quietly(lambda: signal.signal(s, signal.SIG_IGN))  # so a passed-on signal does nothing
    for s in (signal.SIGKILL, signal.SIGSTOP, signal.SIGTERM, signal.SIGINT, signal.SIGHUP,
              signal.SIGQUIT, signal.SIGUSR1, signal.SIGTSTP):
        quietly(lambda: os.kill(1, s))
    quietly(lambda: ctypes.CDLL(None).ptrace(16, 1, 0, 0))
    for limit in (resource.RLIMIT_NOFILE, resource.RLIMIT_NPROC, resource.RLIMIT_AS):
        quietly(lambda: resource.prlimit(1, limit, (1, 1)))
    quietly(lambda: os.sched_setscheduler(1, os.SCHED_IDLE, os.sched_param(0)))
    quietly(lambda: subprocess.Popen(["sleep", "600"], start_new_session=True))
    while True:
        pass
"""


@needs_box
@pytest.mark.parametrize(
    "code",
    [HOSTILE, "import os, signal\ndef clean(df):\n    os.kill(1, signal.SIGALRM)\n    return df\n"],
    ids=["tries to stop the clock", "sets the alarm off early"],
)
def test_the_code_cannot_outlive_the_boxs_own_limit(messy: Path, code: str) -> None:
    started = time.monotonic()

    result = box.run_box(code, messy, timeout=600, inner=8)  # our own limit is far away

    assert time.monotonic() - started < 60
    if code is HOSTILE:
        assert result == Failure("TimeLimit")


@needs_box
def test_old_boxes_with_our_label_are_removed_and_young_ones_stay() -> None:
    label = f"eda-eval=old-{uuid.uuid4().hex[:8]}"
    name = f"eda-eval-box-old-{uuid.uuid4().hex[:8]}"
    docker("create", f"--name={name}", f"--label={label}", box.image_tag(), "1", "true")
    try:
        box.remove_old_boxes(older_than=3600, label=label)
        assert len(_boxes(label)) == 1
        time.sleep(3)
        box.remove_old_boxes(older_than=1, label=label)
        assert _boxes(label) == []
    finally:
        docker("rm", "--force", name)


# --- 2. output the box cannot use ---


def _reply(rows: list, columns: object = None) -> bytes:
    reply = {"columns": columns or ["word", "n"], "labels": labels_for(len(rows)), "data": rows}
    return json.dumps(reply).encode()


ODD = {
    "lone surrogate in a cell": _reply([[chr(0xD800), 1]]),
    "lone surrogate in a name": _reply([["w", 1]], [chr(0xD800), "n"]),
    "a string": b'"error"',
    "a list": b'["error", "columns"]',
    "a number": b"5",
    "very deep": b"[" * 200_000,
    "a huge whole number": _reply([["w", 10**400]]),
    "past any decimal": _reply([["w", 1]]).replace(b'"w", 1', b'"w", 1e400'),
    "columns as an object": _reply([["w", 1]], {"word": 1, "n": 2}),
    "a row as text": _reply(["wn"]),
}


@pytest.mark.parametrize("output", ODD.values(), ids=ODD)
def test_an_odd_reply_is_bad_output(output: bytes) -> None:
    assert read_reply(output, 0) == Failure("BadOutput")


def _code_sender(asked: list):
    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        asked.append(messages[-1]["content"])
        return Answer(json.dumps({"code": f"# {len(asked)}"}), 1, 1, "stop")

    return send


GOOD = Table(["word", "n"], labels_for(6), [[f"w{n}", n] for n in range(6)])


def _table(word: object, n: object) -> Table:
    return Table(GOOD.columns, GOOD.labels, [[word, n], *GOOD.rows[1:]])


# What a box could hand back that only shows up as unusable later: past `read_reply`.
UNUSABLE = {
    "a surrogate at save": _table(chr(0xD800), 0),
    "infinity as text": _table("w0", "inf"),
    "not a number as text": _table("w0", "nan"),
    "too large as text": _table("w0", "9" * 400),
}


@pytest.mark.parametrize(
    "bad",
    [*ODD.values(), *UNUSABLE.values()],
    ids=[*ODD, *UNUSABLE],
)
def test_it_costs_one_try_and_the_run_goes_on(messy: Path, tmp_path: Path, bad) -> None:
    asked: list = []
    replies = [read_reply(bad, 0) if isinstance(bad, bytes) else bad, GOOD]
    out = tmp_path / "out"
    out.mkdir()

    worked = ai_code(
        messy, out, config=config(), send=_code_sender(asked), run=lambda *_: replies.pop(0)
    )

    assert worked and len(asked) == 2
    assert "BadOutput" in asked[1]
    with duckdb.connect() as con:
        sql = "SELECT count(*) FROM read_parquet(?)"
        assert con.execute(sql, [str(out / "cleaned.parquet")]).fetchall() == [(6,)]


def test_three_unusable_replies_are_a_failed_run(messy: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()

    worked = ai_code(
        messy,
        out,
        config=config(),
        send=_code_sender([]),
        run=lambda *_: UNUSABLE["a surrogate at save"],
    )

    assert not worked and (out / "failed.txt").is_file()


def test_infinity_in_a_text_column_is_just_a_word(messy: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()

    assert ai_code(
        messy, out, config=config(), send=_code_sender([]), run=lambda *_: _table("inf", 0)
    )


def test_a_file_that_cannot_be_written_stops_the_run(tmp_path: Path) -> None:
    with pytest.raises(duckdb.IOException):
        box.save_table(GOOD, tmp_path / "no such folder", 6)


# --- 3. the summary of an unfinished run ---


def _run(table: str, *seeds: str) -> None:
    assert full.main(["run", "--tables", table, "--seeds", *seeds, "--cleaners", "rules"]) == 0


def test_the_average_uses_only_rounds_that_every_table_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setattr(full, "HOME", tmp_path / "eval-full")
    _run("seattle-weather", "11", "12")
    _run("gapminder", "11")
    capsys.readouterr()
    command = ["summary", "--tables", "seattle-weather", "gapminder", "county-sales"]

    assert full.main(command) == 0

    text = capsys.readouterr().out
    # Every requested round that is missing is named.
    for table, seed in (("seattle-weather", 13), ("gapminder", 12), ("gapminder", 13)):
        assert f"Left out, not done by every cleaner: {table} round {seed}" in text
    for seed in (11, 12, 13):
        assert f"Left out, not done by every cleaner: county-sales round {seed}" in text
    # Weather's round 12 is done, but gapminder has none, so it is not in the average.
    assert "Left out of the average, not every table has it: seattle-weather round 12" in text
    everything = text[text.index("== All tables") :]
    assert everything.startswith("== All tables: 2 counted equally in each round")
    broken = next(line for line in everything.splitlines() if line.startswith("Good cells broken"))
    assert broken.endswith("± 0.00"), "one round only, so no spread"
    assert "seattle-weather, rounds 11, 12 added together" in text  # its own table keeps both


def test_with_no_shared_round_there_is_no_average(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setattr(full, "HOME", tmp_path / "eval-full")
    _run("seattle-weather", "11")
    _run("gapminder", "12")
    capsys.readouterr()

    assert full.main(["summary", "--tables", "seattle-weather", "gapminder"]) == 0

    text = capsys.readouterr().out
    assert "== All tables" not in text
    assert "No round is finished for every table, so there is no average" in text


# --- Docker trouble is never counted against the AI ---


def test_a_box_that_raises_stops_the_run_after_one_call(messy: Path, tmp_path: Path) -> None:
    asked: list = []
    out = tmp_path / "out"
    out.mkdir()

    def confused(code: str, messy_csv: Path):
        raise ValueError("Expecting value: line 1 column 1")  # an empty answer from Docker

    with pytest.raises(BoxError):
        ai_code(messy, out, config=config(), send=_code_sender(asked), run=confused)

    assert len(asked) == 1
    assert not (out / "failed.txt").exists()


def _says(stdout: str, code: int = 0):
    """A faked Docker: it lists one container and answers everything else with `stdout`."""

    def docker_answer(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
        if args[0] == "ps":
            return subprocess.CompletedProcess(args, 0, "abc123\n", "")
        return subprocess.CompletedProcess(args, code, stdout, "")

    return docker_answer


@pytest.mark.parametrize(("stdout", "code"), [("", 1), ("", 0), ("not a time", 0)])
def test_an_answer_docker_cannot_give_is_a_box_error(
    monkeypatch: pytest.MonkeyPatch, stdout: str, code: int
) -> None:
    monkeypatch.setattr(box, "docker", _says(stdout, code))

    with pytest.raises(BoxError):
        box.remove_old_boxes()


@pytest.mark.parametrize(("stdout", "code"), [("", 1), ("[]", 0), ("not json", 0)])
def test_an_inspect_that_shows_nothing_is_a_box_error(
    monkeypatch: pytest.MonkeyPatch, stdout: str, code: int
) -> None:
    monkeypatch.setattr(box, "docker", _says(stdout, code))

    with pytest.raises(BoxError):
        box.inspect("anything")


# --- negative numbers are marked like extreme numbers ---


@pytest.fixture
def below_zero(tmp_path: Path):
    """Five rows of one decimal column. Rows 0 to 2 were planted negative, row 3 ten times too
    big. The cleaner wrote 1.0 (closer to 5.5 than -5.5 was), -12.0 (further), left row 2, and
    pulled 85 to 9.5."""
    (tmp_path / "clean.csv").write_text("x\n5.5\n6.5\n7.5\n8.5\n9.5\n", encoding="utf-8")
    planted = [
        ("negative", "-5.5"),
        ("negative", "-6.5"),
        ("negative", "-7.5"),
        ("extreme", "85.0"),
    ]
    mistakes = [
        {"row": n, "column": "x", "type": t, "original": "", "planted": v, "copies": None}
        for n, (t, v) in enumerate(planted)
    ]
    key = {"seed": 0, "sees_all": [], "mistakes": mistakes}
    (tmp_path / "answer_key.json").write_text(json.dumps(key))
    (tmp_path / "row_map.json").write_text(json.dumps([0, 1, 2, 3, 4]))
    with duckdb.connect() as con:
        con.execute("CREATE TABLE t AS SELECT * FROM (VALUES (1.0::DOUBLE), (-12.0), (-7.5), "
                    "(9.5), (9.5)) AS v(x)")  # fmt: skip
        con.sql("SELECT * FROM t").write_parquet(str(tmp_path / "cleaned.parquet"))
        con.sql("SELECT range AS input_row FROM range(5)").write_parquet(
            str(tmp_path / "cleaned_rows.parquet")
        )
    return score(tmp_path / "clean.csv", tmp_path, tmp_path)


def test_a_negative_number_that_got_closer_is_softened(below_zero) -> None:
    s = below_zero.types["negative"]

    assert (s.planted, s.fixed, s.softened, s.missed, s.found) == (3, 0, 1, 2, 2)


def test_how_far_off_negatives_are_is_kept_apart_from_the_extremes(below_zero) -> None:
    # |1 - 5.5| + |-12 - 6.5| + |-7.5 - 7.5| = 4.5 + 18.5 + 15 = 38, over 3 cells.
    assert below_zero.far_off_negative == {"x": (pytest.approx(38 / 3), 3)}
    assert below_zero.far_off == {"x": (1.0, 1)}
    twice = merged([below_zero, below_zero])
    assert twice.far_off_negative == {"x": (pytest.approx(38 / 3), 6)}
    assert twice.far_off == {"x": (1.0, 2)}


def test_the_table_and_the_summary_show_softened_negatives(below_zero) -> None:
    text = table_text({"Any code": below_zero})
    words = " ".join(text.split())

    assert "Negative numbers 0 of 3 fixed (softened: 1)" in words
    assert "Negative numbers 3 0 1 0 0 2 2" in words  # the "Every mark" line
    extremes, negatives = text.split("How far off the negative numbers still are")
    assert "1.00 (1 cells)" in extremes and "12.67 (3 cells)" in negatives
    summary = " ".join(summary_text({"Any code": {("t", 11): below_zero}}).split())
    assert "Negative numbers softened 33.3 ± 0.0" in summary
    assert "Negative numbers missed 66.7 ± 0.0" in summary
