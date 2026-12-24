"""The locked box: run code nobody has read on a messy table (plan rule 19). It fails closed.

    uv run python -m eval.box build

The box ends itself a little after our own time limit, so a killed run leaves none running.

The box is a Docker container with no network, a read-only filesystem, no settings passed in, a
user that is not an admin, and limits on time, memory and processes. The messy table is a copy,
mounted read-only. The one writable folder is an empty one in memory. The result comes back as
JSON on its output, with a size limit, and is checked here before anything reads it.

The code is never run in this process. If a limit cannot be set, the code does not run.
"""

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import duckdb

from eda_agent.stages.impact import quote
from eda_agent.stages.ingest import ingest

IMAGE_DIR = Path(__file__).parent / "box_image"
LABEL = "eda-eval=box"  # every container the eval makes carries it
TIMEOUT_SECONDS = 120
GRACE_SECONDS = 30  # the box's own limit is this long after ours
OLD_SECONDS = TIMEOUT_SECONDS + GRACE_SECONDS + 60  # no box of ours lives this long
TIMER = ["timeout", "-s", "KILL"]  # the image's entry point: process 1 in the box
HARNESS = ["python", "-I", "/box/harness.py"]
MEMORY = 1024**3
PIDS = 128
CPUS = 2
OUTPUT_BYTES = 50 * 1024**2
OUT_FOLDER_BYTES = 64 * 1024**2
USER = "65534:65534"  # "nobody"
FIRST_LABEL, LABEL_STEP = 1_000_003, 37  # unusual row labels, so a reset index is noticed


class BoxError(Exception):
    """The box itself could not run: Docker is off, the image is missing or a limit was not set.

    Not the code's fault, so it is never counted against a cleaner: the run stops.
    """


@dataclass(frozen=True)
class Table:
    """What came back: `labels[n]` is the row label of `rows[n]`."""

    columns: list[str]
    labels: list[int]
    rows: list[list]


@dataclass(frozen=True)
class Failure:
    """The code did not give a table. `what` is an error's type or the limit it hit."""

    what: str
    line: int | None = None


