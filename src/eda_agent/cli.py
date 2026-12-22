"""The eda-agent command: run the pipeline on one CSV."""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from eda_agent.approval import approve_all, describe, describe_impact, parse_answer
from eda_agent.config import Config, ConfigError, load_config
from eda_agent.graph import (
    build_chat_graph,
    chat_message,
    chat_resume,
    chat_start,
    chat_state,
    run_pipeline,
    run_pipeline_state,
)
from eda_agent.llm import LLMError, Sender, TooManySteps
from eda_agent.replay import replay_sender
from eda_agent.schemas import CleaningLog, Decision, Pending, RedoAsk, SavedInsights
from eda_agent.stages.ingest import IngestError, check_input
from eda_agent.stages.mask import HIDDEN
from eda_agent.stages.sql import CANNOT_COUNT
from eda_agent.steps import add_followup_step, followup_rows, rows_text


class NoTerminalError(Exception):
    """No one is at the keyboard to answer the prompts, and --yes was not given."""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="eda-agent",
        description="Profile a CSV, clean it with your approval, then chart and summarize it.",
    )
    parser.add_argument("csv", type=Path, help="path to a UTF-8 CSV file")
    parser.add_argument(
        "--question", help="what you want to learn; steers the fixes and gets a checked answer"
    )
    parser.add_argument("--yes", action="store_true", help="approve every proposed operation")
    parser.add_argument(
        "--chat",
        action="store_true",
        help="ask what you want to find out first, then take follow-up questions after the report",
    )
    args = parser.parse_args(argv)
    # Piped output on Windows is cp1252, which cannot write ✓, → or non-Latin group names.
    if reconfigure := getattr(sys.stdout, "reconfigure", None):
        reconfigure(encoding="utf-8")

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
        question = args.question
        if args.chat and question is None:
            question = _ask_question()
        run = {
            "config": config,
            "decide": approve_all if args.yes else ask_each,
            "question": question,
            "send": send,
        }
        if args.chat:
            state = run_pipeline_state(args.csv, run_dir, **run)
            report_path = state["report_path"]
        else:
            report_path = run_pipeline(args.csv, run_dir, **run)
    except (IngestError, NoTerminalError, ConfigError, LLMError) as error:
        _drop_if_empty(run_dir)
        return _fail(str(error))
    except (KeyboardInterrupt, EOFError):  # Ctrl+C, or Ctrl+Z / closed input at a prompt
        print(file=sys.stderr)
        if _drop_if_empty(run_dir):
            message = "Stopped. Nothing was written."
        else:
            message = f"Stopped. Files written so far are kept in {run_dir.as_posix()}"
        print(message, file=sys.stderr)
        return 130

    _print_run(run_dir, report_path, question)
    return _chat(state, config, send, run_dir) if args.chat else 0


def _print_run(folder: Path, report_path: Path, question: str | None) -> None:
    """What a run (or a re-clean attempt) left in `folder`: cleaned file, answer, report."""
    log_path = folder / "cleaning_log.json"
    if log_path.is_file():  # a run that cleaned leaves one; a stand-in pipeline may not
        log = CleaningLog.model_validate_json(log_path.read_text(encoding="utf-8"))
        applied = sum(o.status == "applied" for o in log.operations)
        print(
            f"Cleaned: {(folder / 'cleaned.csv').as_posix()} "
            f"({log.rows_after:,} rows, {applied} applied, {len(log.operations) - applied} undone)"
        )
    counts = ""
    insights_path = folder / "insights.json"
    if insights_path.is_file():  # no file, no counts: a stand-in pipeline may not leave one
        saved = SavedInsights.model_validate_json(insights_path.read_text(encoding="utf-8"))
        if question:
            print(_answer_line(saved))
        counts = _counts(saved)
    print(f"Report: {report_path.as_posix()}{counts}")


def _ask_question() -> str | None:
    """The opening question. Enter, or the end of the input, skips it."""
    try:
        typed = input("What do you want to find out? (Enter to skip) ").strip()
    except EOFError:
        return None
    return typed or None


