"""Plant known mistakes in a clean table and write down every one (plan rules 1 to 6).

Writes three files: `messy.csv`, `answer_key.json` (every mistake) and `row_map.json` (for each
messy row, the clean row it came from). No cleaner is given the last two. All row numbers count
data rows from 0, as `input_row` does in the pipeline.

Without a recipe this plants the first run's mistakes, on the weather table. With one
(`eval.recipes`) it plants the full run's, on any table.
"""

import csv
import json
import math
import random
from collections import Counter
from decimal import Decimal
from pathlib import Path

from eval.recipes import Recipe, Text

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
BLANK = "   "  # a cell holding only spaces


def plant(clean_csv: Path, out_dir: Path, *, seed: int, recipe: Recipe | None = None) -> None:
    """Write `messy.csv`, `answer_key.json` and `row_map.json` into `out_dir`."""
    with clean_csv.open(encoding="utf-8", newline="") as file:
        header, *clean = list(csv.reader(file))
    rng = random.Random(seed)
    if recipe is not None:
        _plant_recipe(header, clean, recipe, rng, out_dir, seed)
        return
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
    _write(header, clean, planted, copied, rng, out_dir, {"seed": seed})


def _write(
    header: list[str],
    clean: list[list[str]],
    planted: dict[int, tuple[str, str, str]],
    copied: list[int],
    rng: random.Random,
    out_dir: Path,
    about: dict,
) -> None:
    """Add the copies, then write the messy file, the answer key and the row map."""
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
    _save(out_dir / "answer_key.json", {**about, "mistakes": mistakes})
    _save(out_dir / "row_map.json", [source for source, _ in order])


# --- the full run: any table, by its recipe (plan rules 13 to 16) ---


class _Rows:
    """The clean rows that have no mistake yet, and what was planted in the others."""

    def __init__(self, header: list[str], clean: list[list[str]], rng: random.Random) -> None:
        self.header, self.clean, self.rng = header, clean, rng
        self.free = list(range(len(clean)))  # always in order, so a seed gives the same picks
        self.planted: dict[int, tuple[str, str, str]] = {}

    def values(self, column: str) -> list[str]:
        place = self.header.index(column)
        return [row[place] for row in self.clean]

    def take(self, wanted: list[int], count: int) -> list[int]:
        picked = self.rng.sample(wanted, count)
        for row in picked:
            self.free.remove(row)
        return picked

    def put(self, wanted: list[int], count: int, kind: str, column: str, make) -> None:
        """Plant `make(row)` in `count` of the wanted rows."""
        for row in self.take(wanted, count):
            self.planted[row] = (kind, column, make(row))


def _plant_recipe(
    header: list[str],
    clean: list[list[str]],
    recipe: Recipe,
    rng: random.Random,
    out_dir: Path,
    seed: int,
) -> None:
    rows = _Rows(header, clean, rng)
    _numbers(rows, recipe)
    used: dict[str, set[str]] = {}  # column -> the wrong forms already in it
    for text in recipe.texts:
        if text.sees_all is not None:
            _spelling(rows, recipe, text, used.setdefault(text.name, set()))
    for text in recipe.texts:
        _spaces(rows, text)
    for text in recipe.texts:
        values = rows.values(text.name)
        filled = [r for r in rows.free if values[r].strip()]
        rows.put(filled, text.blanks, "blank", text.name, lambda _: BLANK)
    copied = rows.take(rows.free, recipe.per_type)
    sees_all = [t.name for t in recipe.texts if t.sees_all]
    _write(header, clean, rows.planted, copied, rng, out_dir, {"seed": seed, "sees_all": sees_all})


def _share(total: int, names: tuple[str, ...]) -> dict[str, int]:
    """`total` split over the names as evenly as it goes; the first ones get the rest."""
    each, rest = divmod(total, len(names))
    return {name: each + (n < rest) for n, name in enumerate(names)}


def _numbers(rows: _Rows, recipe: Recipe) -> None:
    """Extreme numbers (the value x 10, outside the real range) and negative ones."""
    numbers = {
        name: [Decimal(v) for v in rows.values(name)] for name in recipe.extreme + recipe.negative
    }
    fits = {}
    for name in recipe.extreme:
        low, high = min(numbers[name]), max(numbers[name])
        fits[name] = [r for r in rows.free if not low <= numbers[name][r] * 10 <= high]
    # Under 1% of the rows in each column. A column with too few that fit leaves its rest to others.
    most = {name: min(len(fits[name]), math.ceil(len(rows.clean) / 100) - 1) for name in fits}
    quota = {
        name: min(count, most[name])
        for name, count in _share(recipe.per_type, recipe.extreme).items()
    }
    while sum(quota.values()) < recipe.per_type:
        spare = [name for name in recipe.extreme if quota[name] < most[name]]
        if not spare:
            raise ValueError("too few numbers leave their column's range when times 10")
        quota[min(spare, key=lambda name: quota[name])] += 1
    for name in sorted(quota, key=lambda name: len(fits[name])):  # the tightest column first
        wanted = [r for r in rows.free if r in set(fits[name])]
        rows.put(wanted, quota[name], "extreme", name, lambda r, n=name: _plain(numbers[n][r] * 10))
    if not recipe.negative:
        return
    for name, count in _share(recipe.per_type, recipe.negative).items():
        wanted = [r for r in rows.free if numbers[name][r] > 0]  # never a zero
        rows.put(wanted, count, "negative", name, lambda r, n=name: _plain(-numbers[n][r]))


