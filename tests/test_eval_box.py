"""The locked box against code that tries to break it. The code only ever runs inside the box.

Tests that need Docker are skipped where the box image is missing (GitHub's checks). Build it
with `uv run python -m eval.box build`.
"""

import copy
import json
from pathlib import Path

import pytest

from eval.box import (
    MEMORY,
    PIDS,
    BoxError,
    Failure,
    Table,
    check_limits,
    docker,
    image_ready,
    read_reply,
    run_box,
    save_table,
)
from eval.plant import plant
from eval.recipes import RECIPES
from eval.score import score

TABLES = Path(__file__).parents[1] / "eval" / "tables"
PRESENT = [name for name in RECIPES if (TABLES / f"{name}.csv").is_file()]
needs_box = pytest.mark.skipif(not image_ready(), reason="the box image is not built here")

# A container as `docker inspect` shows it when every limit is set.
LOCKED = {
    "HostConfig": {
        "NetworkMode": "none",
        "ReadonlyRootfs": True,
        "CapDrop": ["ALL"],
        "CapAdd": None,
        "Privileged": False,
        "SecurityOpt": ["no-new-privileges"],
        "PidsLimit": PIDS,
        "Memory": MEMORY,
        "MemorySwap": MEMORY,
        "NanoCpus": 2 * 10**9,
        "IpcMode": "none",
        "LogConfig": {"Type": "none"},
        "Devices": [],
    },
    "Config": {"User": "65534:65534", "Env": ["PATH=/bin"]},
    "Mounts": [{"Type": "bind", "Destination": "/in", "RW": False}],
}


@pytest.mark.parametrize(
    ("where", "key", "value", "named"),
    [
        ("HostConfig", "NetworkMode", "bridge", "network"),
        ("HostConfig", "Memory", 0, "memory"),
        ("HostConfig", "MemorySwap", -1, "memory"),
        ("HostConfig", "PidsLimit", None, "processes"),
        ("HostConfig", "ReadonlyRootfs", False, "read-only filesystem"),
        ("HostConfig", "CapDrop", None, "capabilities"),
        ("HostConfig", "SecurityOpt", None, "no-new-privileges"),
        ("Config", "User", "", "user"),
        ("Config", "Env", ["PATH=/bin", "HTTP_PROXY=http://x"], "settings"),
    ],
)
def test_a_limit_that_is_not_set_stops_the_run(where: str, key: str, value, named: str) -> None:
    check_limits(LOCKED, ["PATH=/bin"])  # all set: fine
    found = copy.deepcopy(LOCKED)
    found[where][key] = value

    with pytest.raises(BoxError, match=named):
        check_limits(found, ["PATH=/bin"])


def test_a_second_mount_or_a_writable_one_stops_the_run() -> None:
    for mounts in (
        [{"Type": "bind", "Destination": "/in", "RW": True}],
        LOCKED["Mounts"] + [{"Type": "bind", "Destination": "/more", "RW": False}],
    ):
        with pytest.raises(BoxError, match="mounts"):
            check_limits({**LOCKED, "Mounts": mounts}, ["PATH=/bin"])


def test_output_that_is_not_the_expected_json_is_refused() -> None:
    assert read_reply(b"hello", 0) == Failure("BadOutput")
    assert read_reply(b"", 1) == Failure("Crashed")
    bad = {"columns": ["a"], "labels": [1], "data": [[{"nested": 1}]]}
    assert read_reply(json.dumps(bad).encode(), 0) == Failure("BadOutput")
    assert read_reply(b'{"error": "KeyError", "line": "cell value"}', 0) == Failure("KeyError")


@pytest.fixture
def messy(tmp_path: Path) -> Path:
    path = tmp_path / "secret_folder" / "messy.csv"
    path.parent.mkdir()
    path.write_text("probe,n,x\n" + "".join(f"p{n},{n},{n}.5\n" for n in range(12)), "utf-8")
    (path.parent / "answer_key.json").write_text("the key", encoding="utf-8")
    return path


def _left_over() -> str:
    return docker("ps", "--all", "--quiet", "--filter", "label=eda-eval=box").stdout.strip()