def _chat(state: dict, config: Config, send: Sender | None, run_dir: Path) -> int:
    """Take follow-up questions until `quit` or the end of the input (ADR-0016, plan rule 11)."""
    graph = build_chat_graph(config, send)
    start: dict | None = chat_start(state)  # with the first message only: it holds the memory
    shown: Path | None = None  # the follow-up folder on screen: the one `add` adds
    while True:
        try:
            message = input("Ask a follow-up: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if message.lower() == "quit":
            return 0
        if not message:
            continue
        if message.lower() == "add":  # the answer on screen goes into the report (T10)
            if shown is None:
                print("Nothing to add yet: ask a question first.")
            else:
                try:
                    print(add_followup_step(chat_state(graph, run_dir.name), shown))
                except Exception as error:  # a full disk, a locked file: the chat goes on
                    _print_crash(error)
            continue
        shown = None  # until this message gives an answer; a failed one leaves nothing to add
        try:
            result = chat_message(graph, run_dir.name, message, start=start)
            while "__interrupt__" in result:  # a re-clean asks "Redo?" before it spends more calls
                ask = RedoAsk.model_validate(result["__interrupt__"][0].value)
                result = chat_resume(graph, run_dir.name, ask_redo(ask))
        except KeyboardInterrupt:  # Ctrl+C while a message is running
            print(file=sys.stderr)
            print(
                f"Stopped. Files written so far are kept in {run_dir.as_posix()}", file=sys.stderr
            )
            return 130
        except TooManySteps as error:
            print(error)
            start = None  # the stopped message already saved the start
            continue
        except LLMError as error:  # Qwen could not answer this one: the chat goes on
            print(f"Error: {_one_line(str(error))}", file=sys.stderr)
            start = None
            continue
        except Exception as error:  # a tool crashed (a DuckDB or file error): the chat goes on
            _print_crash(error)
            start = None
            continue
        start = None
        shown = result["followup"]  # None for a Can't do, a re-clean or a "no"
        if result["attempt"]:  # a finished re-clean: the new cleaned file, answer and report
            attempt = result["attempt"]
            _print_run(attempt, attempt / "report.html", result["question"])
        if result["followup"]:
            _show_follow_up(result["followup"])
            if result["picked"].tool == "sql":  # the rows are in result.csv, not in the state
                folder = result["followup"]
                text = rows_text(*followup_rows(folder), folder / "result.csv")
                print(_plain(text))
        if result["reply"]:  # a Can't do line, or the AI's answer to a re-clean
            print(_plain(result["reply"]))


def _plain(text: str) -> str:
    """Text from Qwen or the data, safe to print: a control character (an escape code that clears
    the screen, a bell) becomes a space. Lines stay lines."""
    return "\n".join(
        "".join(c if c.isprintable() else " " for c in line) for line in text.splitlines()
    )


def _one_line(text: str) -> str:
    return " ".join(_plain(text).split())


def _print_crash(error: Exception) -> None:
    """One line for a crash: the kind of error only. Its text can quote a cell of the data."""
    print(
        f"Error: that message failed ({type(error).__name__}). The chat goes on.", file=sys.stderr
    )


def redo_lines(ask: RedoAsk) -> list[str]:
    """What `y` would change, in code's words: the steps to approve, the ones that run alone, and
    the ones no longer planned (the rows they dropped before are kept)."""
    lines = ["This needs different cleaning:"]
    lines += [f"  new: {describe(p.operation)} -> {describe_impact(p.impact)}" for p in ask.pending]
    lines += [f"  also, by itself: {describe(op)}" for op in ask.also_runs]
    lines += [f"  no longer planned: {describe(op)}" for op in ask.dropped]
    return lines


def ask_redo(ask: RedoAsk) -> bool:
    """Show the changes and ask once. Only y or yes is a yes: an empty line, the end of the input or
    anything else leaves the cleaning as it was."""
    print(_plain("\n".join(redo_lines(ask))))
    try:
        answer = input("Redo? [y/n] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes")


def _show_follow_up(folder: Path) -> None:
    """The checked claims of a chart follow-up and where its chart is."""
    saved = SavedInsights.model_validate_json((folder / "insights.json").read_text("utf-8"))
    kept = [c for c in saved.claims if c.kept]
    answer = next((c for c in kept if c.claim.answer), None)
    if answer is None:
        if saved.cannot_answer == CANNOT_COUNT:
            print(CANNOT_COUNT)  # code's line: nothing was written, so there is no answer to miss
        elif saved.cannot_answer:
            print(f"Can't answer: {_one_line(saved.cannot_answer)}")
        else:
            print("No checked answer")
    for checked in sorted(kept, key=lambda c: not c.claim.answer):
        print(f"✓ {_one_line(checked.claim.text)}")
        for note in checked.notes:
            print(f"  {_plain(note)}")
    lost = [c for c in saved.claims if not c.kept]
    hidden = sum(c.found == HIDDEN for c in lost)
    reasons = (
        (len(lost) - hidden, "the numbers could not be confirmed"),
        (hidden, "hidden from the AI (fewer than 5 rows behind it)"),
    )
    for count, why in reasons:
        if count:
            print(f"{count} {'claim' if count == 1 else 'claims'} dropped: {why}")
    if (folder / "chart.html").is_file():  # a SQL answer has no chart
        print(f"Chart: {(folder / 'chart.html').as_posix()}")


def _answer_line(saved: SavedInsights) -> str:
    """The answer code checked, or why there is none."""
    answer = next((c for c in saved.claims if c.claim.answer), None)
    if answer and answer.kept:
        return f"Answer: {_one_line(answer.claim.text)}"
    if saved.cannot_answer:
        return f"Answer: can't answer: {_one_line(saved.cannot_answer)}"
    return "Answer: no checked answer"


def _counts(saved: SavedInsights) -> str:
    findings = sum(c.kept and not c.claim.answer for c in saved.claims)
    dropped = sum(not c.kept for c in saved.claims)
    return f" ({findings} findings, {saved.charts} charts, {dropped} dropped)"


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


def _drop_if_empty(run_dir: Path) -> bool:
    """Remove the run folder if nothing was written to it. True if it was removed."""
    if any(run_dir.iterdir()):
        return False
    run_dir.rmdir()
    return True


def prompt_line(p: Pending) -> str:
    """One line per operation: what it does, how much it touches, what to type."""
    action = describe(p.operation)
    if p.operation.op == "drop_duplicates":
        action = f"drop {p.impact.count} duplicate rows"
    size = describe_impact(p.impact)
    question = "restore and apply? y/n/note: " if p.restore else "y/n/note: "
    return _plain(f"{action}   -> {size}   ") + question


def ask_each(pending: list[Pending]) -> list[Decision]:
    """Ask the user about each waiting operation, one at a time. Typed answers are `you`."""
    decisions = []
    for p in pending:
        label = f"{p.issue_id} dismissed" if p.restore else f"{p.issue_id} {p.severity}"
        print(f"{label}: {_plain(p.explanation)}")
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
    print(f"Error: {_one_line(message)}", file=sys.stderr)
    return 1
