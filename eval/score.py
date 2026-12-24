"""Compare a cleaned table with the clean one, using the answer key (plan, "How the score works").

    uv run python -m eval.score seattle-weather

Rows are matched by number: `cleaned_rows.parquet` says which messy row each cleaned row was, and
`row_map.json` says which clean row each messy row came from. Values are compared in the clean
column's own type, so `3` and `3.0` are the same.

An answer key with `sees_all` is from the full run: it has two more mistake types, two lines for
capitals and misspellings, and splits "removed" into emptied and deleted. A key without it is the
first run's, and its table stays as it was.
"""

import hashlib
import json
import math
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from eda_agent.schemas import InspectorResult
from eda_agent.stages.impact import quote
from eda_agent.stages.ingest import ingest
from eval.run import CLEANERS, TABLES, parser, seed_dir

# Type in the answer key -> its line in the first run's table.
FIRST_RUN = {
    "repeated": "Repeated rows",
    "space": "Extra spaces",
    "capital": "Capital letters",
    "misspelling": "Misspellings",
    "extreme": "Extreme numbers",
}
# The full run's lines. "capital" and "misspelling" are the columns the AI sees all of, "_few"
# the columns where it sees only the 5 most common values.
FULL_RUN = {
    "repeated": "Repeated rows",
    "space": "Extra spaces",
    "blank": "Only spaces",
    "capital": "Capitals, AI sees all",
    "capital_few": "Capitals, AI sees 5",
    "misspelling": "Misspelled, AI sees all",
    "misspelling_few": "Misspelled, AI sees 5",
    "extreme": "Extreme numbers",
    "negative": "Negative numbers",
}
NAMED = {
    "repeated": "Repeated rows",
    "space": "Extra spaces",
    "blank": "Only spaces",
    "spelling": "Spelling variants",
    "extreme": "Extreme numbers",
    "negative": "Negative numbers",
}
WHOLE_NUMBERS = {"TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT"}


@dataclass
class TypeScore:
    planted: int = 0
    fixed: int = 0
    softened: int = 0
    missed: int = 0
    removed: int = 0  # emptied + deleted
    found: int = 0
    emptied: int = 0
    deleted: int = 0


@dataclass
class Score:
    types: dict[str, TypeScore] = field(default_factory=dict)
    far_off: dict[str, tuple[float | None, int]] = field(default_factory=dict)  # column: mean, n
    far_off_negative: dict[str, tuple[float | None, int]] = field(default_factory=dict)
    broken: int = 0
    lost: int = 0
    # What the Inspector named: type -> (columns named, columns planted). None if it did not run.
    named: dict[str, tuple[int, int]] | None = None
    good: int = 0  # cells with no planted mistake: what `broken` is a share of
    rows: int = 0  # rows of the clean table
    full: bool = False  # a full-run key: see the module's text
    failed: bool = False  # the cleaner gave nothing usable, so this is the messy file unchanged


