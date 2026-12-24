"""Plant the mistakes, then let one cleaner clean the messy file. Scoring is a separate command.

uv run python -m eval.run seattle-weather --cleaner rules
uv run --env-file .env python -m eval.run seattle-weather --cleaner system   (paid Qwen calls)

A real run saves Qwen's replies in its `replies` folder. To run it again for free, set
EDA_AGENT_REPLIES to that folder.
"""

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from eda_agent.backend import backend
from eda_agent.config import ConfigError
from eda_agent.llm import LLMError, qwen_sender
from eda_agent.replay import recording_sender
from eda_agent.schemas import CleaningLog
from eda_agent.stages.ingest import IngestError
from eval.cleaners import our_system, simple_rules
from eval.plant import plant

TABLES = Path(__file__).parent / "tables"
SEED = 1
# Folder name -> its column in the score table.
CLEANERS = {"rules": "Simple rules", "system": "Our system"}


class RepliesExist(Exception):
    """A real run would overwrite replies that were paid for."""


def seed_dir(table: str, seed: int) -> Path:
    """Where one planted copy and what was done with it live. `runs/` is not committed."""
    return Path("runs") / "eval" / table / f"seed-{seed}"


def parser(prog: str, description: str) -> argparse.ArgumentParser:
    """The two arguments `eval.run` and `eval.score` share."""
    tables = sorted(p.stem for p in TABLES.glob("*.csv"))
    found = argparse.ArgumentParser(prog=prog, description=description)
    found.add_argument("table", choices=tables, help="a clean table in eval/tables")
    found.add_argument("--seed", type=int, default=SEED, help="which planted copy (default 1)")
    return found


def main(argv: list[str] | None = None) -> int:
    args_parser = parser("eval.run", "Plant the mistakes and run one cleaner.")
    args_parser.add_argument("--cleaner", required=True, choices=sorted(CLEANERS))
    args = args_parser.parse_args(argv)

    folder = seed_dir(args.table, args.seed)
    folder.mkdir(parents=True, exist_ok=True)
    plant(TABLES / f"{args.table}.csv", folder, seed=args.seed)

    out = folder / args.cleaner
    try:
        if args.cleaner == "rules":
            _clear(out)
            log = simple_rules(folder / "messy.csv", out)
        else:
            log = _our_system(folder / "messy.csv", out)
    except (ConfigError, IngestError, LLMError, RepliesExist) as error:
        print(f"Error: {error}", file=sys.stderr)
        if isinstance(error, LLMError):
            _print_usage(out)  # the calls made before it failed still count
        return 1
    sha = hashlib.sha256((folder / "messy.csv").read_bytes()).hexdigest()
    (out / "messy.sha256").write_text(sha, encoding="utf-8")
    if args.cleaner == "system":
        _print_usage(out)

    undone = sum(o.status == "undone" for o in log.operations)
    print(
        f"Cleaned: {(out / 'cleaned.csv').as_posix()} ({log.rows_before:,} rows -> "
        f"{log.rows_after:,}, {len(log.operations) - undone} applied, {undone} undone)"
    )
    print(f"Score it: uv run python -m eval.score {args.table} --seed {args.seed}")
    return 0


def _our_system(messy_csv: Path, out: Path) -> CleaningLog:
    """Run our system on real Qwen, saving each reply, or on the folder EDA_AGENT_REPLIES names."""
    config, send = backend()  # first: a missing setting must not cost an older result
    if send is None:
        replies = out / "replies"
        if replies.is_dir() and any(replies.iterdir()):
            raise RepliesExist(
                f"{replies.as_posix()} already holds Qwen replies. Run it again for free with "
                "EDA_AGENT_REPLIES set to that folder, or move it away to ask Qwen again."
            )
        send = recording_sender(qwen_sender(config), replies)
    _clear(out)
    return our_system(messy_csv, out, config=config, send=send)


def _clear(out: Path) -> None:
    """No file of an older run may be left to be scored. Saved replies stay."""
    out.mkdir(exist_ok=True)
    for path in out.iterdir():
        if path.name == "replies":
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def _print_usage(out: Path) -> None:
    """Qwen calls (retries count) and tokens, from the run's own log."""
    path = out / "llm_log.jsonl"
    if not path.is_file():
        return
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if any(line["input_tokens"] is None for line in lines):
        print("Ran on saved replies: no Qwen calls")
        return
    calls = sum(line["retries"] + 1 for line in lines)
    print(
        f"Qwen: {calls} calls, {sum(line['input_tokens'] for line in lines):,} input tokens, "
        f"{sum(line['output_tokens'] for line in lines):,} output tokens"
    )


if __name__ == "__main__":
    sys.exit(main())
