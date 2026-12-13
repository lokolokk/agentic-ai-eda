"""The eda-agent command: run the pipeline on one CSV."""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from eda_agent.approval import approve_all, parse_answer
from eda_agent.config import Config, ConfigError, load_config
from eda_agent.graph import run_pipeline
from eda_agent.llm import LLMError, Sender
from eda_agent.replay import replay_sender
from eda_agent.schemas import Decision, Operation, Pending
from eda_agent.stages.ingest import IngestError, check_input


class NoTerminalError(Exception):
    """No one is at the keyboard to answer the prompts, and --yes was not given."""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="eda-agent", description="Profile a CSV, find issues and plan the cleaning."
    )
    parser.add_argument("csv", type=Path, help="path to a UTF-8 CSV file")
    parser.add_argument("--question", help="what you want to learn; steers the ranking for now")
    parser.add_argument("--yes", action="store_true", help="approve every proposed operation")
    args = parser.parse_args(argv)

    run_dir = Path("runs") / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    try:
        run_dir.mkdir(parents=True)
    except FileExistsError:
        return _fail(f"run folder already exists: {run_dir.as_posix()}")

    try:
        # Cheap checks first, so a mistake never costs an LLM call.
        check_input(args.csv)
        config, send = _backend()
        if not args.yes and not _has_terminal():
            raise NoTerminalError("no one to approve operations; add --yes")
        report_path = run_pipeline(
            args.csv,
            run_dir,
            config=config,
            decide=approve_all if args.yes else ask_each,
            question=args.question,
            send=send,
        )
    except (IngestError, NoTerminalError, ConfigError, LLMError) as error:
        _drop_if_empty(run_dir)
        return _fail(str(error))
    except (KeyboardInterrupt, EOFError):  # Ctrl+C, or Ctrl+Z / closed input at a prompt
        print(file=sys.stderr)
        _drop_if_empty(run_dir)
        print(f"Stopped. Files written so far are kept in {run_dir.as_posix()}", file=sys.stderr)
        return 130

    print(f"Report: {report_path.as_posix()}")
    return 0


def _has_terminal() -> bool:
    """True only if a person can type here. On Windows `isatty()` is also True for NUL."""
    if not sys.stdin.isatty():
        return False
    if sys.platform != "win32":
        return True
    import ctypes
    import msvcrt

    mode = ctypes.c_uint32()  # GetConsoleMode only works on a real console
    handle = msvcrt.get_osfhandle(sys.stdin.fileno())
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))


def _drop_if_empty(run_dir: Path) -> None:
    if not any(run_dir.iterdir()):
        run_dir.rmdir()


def describe(operation: Operation) -> str:
    """The operation in plain words, for a prompt."""
    column = operation.column
    match operation.op:
        case "drop_duplicates":
            return "drop duplicate rows"
        case "drop_rows_where":
            if operation.operator == "is_missing":
                return f"drop rows where {column} is missing"
            return f"drop rows where {column} {operation.operator} {operation.value}"
        case "trim_whitespace":
            return f"trim spaces in {column}"
        case "blank_to_missing":
            return f"turn blank {column} values into missing"
        case "parse_type":
            return f"convert {column} to {operation.target_type}"
        case "fill_missing":
            how = operation.value if operation.method == "fixed" else operation.method
            return f"fill missing {column} with {how}"
        case "merge_categories":
            return f"merge {len(operation.mapping)} spellings in {column}"
        case "cap_outliers":
            return f"cap outliers in {column} ({operation.method})"


def prompt_line(p: Pending) -> str:
    """One line per operation: what it does, how much it touches, what to type."""
    action = describe(p.operation)
    if p.operation.op == "drop_duplicates":
        action = f"drop {p.impact.count} duplicate rows"
    size = f"{p.impact.count} {p.impact.unit} ({p.impact.pct:.2f}%)"
    if p.impact.detail:
        size += f", {p.impact.detail}"
    question = "restore and apply? y/n/note: " if p.restore else "y/n/note: "
    return f"{action}   -> {size}   {question}"


def ask_each(pending: list[Pending]) -> list[Decision]:
    """Ask the user about each waiting operation, one at a time. Typed answers are `you`."""
    decisions = []
    for p in pending:
        label = f"{p.issue_id} dismissed" if p.restore else f"{p.issue_id} {p.severity}"
        print(f"{label}: {p.explanation}")
        while (answer := parse_answer(input(prompt_line(p)))) is None:
            print("Please answer y or n, then an optional note.")
        approved, note = answer
        decisions.append(Decision(issue_id=p.issue_id, approved=approved, note=note, source="you"))
    return decisions


def _backend() -> tuple[Config, Sender | None]:
    """Real Qwen from the environment, or saved replies if EDA_AGENT_REPLIES names a folder."""
    replies = os.environ.get("EDA_AGENT_REPLIES")
    if replies:
        print(f"Using saved replies from {replies}: no Qwen calls", file=sys.stderr)
        return Config(api_key="replay", base_url="replay", model="replay"), replay_sender(
            Path(replies)
        )
    return load_config(), None


def _fail(message: str) -> int:
    print(f"Error: {message}", file=sys.stderr)
    return 1