def score(clean_csv: Path, planted_dir: Path, run_dir: Path) -> Score:
    """Score what one cleaner left in `run_dir` against the key in `planted_dir`."""
    _same_messy(planted_dir, run_dir)
    saved = json.loads((planted_dir / "answer_key.json").read_text(encoding="utf-8"))
    key, sees_all = saved["mistakes"], saved.get("sees_all")
    row_map = json.loads((planted_dir / "row_map.json").read_text(encoding="utf-8"))
    columns, types, clean = _clean_table(clean_csv)
    # A whole-number column is read as decimals: casting 7.4999 to a whole number would hide it.
    types = ["DOUBLE" if t in WHOLE_NUMBERS else t for t in types]
    cleaned = _cleaned_table(run_dir, columns, types)

    full = sees_all is not None
    result = Score(types={kind: TypeScore() for kind in (FULL_RUN if full else FIRST_RUN)})
    cells = {m["row"]: m for m in key if m["type"] != "repeated"}
    far: dict[str, dict[str, list[float]]] = {"extreme": {}, "negative": {}}
    for row, mistake in cells.items():
        column = columns.index(mistake["column"])
        original = clean[row_map[row]][column]
        mark, found, value = _mark(mistake, cleaned.get(row), column, types[column], original)
        kind = mistake["type"]
        if full and kind in ("capital", "misspelling") and mistake["column"] not in sees_all:
            kind = f"{kind}_few"
        _count(result.types[kind], mark, found)
        if kind in far:
            values = far[kind].setdefault(mistake["column"], [])
            if value is not None:
                values.append(abs(value - original))
    for mistake in (m for m in key if m["type"] == "repeated"):
        left = sum(row in cleaned for row in (mistake["row"], mistake["copies"]))
        mark = ("deleted", "fixed", "missed")[left]
        _count(result.types["repeated"], mark, left < 2)
    result.far_off = _averages(far["extreme"], columns)
    result.far_off_negative = _averages(far["negative"], columns)  # never mixed with extremes
    result.broken, result.lost = _broken(clean, cleaned, row_map, cells, columns)
    result.good = len(clean) * len(columns) - len(cells)
    result.rows = len(clean)
    result.full = full
    result.failed = (run_dir / "failed.txt").is_file()
    result.named = _named(run_dir, key, full)
    return result


def _averages(found: dict[str, list[float]], columns: list[str]) -> dict:
    """column -> (how far off on average, over how many cells), in the table's own order."""
    return {
        column: (
            sum(found[column]) / len(found[column]) if found[column] else None,
            len(found[column]),
        )
        for column in columns
        if column in found
    }


def _count(total: TypeScore, mark: str, found: bool) -> None:
    total.planted += 1
    total.found += found
    total.removed += mark in ("emptied", "deleted")
    setattr(total, mark, getattr(total, mark) + 1)


def _mark(mistake: dict, row: list | None, column: int, dtype: str, original: object) -> tuple:
    """(mark, found, the value left) for one planted cell. `row` is None if it was removed."""
    if row is None:
        return "deleted", True, None
    value, empty = row[column]
    blank = isinstance(value, str) and not value.strip()
    if mistake["type"] == "blank":  # making it missing is the honest fix
        if empty or value == "":
            return "fixed", True, value
        if blank:
            return "missed", False, value
    elif empty or blank:  # '' and spaces are empty too
        return "emptied", True, None
    if _same(value, original):
        return "fixed", True, value
    planted = _typed(mistake["planted"], dtype)
    changed = not _same(value, planted)
    closer = (
        mistake["type"] in ("extreme", "negative")
        and changed
        and value is not None
        and abs(value - original) < abs(planted - original)
    )
    return "softened" if closer else "missed", changed, value


def _same(value: object, other: object) -> bool:
    """Exactly the same, but for the last digit a decimal can lose when it is computed."""
    if isinstance(value, float) and isinstance(other, int | float):
        return math.isclose(value, other, rel_tol=1e-12)
    return value == other


def _broken(
    clean: list, cleaned: dict, row_map: list[int], cells: dict, columns: list[str]
) -> tuple[int, int]:
    """(good cells that differ from the clean table, clean rows with nothing left).

    One clean cell counts once, however many messy rows hold it. A row with a planted mistake
    keeps that one cell out of the count.
    """
    messy_rows: dict[int, list[int]] = {}
    for row, source in enumerate(row_map):
        messy_rows.setdefault(source, []).append(row)
    broken = lost = 0
    for source, rows in messy_rows.items():
        planted = {cells[r]["column"] for r in rows if r in cells}
        good = [i for i, name in enumerate(columns) if name not in planted]
        left = [cleaned[r] for r in rows if r in cleaned]
        if not left:
            lost += 1
            broken += len(good)
            continue
        broken += sum(any(_differs(row[i], clean[source][i]) for row in left) for i in good)
    return broken, lost


def _differs(cell: tuple, original: object) -> bool:
    value, empty = cell
    return original is not None if empty else not _same(value, original)


