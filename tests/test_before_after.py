"""Before and after (T17): the cleaner keeps each cleaned row's input row number, so the first rows
can be shown with their changed cells marked and the removed rows listed. Counted by hand."""

from pathlib import Path

import duckdb
from test_clean import APPLY, op, planned, saved, table

from eda_agent.stages.before_after import before_after
from eda_agent.stages.clean import clean

COLUMNS = {"d": "VARCHAR", "q": "BIGINT", "n": "VARCHAR"}
ROWS = [
    ("MUG ", 1, "7"),  # input row 0: trimmed to MUG
    ("MUG", 1, "7"),  # input row 1: a duplicate of row 0 once trimmed, so removed
    ("CUP", 2, "8"),  # input row 2: untouched (its n becomes the number 8: same text)
    ("BOWL", 3, None),  # input row 3: a missing n stays missing
]
PLAN = (
    planned(op("trim_whitespace", "d", issue_id="I1"), count=1),
    planned(op("drop_duplicates", issue_id="I2"), count=1),
    planned(op("parse_type", "n", issue_id="I3", target_type="integer"), count=3),
)


def run_dir(tmp_path: Path, *items, apply=None, rows=ROWS) -> Path:
    """A run folder: the input as data.parquet, then Clean's files."""
    out = tmp_path / "run"
    out.mkdir()
    path = table(tmp_path, COLUMNS, rows)
    (out / "data.parquet").write_bytes(path.read_bytes())
    clean(out / "data.parquet", saved(*items), out, apply=apply)
    return out


def test_the_cleaner_writes_each_cleaned_rows_input_row_number(tmp_path: Path) -> None:
    out = run_dir(tmp_path, *PLAN)
    kept = duckdb.sql(
        f"SELECT input_row FROM '{(out / 'cleaned_rows.parquet').as_posix()}'"
    ).fetchall()
    assert kept == [(0,), (2,), (3,)]  # 0-based, like DuckDB's file_row_number; row 1 is gone
    assert duckdb.sql(
        f"SELECT count(*) FROM '{(out / 'cleaned.parquet').as_posix()}'"
    ).fetchall() == [(3,)]


def test_a_trimmed_cell_is_marked_and_shows_what_it_was(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path, *PLAN), 10)
    assert result.columns == ["d", "q", "n"]
    first = result.rows[0]
    assert first.input_row == 0
    assert first.cells == ["MUG", "1", "7"]
    assert first.changed == ["d"]  # n went from "7" to 7: the same text, so not marked
    assert first.before == {"d": "MUG "}


def test_untouched_and_missing_cells_are_not_marked(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path, *PLAN), 10)
    assert [r.input_row for r in result.rows] == [0, 2, 3]
    assert result.rows[1].changed == [] and result.rows[2].changed == []
    assert result.rows[2].cells == ["BOWL", "3", None]  # a missing cell stays missing


def test_a_dropped_duplicate_is_listed_with_its_input_row(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path, *PLAN), 10)
    assert result.removed_total == 1
    assert [(r.input_row, r.cells) for r in result.removed] == [(1, ["MUG", "1", "7"])]


def test_only_the_first_n_rows_are_returned_but_the_removed_total_is_whole(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path, *PLAN), 2)
    assert [r.input_row for r in result.rows] == [0, 2]
    assert result.removed_total == 1


def test_the_removed_list_is_capped_at_n(tmp_path: Path) -> None:
    drop_all_but_bowl = planned(
        op("drop_rows_where", "d", issue_id="I9", operator="!=", value="BOWL"), count=3
    )
    result = before_after(run_dir(tmp_path, drop_all_but_bowl), 2)
    assert result.removed_total == 3
    assert [r.input_row for r in result.removed] == [0, 1]
    assert [r.input_row for r in result.rows] == [3]  # rows line up after drops in the middle


def test_a_run_with_no_operations_marks_and_removes_nothing(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path), 10)
    assert [r.input_row for r in result.rows] == [0, 1, 2, 3]
    assert all(r.changed == [] for r in result.rows)
    assert result.removed == [] and result.removed_total == 0
    assert result.rows[0].cells[0] == "MUG "  # nothing was trimmed