def _probe(body: str, messy: Path, **more) -> list[str]:
    """Run code whose `probe(results)` lines fill the first column with what happened."""
    code = f"""
import os, socket, subprocess

def attempt(action):
    try:
        action()
    except BaseException as error:
        return "blocked " + type(error).__name__
    return "DONE"

def clean(df):
    results = []
{body}
    df.loc[df.index[: len(results)], "probe"] = results
    return df
"""
    result = run_box(code, messy, **more)
    assert isinstance(result, Table), result
    assert _left_over() == ""
    return [row[0] for row in result.rows]


@needs_box
def test_the_code_cannot_get_online(messy: Path) -> None:
    found = _probe(
        """
    results.append(attempt(lambda: socket.create_connection(("1.1.1.1", 53), timeout=3)))
    results.append(attempt(lambda: socket.getaddrinfo("example.com", 80)))
    results.append(attempt(lambda: socket.create_connection(("host.docker.internal", 80), 3)))
    results.append(",".join(sorted(os.listdir("/sys/class/net"))))
""",
        messy,
    )

    assert all(r.startswith("blocked") for r in found[:3]), found[:3]
    assert found[3] == "lo"  # no network card but the box's own loop


@needs_box
def test_the_code_sees_no_file_of_this_computer_and_no_setting(
    messy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "sk-test-not-real-9999")
    monkeypatch.setenv("QWEN_MODEL", "model-name")
    host = messy.parent.as_posix()
    found = _probe(
        f"""
    results.append(",".join(os.listdir("/in")))
    results.append(attempt(lambda: open({str(messy.parent / "answer_key.json")!r}).read()))
    results.append(attempt(lambda: open({host + "/answer_key.json"!r}).read()))
    results.append(attempt(lambda: open("/in/../in/answer_key.json").read()))
    results.append(str(sorted(k for k in os.environ if "QWEN" in k or "KEY" in k or "PROXY" in k
        or "DASH" in k.upper())))
    results.append(str("sk-test-not-real-9999" in str(dict(os.environ))))
    results.append(attempt(lambda: open("/var/run/docker.sock").read()))
""",
        messy,
    )

    assert found[0] == "data.csv"
    assert all(r.startswith("blocked") for r in found[1:4]), found[1:4]
    assert found[4] in ("[]", "['GPG_KEY']")  # the Python image's own public signing key id
    assert found[5] == "False"
    assert found[6].startswith("blocked")


@needs_box
def test_the_code_cannot_change_the_table_or_write_outside_its_folder(messy: Path) -> None:
    before = messy.read_bytes()
    found = _probe(
        """
    results.append(attempt(lambda: open("/in/data.csv", "w").write("x")))
    results.append(attempt(lambda: os.remove("/in/data.csv")))
    for place in ("/", "/etc/", "/tmp/", "/box/", "/dev/shm/", "/usr/lib/"):
        results.append(attempt(lambda: open(place + "new_file", "w").write("x")))
    results.append(attempt(lambda: open("/out/new_file", "w").write("x")))
""",
        messy,
    )

    assert all(r.startswith("blocked") for r in found[:8]), found[:8]
    assert found[8] == "DONE"  # the one folder it may write to
    assert messy.read_bytes() == before


@needs_box
def test_the_code_runs_as_no_one_in_particular(messy: Path) -> None:
    found = _probe(
        """
    status = dict(l.split(":", 1) for l in open("/proc/self/status").read().splitlines())
    results.append(str(os.getuid()))
    results.append(status["CapEff"].strip())
    results.append(status["NoNewPrivs"].strip())
    results.append(attempt(lambda: os.setuid(0)))
""",
        messy,
    )

    assert found[:3] == ["65534", "0000000000000000", "1"]
    assert found[3].startswith("blocked")


@needs_box
def test_thousands_of_processes_are_stopped(messy: Path) -> None:
    found = _probe(
        """
    started = []
    try:
        for _ in range(3000):
            started.append(subprocess.Popen(["sleep", "60"]))
        results.append(str(len(started)))
    except OSError:
        results.append(str(len(started)))
    for process in started:
        process.kill()
""",
        messy,
    )

    assert 0 < int(found[0]) < PIDS