def _clean_table(clean_csv: Path) -> tuple[list[str], list[str], list[tuple]]:
    """The clean table through the same `ingest` as every cleaner's input."""
    with tempfile.TemporaryDirectory() as folder, duckdb.connect() as con:
        con.read_parquet(str(ingest(clean_csv, Path(folder)))).create("clean")
        described = con.execute("DESCRIBE clean").fetchall()
        rows = con.execute("SELECT * FROM clean").fetchall()
    return [d[0] for d in described], [d[1] for d in described], rows


def _cleaned_table(run_dir: Path, columns: list[str], types: list[str]) -> dict[int, list[tuple]]:
    """Messy row number -> (value in the clean type, is the cell empty) for each column."""
    wanted = ", ".join(
        f"TRY_CAST({quote(name)} AS {dtype}), {quote(name)} IS NULL"
        for name, dtype in zip(columns, types, strict=True)
    )
    with duckdb.connect() as con:
        rows = (
            con.read_parquet(str(run_dir / "cleaned.parquet"))
            .query("cleaned", f"SELECT {wanted} FROM cleaned")
            .fetchall()
        )
        numbers = con.read_parquet(str(run_dir / "cleaned_rows.parquet")).fetchall()
    return {
        number[0]: list(zip(row[0::2], row[1::2], strict=True))
        for number, row in zip(numbers, rows, strict=True)
    }


def _typed(text: str, dtype: str) -> object:
    with duckdb.connect() as con:
        return con.execute(f"SELECT TRY_CAST(? AS {dtype})", [text]).fetchall()[0][0]


def _same_messy(planted_dir: Path, run_dir: Path) -> None:
    """A result must be scored with the key of the file it was cleaned from."""
    saved = run_dir / "messy.sha256"
    if not saved.is_file():
        return
    now = hashlib.sha256((planted_dir / "messy.csv").read_bytes()).hexdigest()
    if saved.read_text(encoding="utf-8").strip() != now:
        raise ValueError(f"{run_dir} was cleaned from another messy file: run the cleaner again")


def _named(run_dir: Path, key: list[dict], full: bool) -> dict[str, tuple[int, int]] | None:
    """Did the Inspector name each planted problem? Not part of the score.

    Extreme numbers count if it named an outlier, or added an impossible value itself. A kept
    zero or negative flag of the rules is about something else, so it does not count. For negative
    numbers a kept flag counts if it is the flag about negative values.
    """
    path = run_dir / "inspected.json"
    if not path.is_file():
        return None
    issues = InspectorResult.model_validate_json(path.read_text(encoding="utf-8")).issues
    flags_path = run_dir / "flags.json"
    flags = json.loads(flags_path.read_text(encoding="utf-8")) if flags_path.is_file() else []
    detail = {f["id"]: f["detail"] for f in flags}

    def columns_of(*kinds: str) -> set[str]:
        return {m["column"] for m in key if m["type"] in kinds}

    def named_in(planted: set[str], *kinds: str) -> tuple[int, int]:
        return len({i.column for i in issues if i.kind in kinds} & planted), len(planted)

    extreme = columns_of("extreme")
    outliers = {
        i.column
        for i in issues
        if i.kind == "outlier" or (i.kind == "impossible_value" and not i.flag_id)
    }
    named = {
        "repeated": (int(any(i.kind == "duplicate" for i in issues)), 1),
        "space": named_in(columns_of("space"), "whitespace"),
        "spelling": named_in(columns_of("capital", "misspelling"), "spelling_variants"),
        "extreme": (len(outliers & extreme), len(extreme)),
    }
    if not full:
        return named
    negative = columns_of("negative")
    below_zero = {
        i.column
        for i in issues
        if i.kind == "outlier"
        or (i.kind == "impossible_value" and (not i.flag_id or "negative" in detail[i.flag_id]))
    }
    named["blank"] = named_in(columns_of("blank"), "blank")
    named["negative"] = (len(below_zero & negative), len(negative))
    return {kind: named[kind] for kind in NAMED if named[kind][1]}


# --- the table ---