def test_an_undone_operation_leaves_nothing_marked(tmp_path: Path) -> None:
    def misbehave(operation, impact, src):  # changes another column, so Clean takes it back
        return f"SELECT * REPLACE (q + 1 AS q) FROM {src.name}", []

    out = run_dir(tmp_path, PLAN[0], apply={**APPLY, "trim_whitespace": misbehave})
    result = before_after(out, 10)
    assert all(r.changed == [] for r in result.rows)
    assert result.rows[0].cells == ["MUG ", "1", "7"]


def test_the_cleaned_files_are_the_same_with_or_without_the_row_file(tmp_path: Path) -> None:
    out = run_dir(tmp_path, *PLAN)
    assert (out / "cleaned.csv").read_text(encoding="utf-8").splitlines() == [
        "d,q,n",
        "MUG,1,7",
        "CUP,2,8",
        "BOWL,3,",
    ]
    names = [
        c[0]
        for c in duckdb.sql(
            f"DESCRIBE SELECT * FROM '{(out / 'cleaned.parquet').as_posix()}'"
        ).fetchall()
    ]
    assert names == ["d", "q", "n"]  # the row file is separate: cleaned.parquet gains no column


def test_an_attempt_folder_is_compared_with_the_parent_runs_input(tmp_path: Path) -> None:
    parent = run_dir(tmp_path)  # the first run: nothing approved
    attempt = parent / "attempt_1"
    attempt.mkdir()
    clean(parent / "data.parquet", saved(*PLAN), attempt)  # a re-clean reads the parent's input
    assert not (attempt / "data.parquet").exists()

    result = before_after(attempt, 10, data=parent / "data.parquet")

    assert [r.input_row for r in result.rows] == [0, 2, 3]
    assert result.rows[0].changed == ["d"] and result.rows[0].before == {"d": "MUG "}
    assert result.removed_total == 1 and result.removed[0].input_row == 1


TRIMMED = [("A ", 1, "1"), ("B", 2, "2"), ("C ", 3, "3"), (" D", 4, "4"), ("E", 5, "5")]
TRIM = planned(op("trim_whitespace", "d", issue_id="I1"), count=3)


def test_only_the_changed_rows_can_be_asked_for(tmp_path: Path) -> None:
    out = run_dir(tmp_path, TRIM, rows=TRIMMED)
    result = before_after(out, 10, changed_only=True)
    assert [r.input_row for r in result.rows] == [0, 2, 3]  # rows 1 and 4 were already clean
    assert [r.before for r in result.rows] == [{"d": "A "}, {"d": "C "}, {"d": " D"}]
    assert (result.changed_rows, result.changed_cells) == (3, 3)


def test_changed_only_stops_at_n_but_the_totals_count_them_all(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path, TRIM, rows=TRIMMED), 2, changed_only=True)
    assert [r.input_row for r in result.rows] == [0, 2]
    assert (result.changed_rows, result.changed_cells) == (3, 3)


def test_the_totals_are_there_without_changed_only_too(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path, TRIM, rows=TRIMMED), 2)
    assert [r.input_row for r in result.rows] == [0, 1]
    assert (result.changed_rows, result.changed_cells) == (3, 3)


def test_nothing_changed_means_no_rows_and_zero_totals(tmp_path: Path) -> None:
    result = before_after(run_dir(tmp_path), 10, changed_only=True)
    assert result.rows == [] and (result.changed_rows, result.changed_cells) == (0, 0)


def test_the_sample_totals_match_plain_duckdb(tmp_path: Path) -> None:
    # Row 0 of PLAN's data: one trimmed cell in the first kept row (MUG), nothing else changed.
    result = before_after(run_dir(tmp_path, *PLAN), 10, changed_only=True)
    assert [(r.input_row, r.changed) for r in result.rows] == [(0, ["d"])]
    assert (result.changed_rows, result.changed_cells) == (1, 1)