def image_tag() -> str:
    """The image's name holds a hash of its files, so a changed box is never run as the old one."""
    files = sorted(p for p in IMAGE_DIR.iterdir() if p.is_file())
    together = b"".join(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n") for p in files)
    return f"eda-eval-box:{hashlib.sha256(together).hexdigest()[:12]}"


def docker(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            ["docker", *args], capture_output=True, text=True, encoding="utf-8", timeout=timeout
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
        raise BoxError(f"Docker did not answer ({type(error).__name__}): is it running?") from None


def answer(*args: str) -> str:
    """What Docker says to a question it must be able to answer."""
    done = docker(*args)
    if done.returncode != 0 or not done.stdout.strip():
        raise BoxError(f"Docker gave no answer to `{args[0]}`: is it running?")
    return done.stdout


def inspect(*args: str) -> dict:
    """What `docker inspect` (or `image inspect`) shows of one thing."""
    command = ("image", "inspect") if args[0] == "image" else ("inspect",)
    try:
        return json.loads(answer(*command, args[-1]))[0]
    except (ValueError, LookupError, TypeError):
        raise BoxError("Docker's answer to `inspect` could not be read") from None


def image_ready() -> bool:
    try:
        return docker("image", "inspect", image_tag()).returncode == 0
    except BoxError:
        return False


def check_ready() -> None:
    """One clear line if the box cannot run."""
    if docker("version", "--format", "{{.Server.Version}}").returncode != 0:
        raise BoxError("Docker is not running: start Docker Desktop and run this again")
    if not image_ready():
        raise BoxError("the box image is missing: run `uv run python -m eval.box build`")
    remove_old_boxes()


def remove_old_boxes(older_than: float = OLD_SECONDS, label: str | None = None) -> None:
    """Remove containers with our label that no run can still be using. Only ours carry it."""
    found = docker("ps", "--all", "--quiet", "--filter", f"label={label or LABEL}").stdout.split()
    if not found:
        return
    # Docker's own clock: the clock of its virtual machine can drift from this computer's.
    now = _moment(answer("info", "--format", "{{.SystemTime}}"))
    for name in found:
        made = docker("inspect", "--format", "{{.Created}}", name)
        if made.returncode == 0 and (now - _moment(made.stdout)).total_seconds() > older_than:
            docker("rm", "--force", name)


def _moment(text: str) -> datetime:
    try:
        return datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", text.strip()))
    except ValueError:
        raise BoxError("Docker gave a time that could not be read") from None


def labels_for(count: int) -> list[int]:
    return [FIRST_LABEL + LABEL_STEP * n for n in range(count)]


def column_types(messy_csv: Path) -> tuple[dict[str, str], int]:
    """(pandas type for each column, the number of rows), from the same `ingest` as every
    cleaner. Whole numbers and decimals are numbers; everything else is text."""
    with tempfile.TemporaryDirectory() as folder, duckdb.connect() as con:
        parquet = ingest(messy_csv, Path(folder))
        con.read_parquet(str(parquet)).create_view("data")
        described = con.execute("DESCRIBE data").fetchall()
        rows = con.execute("SELECT count(*) FROM data").fetchall()[0][0]
    types = {"BIGINT": "int64", "DOUBLE": "float64"}
    return {name: types.get(dtype, "str") for name, dtype, *_ in described}, rows


def run_box(
    code: str, messy_csv: Path, *, timeout: int = TIMEOUT_SECONDS, inner: int | None = None
) -> Table | Failure:
    """Run `clean(df)` from `code` on a copy of the messy table, inside the box.

    `timeout` is our limit, `inner` the box's own, which still holds if this process is killed.
    """
    inner = inner or timeout + GRACE_SECONDS
    check_ready()
    types, count = column_types(messy_csv)
    request = json.dumps({"code": code, "types": types, "labels": labels_for(count)})
    name = f"eda-eval-box-{uuid.uuid4().hex[:12]}"
    with tempfile.TemporaryDirectory(prefix="eda_box_") as folder:
        shutil.copyfile(messy_csv, Path(folder) / "data.csv")  # and nothing else goes in
        try:
            _create(name, Path(folder), inner)
            return _start(name, request.encode("utf-8"), timeout, inner)
        finally:
            docker("rm", "--force", name)  # only the container made just above


def _create(name: str, folder: Path, inner: int) -> None:
    made = docker(
        "create",
        "--interactive",
        f"--name={name}",
        f"--label={LABEL}",
        "--network=none",
        "--read-only",
        f"--user={USER}",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--pids-limit={PIDS}",
        f"--memory={MEMORY}",
        f"--memory-swap={MEMORY}",  # the same: no swap
        f"--cpus={CPUS}",
        "--ipc=none",  # no shared memory folder
        f"--tmpfs=/out:rw,noexec,nosuid,nodev,mode=1777,size={OUT_FOLDER_BYTES}",
        "--workdir=/out",
        "--log-driver=none",  # a huge output must not fill the disk
        f"--mount=type=bind,source={folder},target=/in,readonly",
        image_tag(),
        str(inner),
        *HARNESS,
    )
    if made.returncode != 0 or "warning" in made.stderr.lower():
        raise BoxError(f"the box could not be made: {made.stderr.strip()[:300]}")
    found = inspect(name)
    image = inspect("image", image_tag())
    check_limits(found, image["Config"].get("Env") or [])
    check_timer(found, inner)


def check_timer(found: dict, inner: int) -> None:
    """The box must end itself: read back that it starts under its own time limit."""
    config = found["Config"]
    if config.get("Entrypoint") != TIMER or config.get("Cmd") != [str(inner), *HARNESS]:
        raise BoxError("the box's own time limit is not set, so the code did not run")


def check_limits(found: dict, image_env: list[str]) -> None:
    """Docker can warn and carry on without a limit, so read back what it really set."""
    host, config = found["HostConfig"], found["Config"]
    mounts = [(m["Destination"], m["RW"]) for m in found.get("Mounts", []) if m["Type"] == "bind"]
    wrong = [
        name
        for name, ok in (
            ("network", host.get("NetworkMode") == "none"),
            ("read-only filesystem", host.get("ReadonlyRootfs") is True),
            ("user", config.get("User") == USER),
            ("capabilities", host.get("CapDrop") == ["ALL"] and not host.get("CapAdd")),
            ("privileged", host.get("Privileged") is False),
            ("no-new-privileges", "no-new-privileges" in (host.get("SecurityOpt") or [])),
            ("processes", host.get("PidsLimit") == PIDS),
            ("memory", host.get("Memory") == MEMORY and host.get("MemorySwap") == MEMORY),
            ("CPUs", host.get("NanoCpus") == CPUS * 10**9),
            ("shared memory", host.get("IpcMode") == "none"),
            ("log", host.get("LogConfig", {}).get("Type") == "none"),
            ("mounts", mounts == [("/in", False)] and not host.get("Devices")),
            # Docker's own settings can add proxy variables: nothing beyond the image's own.
            ("settings", sorted(config.get("Env") or []) == sorted(image_env)),
        )
        if not ok
    ]
    if wrong:
        raise BoxError(f"the box is not locked, so the code did not run: {', '.join(wrong)}")


def _start(name: str, request: bytes, timeout: int, inner: int) -> Table | Failure:
    started = time.monotonic()
    process = subprocess.Popen(
        ["docker", "start", "--attach", "--interactive", name],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    output = bytearray()
    too_big = threading.Event()

    def send() -> None:
        try:
            process.stdin.write(request)
            process.stdin.close()
        except OSError:  # the box is already gone; the exit says why
            pass

    def receive() -> None:  # reads to the end, or Docker would block; keeps the first 50 MB
        while chunk := process.stdout.read(65536):
            if len(output) + len(chunk) > OUTPUT_BYTES:
                too_big.set()
            elif not too_big.is_set():
                output.extend(chunk)

    threads = [threading.Thread(target=send, daemon=True)]
    threads.append(threading.Thread(target=receive, daemon=True))
    for thread in threads:
        thread.start()
    late = False
    deadline = time.monotonic() + timeout
    while process.poll() is None:
        late = time.monotonic() > deadline
        if late or too_big.is_set():
            process.kill()  # first the reader, so a flood of output cannot hold Docker up
            docker("kill", name)
            break
        time.sleep(0.1)
    process.wait()
    for thread in threads:
        thread.join(timeout=30)
    if too_big.is_set():
        return Failure("OutputTooLarge")
    if late:
        return Failure("TimeLimit")
    state = inspect(name)["State"]
    if state.get("OOMKilled"):
        return Failure("MemoryLimit")
    if time.monotonic() - started >= inner:  # the box's own limit ended it
        return Failure("TimeLimit")
    return read_reply(bytes(output), state.get("ExitCode"))


def read_reply(output: bytes, exit_code: int | None) -> Table | Failure:
    """The box's JSON, checked before anything uses it: the code can write what it likes."""
    try:
        reply = json.loads(output)
        if not isinstance(reply, dict):
            raise ValueError("not an object")
        if "error" in reply:
            line = reply.get("line")
            return Failure(str(reply["error"]), line if isinstance(line, int) else None)
        columns, labels, rows = reply["columns"], reply["labels"], reply["data"]
        good = (
            all(isinstance(part, list) for part in (columns, labels, rows))
            and all(isinstance(c, str) and _can_write(c) for c in columns)
            and all(type(v) is int for v in labels)
            and len(labels) == len(rows)
            and all(isinstance(r, list) and len(r) == len(columns) for r in rows)
            and all(_usable(v) for r in rows for v in r)
        )
    except (ValueError, TypeError, KeyError, RecursionError, MemoryError):
        good = False
    if not good:
        return Failure("Crashed" if exit_code else "BadOutput")
    return Table(columns, labels, rows)


def _can_write(text: str) -> bool:
    """False for half of a character pair on its own, which no file can hold."""
    try:
        text.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _usable(value: object) -> bool:
    """One cell: nothing, a truth value, text, or a number a column can hold."""
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, str):
        return _can_write(value)
    if isinstance(value, int):
        return -(2**63) <= value < 2**63
    return isinstance(value, float) and math.isfinite(value)


def save_table(table: Table, out_dir: Path, rows_in: int) -> Failure | None:
    """Write `cleaned.parquet`, `cleaned.csv` and `cleaned_rows.parquet`, as every cleaner does.

    The labels must be row labels that went in, each once: check that first. Every value is kept as
    text; the scorer reads it as the clean column's type. A missing value stays missing.

    A table that cannot be stored gives `Failure("BadOutput")`. A file that cannot be written
    raises: that is not the code's fault.
    """
    number_of = {label: n for n, label in enumerate(labels_for(rows_in))}
    with duckdb.connect() as con:
        try:
            columns = ", ".join(f"{quote(name)} VARCHAR" for name in table.columns)
            con.execute(f"CREATE TABLE cleaned (input_row BIGINT, {columns})")
            marks = ", ".join("?" for _ in range(len(table.columns) + 1))
            values = [
                [number_of[label], *(None if v is None else str(v) for v in row)]
                for label, row in zip(table.labels, table.rows, strict=True)
            ]
            if values:
                con.executemany(f"INSERT INTO cleaned VALUES ({marks})", values)
        except (duckdb.Error, ValueError, TypeError, KeyError, OverflowError):
            return Failure("BadOutput")
        kept = con.sql("SELECT * EXCLUDE (input_row) FROM cleaned")
        kept.write_parquet(str(out_dir / "cleaned.parquet"))
        kept.write_csv(str(out_dir / "cleaned.csv"), header=True)
        con.sql("SELECT input_row FROM cleaned").write_parquet(
            str(out_dir / "cleaned_rows.parquet")
        )
    return None


def build() -> int:
    """Build the image from the pinned base and the hashed packages. This downloads them once."""
    done = subprocess.run(["docker", "build", "--tag", image_tag(), str(IMAGE_DIR)])
    if done.returncode == 0:
        print(f"Built {image_tag()}")
    return done.returncode


if __name__ == "__main__":
    if sys.argv[1:] != ["build"]:
        sys.exit("usage: uv run python -m eval.box build")
    sys.exit(build())