def table_text(results: dict[str, Score]) -> str:
    """The score table as plain text: one column per cleaner."""
    names = list(results)
    scores = list(results.values())
    full = scores[0].full
    labels = FULL_RUN if full else FIRST_RUN
    wide, column_wide = (26, 22) if full else (20, 18)

    def line(label: str, values: list[str], after: str = "") -> str:
        text = f"{label:<{wide}}" + "".join(f"{v:>{column_wide}}" for v in values)
        return f"{text}   {after}" if after else text

    def fixed(s: Score, kind: str) -> str:
        total = s.types[kind]
        return f"{total.fixed} of {total.planted}" if total.planted or not full else "-"

    lines = [line("", names)]
    for kind, label in labels.items():
        after = "fixed"
        if kind == "extreme" or (kind == "negative" and any(s.types[kind].planted for s in scores)):
            joint = ", " if full else " and "
            after += f" (softened: {joint.join(str(s.types[kind].softened) for s in scores)})"
        lines.append(line(label, [fixed(s, kind) for s in scores], after))
    broken = [str(s.broken) for s in scores]
    if full:
        broken = [f"{s.broken} ({100 * s.broken / s.good:.2f}%)" for s in scores]
    lines.append(line("Good cells broken", broken))
    lines.append(line("Rows lost", [str(s.lost) for s in scores]))
    if any(s.failed for s in scores):
        lines.append(line("Failed", ["failed" if s.failed else "" for s in scores]))

    heads = ("planted", "fixed", "softened", "missed", "removed", "found")
    if full:
        heads = ("planted", "fixed", "softened", "emptied", "deleted", "missed", "found")
    for name, result in results.items():
        lines += ["", f"Every mark: {name}"]
        lines.append(f"{'':<{wide}}" + "".join(f"{h:>10}" for h in heads))
        for kind, label in labels.items():
            total = result.types[kind]
            if full and not total.planted:
                continue
            values = [getattr(total, h) for h in heads]
            if kind not in ("extreme", "negative"):
                values[2] = "-"  # only an extreme or a negative number can be softened
            lines.append(f"{label:<{wide}}" + "".join(f"{v:>10}" for v in values))

    for numbers, found in (
        ("extreme", [s.far_off for s in scores]),
        ("negative", [s.far_off_negative for s in scores]),
    ):
        if numbers == "negative" and not found[0]:
            continue
        title = f"How far off the {numbers} numbers still are (average, in the column's own unit)"
        lines += ["", title, line("", names)]
        for column in found[0]:
            lines.append(line(column, [_far(far.get(column, (None, 0))) for far in found]))

    for name, result in results.items():
        if result.named is None:
            continue
        lines += ["", f"Did the Inspector name it? ({name}, not part of the score)"]
        for kind, (found, of) in result.named.items():
            word = f"{found} of {of}" if full else f"{found} of {of} columns"
            if of == 1:
                word = "yes" if found else "no"
            lines.append(f"{NAMED[kind]:<{wide}}{word}")
        lines.append("It has one kind for spelling: it cannot tell capitals from misspellings.")
    return "\n".join(lines)


def _far(value: tuple[float | None, int]) -> str:
    mean, count = value
    return "no values" if mean is None else f"{mean:.2f} ({count} cells)"


def main(argv: list[str] | None = None) -> int:
    args = parser("eval.score", "Score what the cleaners left.").parse_args(argv)
    folder = seed_dir(args.table, args.seed)
    done = {
        name: folder / cleaner
        for cleaner, name in CLEANERS.items()
        if (folder / cleaner / "cleaned_rows.parquet").is_file()
        # `eval.run` writes the hash last: a folder without it is a run that stopped.
        and (folder / cleaner / "messy.sha256").is_file()
    }
    if not done:
        print(f"Nothing to score in {folder.as_posix()}: use eval.run first", file=sys.stderr)
        return 1
    clean_csv = TABLES / f"{args.table}.csv"
    try:
        results = {name: score(clean_csv, folder, out) for name, out in done.items()}
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"{args.table}, seed {args.seed}\n")
    print(table_text(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
