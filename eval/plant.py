"""Plant known mistakes in a clean table and write down every one (plan rules 1 to 6).

Writes three files: `messy.csv`, `answer_key.json` (every mistake) and `row_map.json` (for each
messy row, the clean row it came from). No cleaner is given the last two. All row numbers count
data rows from 0, as `input_row` does in the pipeline.
"""

import csv
import json
import random
from decimal import Decimal
from pathlib import Path

PER_TYPE = 40
NUMBER_COLUMNS = ("precipitation", "temp_max", "temp_min", "wind")
WORD_COLUMN = "weather"
# Wrong form -> the real word. Each goes into 5 cells: 10 in capitals, 30 misspelled.
CAPITALS = {"RAIN": "rain", "Sun": "sun"}
MISSPELLINGS = {
    "rian": "rain",
    "rainn": "rain",
    "sunn": "sun",
    "fgo": "fog",
    "snwo": "snow",
    "drizle": "drizzle",
}
CELLS_PER_FORM = 5


def plant(clean_csv: Path, out_dir: Path, *, seed: int) -> None:
    """Write `messy.csv`, `answer_key.json` and `row_map.json` into `out_dir`."""
    with clean_csv.open(encoding="utf-8", newline="") as file:
        header, *clean = list(csv.reader(file))
    rng = random.Random(seed)
    free = list(range(len(clean)))  # clean rows with no mistake yet; always in order
    planted: dict[int, tuple[str, str, str]] = {}  # clean row -> type, column, planted value

    def take(wanted: list[int], count: int) -> list[int]:
        picked = rng.sample(wanted, count)
        for row in picked:
            free.remove(row)
        return picked

    # The rows that fit the fewest places are picked first.
    for name in NUMBER_COLUMNS:
        column = header.index(name)
        real = [Decimal(row[column]) for row in clean]
        low, high = min(real), max(real)
        fits = [r for r in free if not low <= real[r] * 10 <= high]  # never a zero: 0 x 10 = 0
        for row in take(fits, PER_TYPE // len(NUMBER_COLUMNS)):
            planted[row] = ("extreme", name, str(real[row] * 10))
    word = header.index(WORD_COLUMN)
    for kind, forms in (("capital", CAPITALS), ("misspelling", MISSPELLINGS)):
        for wrong, right in forms.items():
            for row in take([r for r in free if clean[r][word] == right], CELLS_PER_FORM):
                planted[row] = (kind, WORD_COLUMN, wrong)
    words = sorted({row[word] for row in clean})
    for right in words:  # the same number of spaces on every word
        for row in take([r for r in free if clean[r][word] == right], PER_TYPE // len(words)):
            planted[row] = ("space", WORD_COLUMN, right + " ")
    copied = take(free, PER_TYPE)

    # The messy rows, as (clean row, is it the added copy). Copies go anywhere in the file.
    order = [(row, False) for row in range(len(clean))]
    for row in copied:
        order.insert(rng.randrange(len(order) + 1), (row, True))
    original_at = {row: n for n, (row, is_copy) in enumerate(order) if not is_copy}

    messy, mistakes = [], []
    for number, (source, is_copy) in enumerate(order):
        cells = list(clean[source])
        if is_copy:
            mistakes.append(_mistake(number, "", "repeated", "", "", original_at[source]))
        elif source in planted:
            kind, name, wrong = planted[source]
            column = header.index(name)
            mistakes.append(_mistake(number, name, kind, cells[column], wrong))
            cells[column] = wrong
        messy.append(cells)

    with (out_dir / "messy.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(messy)
    _save(out_dir / "answer_key.json", {"seed": seed, "mistakes": mistakes})
    _save(out_dir / "row_map.json", [source for source, _ in order])


def _mistake(
    row: int, column: str, kind: str, original: str, planted: str, copies: int | None = None
) -> dict:
    """One line of the answer key. `copies` is set for a repeated row: the row it copies."""
    return {
        "row": row,
        "column": column,
        "type": kind,
        "original": original,
        "planted": planted,
        "copies": copies,
    }


def _save(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