def _plain(number: Decimal) -> str:
    return format(number, "f")  # never 1.2E+7


def _spelling(rows: _Rows, recipe: Recipe, text: Text, used: set[str]) -> None:
    """Capitals and misspellings in one column: a quarter in capitals, the rest misspelled."""
    values = rows.values(text.name)
    counts = Counter(values)
    real = sorted(counts)
    capitals = recipe.per_type // 4
    for kind, cells, forms in (
        ("capital", capitals, recipe.forms[0]),
        ("misspelling", recipe.per_type - capitals, recipe.forms[1]),
    ):
        if not text.sees_all:
            forms = cells  # each cell its own wrong form, as real typos scatter
        each = cells // forms
        # The right form must stay the common one, so only words with plenty of rows.
        enough = 4 * each if text.sees_all else 3
        words = [w for w in real if len(w.strip()) > 1 and counts[w] >= enough]
        rows.rng.shuffle(words)
        made = 0
        for word in words * (2 if text.sees_all else 1):  # few words: one may get two forms
            if made == forms:
                break
            holding = [r for r in rows.free if values[r] == word]
            wrong = _wrong_form(kind, word, real, used, rows.rng)
            # A sees_all word must stay common after this form, the spaces and the blanks.
            if wrong is None or len(holding) < (4 * each if text.sees_all else 2 * each + 1):
                continue
            used.add(wrong)
            rows.put(holding, each, kind, text.name, lambda _, w=wrong: w)
            # Set rows aside that stay right, so the right form is the common one whatever
            # is planted later.
            rows.take([r for r in rows.free if values[r] == word], each + 1)
            made += 1
        if made < forms:
            raise ValueError(f"{text.name}: not enough words for {forms} {kind} forms")


def _wrong_form(
    kind: str, word: str, real: list[str], used: set[str], rng: random.Random
) -> str | None:
    """A wrong form of `word` that breaks no part of rule 14, or None if it has none."""
    if kind == "capital":
        forms = {word.lower(), word.upper(), word.title(), word.capitalize()}
        found = sorted(f for f in forms - {word} - used if f not in real)
    else:
        found = sorted(_typos(word) - used)
    rng.shuffle(found)
    return next((f for f in found if kind == "capital" or _only_near(f, word, real)), None)


def _typos(word: str) -> set[str]:
    """Two neighbours swapped, a letter dropped or doubled. The first letter stays."""
    out = set()
    for i in range(1, len(word)):
        if not word[i].isalpha():
            continue
        out.add(word[:i] + word[i + 1 :])
        out.add(word[:i] + word[i] + word[i:])
        if i + 1 < len(word) and word[i + 1].isalpha() and word[i] != word[i + 1]:
            out.add(word[:i] + word[i + 1] + word[i] + word[i + 2 :])
    return {o for o in out if o == o.strip() and "  " not in o}


def _only_near(wrong: str, word: str, real: list[str]) -> bool:
    """Not a real value, and closer to `word` than to every other one (not Niger/Nigeria)."""
    folded = wrong.casefold()
    if folded in {v.casefold() for v in real}:
        return False
    near = _distance(folded, word.casefold())
    return all(
        near < _distance(folded, other.casefold())
        for other in real
        if other != word and abs(len(other) - len(folded)) <= near  # else it is further anyway
    )


def _distance(a: str, b: str) -> int:
    """Edits between two words; swapping two neighbours is one edit."""
    before: list[int] = []
    last = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        row = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            row[j] = min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                row[j] = min(row[j], before[j - 2] + 1)
        before, last = last, row
    return last[-1]


def _spaces(rows: _Rows, text: Text) -> None:
    """One space at the end. In a sees_all column only `padded_words` words get it, so the
    column stays at 20 values or fewer."""
    if not text.spaces:
        return
    values = rows.values(text.name)
    add = lambda r: values[r] + " "  # noqa: E731 - one short rule, used twice
    if not text.padded_words:
        filled = [r for r in rows.free if values[r].strip()]
        rows.put(filled, text.spaces, "space", text.name, add)
        return
    counts = Counter(values)
    each = math.ceil(text.spaces / text.padded_words)
    words = [  # enough rows for the spaces, and the right form stays the common one
        w
        for w in sorted(counts)
        if counts[w] >= 3 * each and sum(values[r] == w for r in rows.free) >= each
    ]
    words = rows.rng.sample(words, text.padded_words)
    for word, count in _share(text.spaces, tuple(words)).items():
        rows.put([r for r in rows.free if values[r] == word], count, "space", text.name, add)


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
