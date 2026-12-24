"""The full run: every table, 3 rounds, every cleaner. It goes on where it stopped.

uv run python -m eval.full run --cleaners rules         free: no Qwen, no Docker
uv run --env-file .env python -m eval.full run          all cleaners (paid Qwen calls, Docker)
uv run python -m eval.full summary                      the scores, printed and saved

Each reply from Qwen is saved, so a run that stops never pays twice. All calls are counted in one
file, over every restart and the trial, and no more than 60 are ever made. A cleaner's folder is
finished when its `messy.sha256` is written, which is the last step.
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

import openai

from eda_agent.config import Config, ConfigError, load_config
from eda_agent.llm import TIMEOUT_SECONDS, Answer, LLMError, Sender, qwen_sender
from eda_agent.replay import fingerprint
from eda_agent.stages.ingest import IngestError
from eval.box import BoxError, check_ready, run_box
from eval.cleaners import both_policies, simple_rules
from eval.coder import CallFailed, ai_code, write_unchanged
from eval.plant import plant
from eval.recipes import RECIPES
from eval.score import Score, score, table_text
from eval.summary import merged, summary_text

TABLES = Path(__file__).parent / "tables"
HOME = Path(__file__).parents[1] / "runs" / "eval-full"
SEEDS = (11, 12, 13)  # the three rounds, fixed before the real run; the trial uses another
CALL_LIMIT = 60
# Folder name -> its column in the score table.
CLEANERS = {
    "rules": "Simple rules",
    "yes": "Yes to all",
    "careful": "Careful manager",
    "code": "Any code",
}
# What --cleaners takes -> the folders it fills. Our AI is asked once for both policies.
GROUPS = {"rules": ("rules",), "system": ("yes", "careful"), "code": ("code",)}


class LimitReached(Exception):
    """One more call would pass the limit. It was not made."""


class Stale(Exception):
    """A saved reply answers another question than the one asked now."""


class Ledger:
    """One line for each request sent to Qwen, written before it is sent."""

    def __init__(self, path: Path, limit: int) -> None:
        self.path, self.limit = path, limit

    def count(self) -> int:
        if not self.path.is_file():
            return 0
        return len(self.path.read_text(encoding="utf-8").splitlines())

    def take(self, what: str) -> None:
        if self.count() >= self.limit:
            raise LimitReached(
                f"stopped at the limit of {self.limit} Qwen calls: ask the user before going on"
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"call": what}) + "\n")


def saved_sender(
    folder: Path, ledger: Ledger, real: Callable[[], Sender] | None, what: str
) -> Sender:
    """Play the replies saved in `folder`, then ask Qwen and save each new one.

    The whole answer is kept (also why it ended), so a replay goes the same way as the real call.
    `real` None means no call may be made.
    """
    used: dict[str, int] = {}

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        used[name] = used.get(name, 0) + 1
        path = folder / f"{name}.{used[name]}.json"
        asked = fingerprint(messages, schema)
        if path.is_file():
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved.pop("fingerprint") != asked:
                raise Stale(f"the saved reply {path.as_posix()} no longer fits what is asked")
            return Answer(**saved)
        if real is None:
            raise Stale(f"no saved reply {path.name} in {folder.as_posix()}, and none may be made")
        sender = real()  # before the count: a missing setting is not a call
        ledger.take(f"{what} {name} {used[name]}")
        answer = sender(messages, name, schema)
        folder.mkdir(parents=True, exist_ok=True)
        half = path.with_suffix(".part")
        half.write_text(json.dumps({"fingerprint": asked, **vars(answer)}), encoding="utf-8")
        os.replace(half, path)  # a stop halfway must not leave half a reply
        return answer

    return send


def real_sender(config: Config) -> Sender:
    """Qwen with no retries of its own, so one request is one counted call."""
    client = openai.OpenAI(
        api_key=config.api_key.get_secret_value(),
        base_url=config.base_url,
        max_retries=0,
        timeout=TIMEOUT_SECONDS,
    )
    return qwen_sender(config, client)


def _done(out: Path, messy: Path) -> bool:
    mark = out / "messy.sha256"
    return mark.is_file() and mark.read_text(encoding="utf-8") == _sha(messy)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fresh(folder: Path) -> Path:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


def _clean_one(
    group: str,
    folder: Path,
    what: str,
    ledger: Ledger,
    config: Config,
    real: Callable[[], Sender] | None,
) -> None:
    """Run one group of cleaners on the messy table in `folder`."""
    messy = folder / "messy.csv"
    outs = [_fresh(folder / name) for name in GROUPS[group]]
    if group == "rules":
        simple_rules(messy, outs[0])
    else:
        send = saved_sender(folder / "replies" / group, ledger, real, f"{what} {group}")
        if group == "code":
            ai_code(messy, outs[0], config=config, send=send, run=run_box)
        else:
            _our_ai(messy, outs, config, send)
    sha = _sha(messy)
    for out in outs:
        (out / "messy.sha256").write_text(sha, encoding="utf-8")


def _our_ai(messy: Path, outs: list[Path], config: Config, send: Sender) -> None:
    def call(messages: list[dict], name: str, schema: dict) -> Answer:
        try:
            return send(messages, name, schema)
        except LLMError as error:
            raise CallFailed(str(error)) from None

    try:
        both_policies(messy, *outs, config=config, send=call)
    except LLMError as error:  # no valid answer after 3 tries: scored as if it did nothing
        for out in outs:
            write_unchanged(messy, out)
            (out / "failed.txt").write_text(str(error), encoding="utf-8")


def run(args: argparse.Namespace) -> int:
    ledger = Ledger(HOME / "calls.jsonl", min(args.limit, CALL_LIMIT))
    groups = args.cleaners
    config = Config(api_key="saved", base_url="saved", model="saved")
    if "code" in groups:
        check_ready()  # one clear line before anything is spent
    real = None
    if set(groups) - {"rules"} and not args.saved_only:
        config = load_config()
        made: list[Sender] = []

        def real() -> Sender:
            if not made:
                made.append(real_sender(config))
            return made[0]

    try:
        for table in args.tables:
            for seed in args.seeds:
                folder = HOME / table / f"seed-{seed}"
                folder.mkdir(parents=True, exist_ok=True)
                recipe = RECIPES[table]
                plant(TABLES / f"{table}.csv", folder, seed=seed, recipe=recipe)
                for group in groups:
                    names = GROUPS[group]
                    if all(_done(folder / n, folder / "messy.csv") for n in names):
                        continue
                    _clean_one(group, folder, f"{table} {seed}", ledger, config, real)
                    failed = (folder / names[0] / "failed.txt").is_file()
                    print(f"{table} round {seed}: {group} {'FAILED' if failed else 'done'}")
    finally:
        if set(groups) - {"rules"}:
            print(f"Qwen calls so far: {ledger.count()} of {CALL_LIMIT}. {_tokens()}")
    return 0


def _tokens() -> str:
    """Tokens of every reply saved so far."""
    replies = [json.loads(p.read_text("utf-8")) for p in HOME.glob("*/*/replies/*/*.json")]
    sent = sum(r["input_tokens"] or 0 for r in replies)
    got = sum(r["output_tokens"] or 0 for r in replies)
    return f"{sent:,} input tokens, {got:,} output tokens in the saved replies."


def summary(args: argparse.Namespace) -> int:
    found: dict[str, dict[tuple[str, int], Score]] = {}
    for table in args.tables:
        for seed in args.seeds:
            folder = HOME / table / f"seed-{seed}"
            for name, label in CLEANERS.items():
                if _done(folder / name, folder / "messy.csv"):
                    result = score(TABLES / f"{table}.csv", folder, folder / name)
                    found.setdefault(label, {})[table, seed] = result
    if not found:
        print(f"Nothing to score in {HOME.as_posix()}: use `run` first", file=sys.stderr)
        return 1
    results = {label: found[label] for label in CLEANERS.values() if label in found}
    both = set.intersection(*(set(r) for r in results.values()))
    if not both:
        print("No messy table was done by every cleaner yet", file=sys.stderr)
        return 1
    lines = [
        f"Left out, not done by every cleaner: {table} round {seed}"
        for table, seed in sorted((t, s) for t in args.tables for s in args.seeds)
        if (table, seed) not in both
    ]
    # A round counts in the average only if every table in it has that round: otherwise one
    # round would be an average over fewer tables than the next.
    tables = {t for t, _ in both}
    common = set.intersection(*({s for t, s in both if t == table} for table in tables))
    lines += [
        f"Left out of the average, not every table has it: {table} round {seed}"
        for table, seed in sorted(both)
        if seed not in common
    ]
    for table in args.tables:
        rounds = sorted(seed for t, seed in both if t == table)
        if not rounds:
            continue
        lines += ["", f"== {table}, rounds {', '.join(map(str, rounds))} added together", ""]
        columns = {
            label: merged([scores[table, seed] for seed in rounds])
            for label, scores in results.items()
        }
        lines.append(table_text(columns))
    if common:
        shared = {
            label: {k: v for k, v in r.items() if k in both and k[1] in common}
            for label, r in results.items()
        }
        lines += [
            "",
            f"== All tables: {len(tables)} counted equally in each round; "
            "average ± spread over the rounds",
            "",
            summary_text(shared),
        ]
    else:
        lines += ["", "No round is finished for every table, so there is no average"]
    failed = [
        f"Failed: {table} round {seed}, {label}"
        for label, scores in results.items()
        for (table, seed), s in sorted(scores.items())
        if s.failed
    ]
    text = "\n".join(lines + ([""] + failed if failed else [])).strip("\n") + "\n"
    print(text, end="")
    (HOME / "summary.txt").write_text(text, encoding="utf-8", newline="\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eval.full", description="The full run.")
    commands = parser.add_subparsers(dest="command", required=True)
    there = sorted(n for n in RECIPES if (TABLES / f"{n}.csv").is_file())
    for name, help_text in (("run", "clean what is not done yet"), ("summary", "print the scores")):
        one = commands.add_parser(name, help=help_text)
        one.add_argument("--tables", nargs="+", choices=there, default=there)
        one.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS))
    one = commands.choices["run"]
    one.add_argument("--cleaners", nargs="+", choices=list(GROUPS), default=list(GROUPS))
    one.add_argument("--saved-only", action="store_true", help="never call Qwen")
    one.add_argument("--limit", type=int, default=CALL_LIMIT, help="lower the call limit")
    args = parser.parse_args(argv)
    # Piped output on Windows is cp1252, which cannot write ±.
    if reconfigure := getattr(sys.stdout, "reconfigure", None):
        reconfigure(encoding="utf-8")
    if missing := sorted(set(RECIPES) - set(there)):
        print(f"Note: not in eval/tables, so not run: {', '.join(missing)}", file=sys.stderr)
    try:
        return run(args) if args.command == "run" else summary(args)
    except (BoxError, CallFailed, ConfigError, IngestError, LimitReached, Stale) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
