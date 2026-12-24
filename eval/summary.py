"""The full run's numbers put together: per table, and one summary over all of them.

Per table, the 3 rounds are added together. In the summary each table counts the same: in every
round the tables' shares are averaged, and the rounds are shown as average ± spread (the sample
standard deviation).
"""

from dataclasses import fields
from statistics import mean, stdev

from eval.score import FULL_RUN, Score, TypeScore

# cleaner -> (table, seed) -> its score
Results = dict[str, dict[tuple[str, int], Score]]


def merged(scores: list[Score]) -> Score:
    """One table's rounds added together. How far off is averaged over all the cells."""
    first = scores[0]
    types = {
        kind: TypeScore(
            **{
                f.name: sum(getattr(s.types[kind], f.name) for s in scores)
                for f in fields(TypeScore)
            }
        )
        for kind in first.types
    }
    named = None
    if all(s.named is not None for s in scores):
        named = {}
        for kind in dict.fromkeys(k for s in scores for k in s.named):
            pairs = [s.named[kind] for s in scores if kind in s.named]
            named[kind] = (sum(a for a, _ in pairs), sum(b for _, b in pairs))
    return Score(
        types=types,
        far_off=_together([s.far_off for s in scores]),
        far_off_negative=_together([s.far_off_negative for s in scores]),
        broken=sum(s.broken for s in scores),
        lost=sum(s.lost for s in scores),
        named=named,
        good=sum(s.good for s in scores),
        rows=sum(s.rows for s in scores),
        full=first.full,
        failed=any(s.failed for s in scores),
    )


def _together(rounds: list[dict]) -> dict:
    """How far off per column, over all the cells of all the rounds."""
    result = {}
    for column in dict.fromkeys(c for one in rounds for c in one):
        pairs = [one.get(column, (None, 0)) for one in rounds]
        count = sum(n for _, n in pairs)
        total = sum(value * n for value, n in pairs if n)
        result[column] = (total / count if count else None, count)
    return result


def _share(mark: str, kind: str):
    """A score's share of one mark in one mistake type, in percent. None if none was planted."""

    def of(score: Score) -> float | None:
        total = score.types.get(kind)
        return 100 * getattr(total, mark) / total.planted if total and total.planted else None

    return of


def _over_rounds(scores: dict[tuple[str, int], Score], value) -> list[float]:
    """For each round, the average of `value` over the tables that have it."""
    rounds = []
    for seed in sorted({seed for _, seed in scores}):
        found = [value(s) for (_, at), s in scores.items() if at == seed]
        found = [v for v in found if v is not None]
        if found:
            rounds.append(mean(found))
    return rounds


def summary_text(results: Results) -> str:
    """The summary over all tables and rounds: one column per cleaner."""
    names = list(results)

    def line(label: str, value, digits: int = 1) -> str:
        cells = []
        for scores in results.values():
            rounds = _over_rounds(scores, value)
            spread = stdev(rounds) if len(rounds) > 1 else 0.0
            cells.append(f"{mean(rounds):.{digits}f} ± {spread:.{digits}f}" if rounds else "-")
        return f"{label:<26}" + "".join(f"{c:>18}" for c in cells)

    head = f"{'':<26}" + "".join(f"{n:>18}" for n in names)
    lines = [head]
    for title, mark in (("Fixed", "fixed"), ("Found", "found")):
        lines.append(f"{title} (% of planted)")
        lines += [line(f"  {label}", _share(mark, kind)) for kind, label in FULL_RUN.items()]
    lines.append("Other marks (% of planted)")
    lines.append(line("  Extreme numbers softened", _share("softened", "extreme")))
    lines.append(line("  Negative numbers softened", _share("softened", "negative")))
    for mark in ("emptied", "deleted", "missed"):
        for kind in ("extreme", "negative"):
            lines.append(line(f"  {FULL_RUN[kind].split()[0]} numbers {mark}", _share(mark, kind)))
    lines.append(line("Good cells broken (%)", lambda s: 100 * s.broken / s.good, 2))
    lines.append(line("Rows lost (%)", lambda s: 100 * s.lost / s.rows, 2))
    failed = [
        f"{sum(s.failed for s in scores.values())} of {len(scores)}" for scores in results.values()
    ]
    lines.append(f"{'Failed runs':<26}" + "".join(f"{f:>18}" for f in failed))
    return "\n".join(lines)
