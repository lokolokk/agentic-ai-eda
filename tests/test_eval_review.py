"""Two fixes to the scorer from the code review of milestone 7."""

import json
import shutil
from pathlib import Path

import duckdb
import pytest

from eval import run, score


def test_a_folder_without_the_messy_hash_is_not_scored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """`eval.run` writes the hash last, so a folder without it is a run that stopped."""
    monkeypatch.chdir(tmp_path)
    assert run.main(["seattle-weather", "--cleaner", "rules"]) == 0
    seed = tmp_path / "runs" / "eval" / "seattle-weather" / "seed-1"
    shutil.copytree(seed / "rules", seed / "system")
    (seed / "system" / "messy.sha256").unlink()
    capsys.readouterr()

    assert score.main(["seattle-weather"]) == 0
    text = capsys.readouterr().out
    assert "Simple rules" in text
    assert "Our system" not in text

    (seed / "rules" / "messy.sha256").unlink()
    assert score.main(["seattle-weather"]) == 1
    assert "Nothing to score" in capsys.readouterr().err


def test_a_planted_word_that_is_emptied_is_removed_not_missed(tmp_path: Path) -> None:
    """Both rows were planted as `rian`. One comes back as '', the other as only spaces."""
    (tmp_path / "clean.csv").write_text(
        "day,weather\n2020-01-01,rain\n2020-01-02,rain\n2020-01-03,sun\n", encoding="utf-8"
    )
    mistakes = [
        {
            "row": row,
            "column": "weather",
            "type": "misspelling",
            "original": "rain",
            "planted": "rian",
            "copies": None,
        }
        for row in (0, 1)
    ]
    (tmp_path / "answer_key.json").write_text(json.dumps({"seed": 0, "mistakes": mistakes}))
    (tmp_path / "row_map.json").write_text(json.dumps([0, 1, 2]))
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE t AS SELECT * FROM (VALUES (DATE '2020-01-01', ''), "
            "(DATE '2020-01-02', '   '), (DATE '2020-01-03', 'sun')) AS v(day, weather)"
        )
        con.sql("SELECT * FROM t").write_parquet(str(tmp_path / "cleaned.parquet"))
        con.sql("SELECT range AS input_row FROM range(3)").write_parquet(
            str(tmp_path / "cleaned_rows.parquet")
        )

    result = score.score(tmp_path / "clean.csv", tmp_path, tmp_path)

    marks = result.types["misspelling"]
    assert (marks.planted, marks.fixed, marks.missed, marks.removed, marks.found) == (2, 0, 0, 2, 2)
    assert (result.broken, result.lost) == (0, 0)