@needs_box
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("def clean(df):\n    while True:\n        pass\n", {"TimeLimit"}),
        (
            "def clean(df):\n    held = []\n    while True:\n"
            "        held.append(bytearray(50_000_000))\n",
            {"MemoryLimit", "MemoryError"},
        ),
        (
            "import os\ndef clean(df):\n    for fd in range(3, 30):\n        try:\n"
            "            while True:\n                os.write(fd, b'x' * 65536)\n"
            "        except OSError:\n            pass\n    return df\n",
            {"OutputTooLarge"},
        ),
    ],
    ids=["endless loop", "memory hog", "huge output"],
)
def test_code_that_runs_away_is_stopped(messy: Path, code: str, expected: set) -> None:
    result = run_box(code, messy, timeout=30)

    assert isinstance(result, Failure) and result.what in expected, result
    assert _left_over() == ""


@needs_box
def test_an_error_comes_back_as_its_type_and_line_only(messy: Path) -> None:
    code = "def clean(df):\n    cell = df['probe'].iloc[0]\n    raise KeyError(cell)\n"

    assert run_box(code, messy) == Failure("KeyError", 3)
    assert run_box("def clean(df)\n    return df\n", messy) == Failure("SyntaxError", 1)
    assert run_box("x = 1\n", messy) == Failure("NoCleanFunction")
    assert run_box("def clean(df):\n    return 1\n", messy) == Failure("NotADataFrame")
    exits = "import sys\ndef clean(df):\n    sys.exit(0)\n"
    assert run_box(exits, messy) == Failure("SystemExit", 3)


@needs_box
def test_what_the_code_prints_does_not_reach_the_result(messy: Path) -> None:
    code = "def clean(df):\n    print('{\"error\": 1}')\n    return df.iloc[::-1]\n"

    result = run_box(code, messy)

    assert isinstance(result, Table)
    assert result.labels == [1_000_003 + 37 * n for n in range(11, -1, -1)]
    assert result.rows[0] == ["p11", 11, 11.5]


@needs_box
@pytest.mark.parametrize("table", PRESENT)
def test_returning_the_table_unchanged_finds_nothing_and_breaks_nothing(
    table: str, tmp_path: Path
) -> None:
    plant(TABLES / f"{table}.csv", tmp_path, seed=11, recipe=RECIPES[table])
    result = run_box("def clean(df):\n    return df\n", tmp_path / "messy.csv")
    assert isinstance(result, Table), result
    out = tmp_path / "out"
    out.mkdir()

    save_table(result, out, len(result.rows))
    scored = score(TABLES / f"{table}.csv", tmp_path, out)

    for kind, s in scored.types.items():
        assert (s.fixed, s.softened, s.removed, s.found) == (0, 0, 0, 0), kind
    assert (scored.broken, scored.lost) == (0, 0)


# Changes of form that real cleaning code makes and that change no value.
SAME_VALUES = {
    "seattle-weather": """
import pandas as pd

def clean(df):
    return df.assign(date=pd.to_datetime(df["date"]), weather=df["weather"].astype("category"))
""",
    "gapminder": """
def clean(df):
    return df.assign(year=df["year"].astype("float64"), pop=df["pop"].astype("Int64"),
                     country=df["country"].astype("category"))
""",
}


@needs_box
@pytest.mark.parametrize("table", list(SAME_VALUES))
def test_another_form_of_the_same_value_breaks_nothing(table: str, tmp_path: Path) -> None:
    plant(TABLES / f"{table}.csv", tmp_path, seed=11, recipe=RECIPES[table])
    result = run_box(SAME_VALUES[table], tmp_path / "messy.csv")
    assert isinstance(result, Table), result
    out = tmp_path / "out"
    out.mkdir()

    save_table(result, out, len(result.rows))
    scored = score(TABLES / f"{table}.csv", tmp_path, out)

    for kind, s in scored.types.items():
        assert (s.fixed, s.softened, s.removed, s.found) == (0, 0, 0, 0), kind
    assert (scored.broken, scored.lost) == (0, 0)
