"""The cleaners the eval scores. Each gets the messy CSV and a folder for its output, nothing else.

Both leave `cleaned.parquet` and `cleaned_rows.parquet` in that folder.
"""

import json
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


def simple_rules(messy_csv: Path, out_dir: Path) -> CleaningLog:
    """Trim spaces, lowercase text, remove repeated rows, limit extreme numbers (plan rule 7).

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
    state |= steps.decisions_step(state, pending, auto, approve_all(pending))
    return steps.cleaner_step(state, out_dir=out_dir)["cleaning"]


def _named_by_qwen(inspected: InspectorResult, reply: str) -> InspectorResult:
    """Only the issues Qwen's own reply holds. The Inspector's code puts a forgotten rule flag
    back as an issue, and that one is not Qwen noticing anything."""
    mentioned = {i.flag_id for i in InspectorReply.model_validate_json(reply).issues}
    kept = [i for i in inspected.issues if i.flag_id in mentioned]
    return inspected.model_copy(update={"issues": kept})


def _rules(parquet_path: Path) -> list[Operation]:
    """The four rules as operations on this table's columns."""
    wanted: list[tuple[str, str, dict]] = [("drop_duplicates", "", {})]
    with duckdb.connect() as con:
        con.read_parquet(str(parquet_path)).create_view("data")
        for name, dtype, *_ in con.execute("DESCRIBE data").fetchall():
            if dtype == "VARCHAR":
                wanted.append(("trim_whitespace", name, {}))
                sql = f"SELECT DISTINCT {quote(name)} FROM data ORDER BY 1"
                values = [row[0] for row in con.execute(sql).fetchall() if row[0] is not None]
                mapping = [MergePair(old=v, new=v.lower()) for v in values if v != v.lower()]
                if mapping:
                    wanted.append(("merge_categories", name, {"mapping": mapping}))
            elif dtype in NUMBER_TYPES:
                wanted.append(("cap_outliers", name, {"method": "iqr"}))
    empty = {"operator": "", "value": "", "method": "", "target_type": "", "mapping": []}
    return [
        Operation(issue_id=f"R{n}", op=op, column=column, reason="simple rule", **empty | extra)
        for n, (op, column, extra) in enumerate(wanted, start=1)
    ]
