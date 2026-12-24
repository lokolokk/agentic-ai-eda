"""Plant the mistakes, then let one cleaner clean the messy file. Scoring is a separate command.

uv run python -m eval.run seattle-weather --cleaner rules
"""

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

from eval.cleaners import simple_rules
from eval.plant import plant

TABLES = Path(__file__).parent / "tables"
SEED = 1
# Folder name -> its column in the score table.
CLEANERS = {"rules": "Simple rules"}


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
    shutil.rmtree(out, ignore_errors=True)  # no file of an older run may be left to be scored
    out.mkdir()
    log = simple_rules(folder / "messy.csv", out)
    sha = hashlib.sha256((folder / "messy.csv").read_bytes()).hexdigest()
    (out / "messy.sha256").write_text(sha, encoding="utf-8")

    undone = sum(o.status == "undone" for o in log.operations)
    print(
        f"Cleaned: {(out / 'cleaned.csv').as_posix()} ({log.rows_before:,} rows -> "
        f"{log.rows_after:,}, {len(log.operations) - undone} applied, {undone} undone)"
    )
    print(f"Score it: uv run python -m eval.score {args.table} --seed {args.seed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
