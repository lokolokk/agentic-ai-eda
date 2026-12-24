"""The cleaners the eval scores. Each gets the messy CSV and a folder for its output, nothing else.

Each leaves `cleaned.parquet` and `cleaned_rows.parquet` in that folder.
"""

import json
from collections import Counter
from pathlib import Path

import duckdb

from eda_agent import steps
from eda_agent.approval import approve_all
from eda_agent.config import Config
from eda_agent.llm import Answer, Sender
from eda_agent.schemas import (
    CleaningLog,
    CleaningPlan,
    Decision,
    InspectorReply,
    InspectorResult,
    MergePair,
    Operation,
)
from eda_agent.stages.impact import quote
from eda_agent.stages.profile import NUMBER_TYPES
from eval.manager import careful


def simple_rules(messy_csv: Path, out_dir: Path) -> CleaningLog:
    """Trim spaces, make one form of words that differ in capitals, turn only-spaces cells into
    missing, remove repeated rows, limit extreme numbers (plan rule 7, and the full run's changes).

    Built as approved operations and run through the same `measure` and `clean` as our system, so
    the only difference is who decides (plan rule 8).
    """
    state: dict = {"csv_path": messy_csv, "question": None}
    state |= steps.ingest_step(state, out_dir=out_dir)
    state["plan"] = CleaningPlan(operations=_rules(state["parquet_path"]))
    state |= steps.measure_step(state)
    state["decisions"] = [
        Decision(issue_id=o.issue_id, approved=True, source="--yes")
        for o in state["plan"].operations
    ]
    log = steps.cleaner_step(state, out_dir=out_dir)["cleaning"]
    if undone := [o.description for o in log.operations if o.status != "applied"]:
        raise RuntimeError(f"a simple rule was undone, so its score would be wrong: {undone}")
    return log


def our_system(messy_csv: Path, out_dir: Path, *, config: Config, send: Sender) -> CleaningLog:
    """The pipeline's own steps from ingest to clean, with no question (plan rule 9).

    Two Qwen calls (Inspector and Planner), plus retries. Every proposed fix is approved and an
    issue the AI set aside stays set aside (plan rule 10). What the Inspector itself named is
    saved in `inspected.json` for the score's "named" lines.
    """
    state, pending, auto = _suggest(messy_csv, out_dir, config, send)
    return _apply(state, pending, auto, approve_all(pending), out_dir)


def both_policies(
    messy_csv: Path, yes_dir: Path, careful_dir: Path, *, config: Config, send: Sender
) -> tuple[CleaningLog, CleaningLog]:
    """Our AI is asked once, and both approval policies use that same answer (plan rule 17).

    "Yes to all" writes into `yes_dir`, the careful manager into `careful_dir`.
    """
    state, pending, auto = _suggest(messy_csv, yes_dir, config, send)
    rows = state["profile"].rows
    return (
        _apply(state, pending, auto, approve_all(pending), yes_dir),
        _apply(state, pending, auto, careful(pending, rows), careful_dir),
    )


def _suggest(messy_csv: Path, out_dir: Path, config: Config, send: Sender) -> tuple:
    """Ingest to the sorted plan: (state, fixes that wait for an answer, fixes that run alone)."""
    said: list[str] = []  # the Inspector's replies; the last one is the accepted one

    def listen(messages: list[dict], name: str, schema: dict) -> Answer:
        answer = send(messages, name, schema)
        if name == "inspector":
            said.append(answer.text or "")
        return answer

    state: dict = {"csv_path": messy_csv, "question": None}
    llm = {"out_dir": out_dir, "config": config, "send": listen}
    state |= steps.ingest_step(state, out_dir=out_dir)
    state |= steps.profile_step(state, out_dir=out_dir)
    state |= steps.rules_step(state)
    flags = json.dumps([f.model_dump() for f in state["flags"]])
    (out_dir / "flags.json").write_text(flags, encoding="utf-8")
    state |= steps.inspector_step(state, **llm)
    saved = _named_by_qwen(state["inspected"], said[-1]).model_dump_json(indent=2)
    (out_dir / "inspected.json").write_text(saved, encoding="utf-8")
    state |= steps.planner_step(state, **llm)
    state |= steps.measure_step(state)
    pending, auto = steps.sort_step(state)
    return state, pending, auto


def _apply(
    state: dict, pending: list, auto: list, answers: list[Decision], out_dir: Path
) -> CleaningLog:
    decided = state | steps.decisions_step(state, pending, auto, answers)
    return steps.cleaner_step(decided, out_dir=out_dir)["cleaning"]


def _named_by_qwen(inspected: InspectorResult, reply: str) -> InspectorResult:
    """Only the issues Qwen's own reply holds. The Inspector's code puts a forgotten rule flag
    back as an issue, and that one is not Qwen noticing anything."""
    mentioned = {i.flag_id for i in InspectorReply.model_validate_json(reply).issues}
    kept = [i for i in inspected.issues if i.flag_id in mentioned]
    return inspected.model_copy(update={"issues": kept})


def _rules(parquet_path: Path) -> list[Operation]:
    """The simple rules as operations on this table's columns. A step with nothing to do is left
    out, except the trim and the outlier limit."""
    wanted: list[tuple[str, str, dict]] = [("drop_duplicates", "", {})]
    with duckdb.connect() as con:
        con.read_parquet(str(parquet_path)).create_view("data")
        for name, dtype, *_ in con.execute("DESCRIBE data").fetchall():
            if dtype == "VARCHAR":
                wanted.append(("trim_whitespace", name, {}))
                col = quote(name)
                sql = f"SELECT {col}, count(*) FROM data WHERE {col} IS NOT NULL GROUP BY 1"
                counts = dict(con.execute(sql).fetchall())
                if mapping := _one_form(counts):
                    wanted.append(("merge_categories", name, {"mapping": mapping}))
                if any(not value.strip() for value in counts):
                    wanted.append(("blank_to_missing", name, {}))
            elif dtype in NUMBER_TYPES:
                wanted.append(("cap_outliers", name, {"method": "iqr"}))
    empty = {"operator": "", "value": "", "method": "", "target_type": "", "mapping": []}
    return [
        Operation(issue_id=f"R{n}", op=op, column=column, reason="simple rule", **empty | extra)
        for n, (op, column, extra) in enumerate(wanted, start=1)
    ]


def _one_form(counts: dict[str, int]) -> list[MergePair]:
    """For words that differ only in capitals: map each to the most common form (a tie goes to
    lowercase). Edge spaces are ignored in the counting and left for the trim."""
    words: dict[str, Counter] = {}
    for value, count in counts.items():
        if word := value.strip():
            words.setdefault(word.casefold(), Counter())[word] += count
    best = {
        key: min(forms, key=lambda form: (-forms[form], form != form.lower(), form))
        for key, forms in words.items()
    }
    pairs = []
    for value in sorted(counts):
        word = value.strip()
        if word and (wanted := value.replace(word, best[word.casefold()])) != value:
            pairs.append(MergePair(old=value, new=wanted))
    return pairs
