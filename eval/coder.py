"""The AI that writes any code (plan rules 20 and 21).

It gets the same summary and rule flags as our Inspector, the same model and the same 3 tries, and
writes one function, `clean(df)`. The code runs only in the locked box. What comes back is checked
here; a crash or a result that cannot be scored is sent back, as its error's type and line number
only, because an error's text can quote cells the AI never saw.
"""

import builtins
import math
from collections.abc import Callable
from pathlib import Path

import duckdb

from eda_agent import steps
from eda_agent.agents.summary import describe
from eda_agent.config import Config
from eda_agent.llm import Answer, LLMError, Prompt, Sender, ask
from eda_agent.schemas import Reply
from eda_agent.stages.ingest import ingest
from eda_agent.stages.profile import NUMBER_TYPES
from eval.box import BoxError, Failure, Table, labels_for, run_box, save_table

PROMPT = Path(__file__).parent / "prompts" / "coder_v1.txt"
# The error names that are sent back. Code can make up a name, so no other name is passed on.
KNOWN = {
    name
    for name, value in vars(builtins).items()
    if isinstance(value, type) and issubclass(value, BaseException)
} | {
    "MergeError",
    "ParserError",
    "OutOfBoundsDatetime",
    "LinAlgError",
    "UFuncTypeError",
    "NoCleanFunction",
    "NotADataFrame",
    "RowLabels",
    "BadOutput",
    "Crashed",
    "TimeLimit",
    "MemoryLimit",
    "OutputTooLarge",
}

Run = Callable[[str, Path], Table | Failure]


class CodeReply(Reply):
    code: str


class CallFailed(Exception):
    """Qwen could not be asked (network, key, call limit): the run stops. Not a bad answer."""


def ai_code(
    messy_csv: Path, out_dir: Path, *, config: Config, send: Sender, run: Run = run_box
) -> bool:
    """Clean the messy table with code the AI writes. False after three tries with no usable
    result: then `out_dir` holds the table unchanged and `failed.txt`."""
    state: dict = {"csv_path": messy_csv}
    state |= steps.ingest_step(state, out_dir=out_dir)
    state |= steps.profile_step(state, out_dir=out_dir)
    state |= steps.rules_step(state)
    columns = [c.name for c in state["profile"].columns]
    rows = state["profile"].rows
    numbers = [c.name for c in state["profile"].columns if c.dtype in NUMBER_TYPES]
    good: list[str] = []  # the accepted code

    def check(reply: CodeReply) -> None:
        try:
            result = run(reply.code, messy_csv)
        except ValueError as error:  # the box itself, not the code: never a bad answer from Qwen
            raise BoxError(f"the box could not run ({type(error).__name__})") from error
        if isinstance(result, Failure):
            what = result.what if result.what in KNOWN else "an error"
            where = f" at line {result.line}" if result.line else ""
            raise ValueError(f"the code failed: {what}{where}")
        table = _in_order(result, columns, rows)
        # Saved here, so a table that cannot be stored costs one try and not the run.
        if not _finite(table, numbers) or save_table(table, out_dir, rows) is not None:
            raise ValueError("the code failed: BadOutput")
        good.append(reply.code)

    def call(messages: list[dict], name: str, schema: dict) -> Answer:
        try:
            return send(messages, name, schema)
        except LLMError as error:
            raise CallFailed(str(error)) from None

    try:
        ask(
            Prompt("coder_v1", PROMPT.read_text(encoding="utf-8").strip()),
            describe(state["profile"], state["flags"], None),
            CodeReply,
            config=config,
            log_path=out_dir / "llm_log.jsonl",
            check=check,
            send=call,
        )
    except LLMError as error:  # only "no valid answer after 3 tries": a failed call is CallFailed
        write_unchanged(messy_csv, out_dir)
        (out_dir / "failed.txt").write_text(str(error), encoding="utf-8")
        return False
    (out_dir / "code.py").write_text(good[-1], encoding="utf-8", newline="\n")
    return True


def _in_order(table: Table, columns: list[str], rows: int) -> Table:
    """The table with its columns in the input's order, or a ValueError saying what is wrong."""
    labels = set(table.labels)
    if len(labels) != len(table.labels) or not labels <= set(labels_for(rows)):
        raise ValueError("the row labels were reset, added or repeated: keep df.index as it is")
    missing = [c for c in columns if c not in table.columns]
    if missing:
        raise ValueError(f"the result is missing columns: {', '.join(missing)}")
    if len(table.columns) != len(columns):  # not named: a new name could be a cell's value
        raise ValueError("new columns were added: return exactly the same columns")
    order = [table.columns.index(c) for c in columns]
    return Table(columns, table.labels, [[row[i] for i in order] for row in table.rows])


def _finite(table: Table, numbers: list[str]) -> bool:
    """False if a number column holds infinity or not-a-number, also written as text: it would
    turn "how far off" into nonsense."""
    places = [table.columns.index(name) for name in numbers]
    for row in table.rows:
        for place in places:
            try:
                number = float(row[place])
            except (TypeError, ValueError):  # missing, or a word: scored as it is
                continue
            if not math.isfinite(number):
                return False
    return True


def write_unchanged(messy_csv: Path, out_dir: Path) -> None:
    """A failed cleaner is scored as if it did nothing."""
    parquet = ingest(messy_csv, out_dir)
    with duckdb.connect() as con:
        data = con.read_parquet(str(parquet))
        data.write_parquet(str(out_dir / "cleaned.parquet"))
        count = data.count("*").fetchall()[0][0]
        con.sql(f"SELECT range AS input_row FROM range({count})").write_parquet(
            str(out_dir / "cleaned_rows.parquet")
        )
