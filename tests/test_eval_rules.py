"""The simple rules on a tiny table worked out by hand, then run and score on the real one."""

from pathlib import Path

import duckdb
import pytest

from eval import run, score
from eval.cleaners import simple_rules

TINY = """day,temp,weather
2020-01-01,10.0,rain
2020-01-02,11.0,rain
2020-01-03,12.0,RAIN
2020-01-04,13.0,rian
2020-01-05,14.0,Sun
2020-01-06,1000.0,sun
2020-01-04,13.0,rian
"""
# By hand. The copy of 01-04 goes. Temperatures 10, 11, 12, 13, 13, 14, 1000: the quarters are
# 11.5 and 13.5, so the limits are 11.5 - 3 and 13.5 + 3, and only 1000 is pulled in, to 16.5.
# `rian` is a misspelling: no simple rule touches it.
CLEANED = [
    ("2020-01-01", 10.0, "rain"),
    ("2020-01-02", 11.0, "rain"),
    ("2020-01-03", 12.0, "rain"),
    ("2020-01-04", 13.0, "rian"),
    ("2020-01-05", 14.0, "sun"),
    ("2020-01-06", 16.5, "sun"),
]


def _rows(out: Path) -> list[tuple]:
    with duckdb.connect() as con:
        sql = "SELECT day::VARCHAR, temp, weather FROM read_parquet(?)"
        return con.execute(sql, [str(out / "cleaned.parquet")]).fetchall()


def test_the_four_rules_on_a_tiny_table(tmp_path: Path) -> None:
    (tmp_path / "messy.csv").write_text(TINY, encoding="utf-8", newline="\n")
    out = tmp_path / "rules"
    out.mkdir()

    log = simple_rules(tmp_path / "messy.csv", out)

    assert _rows(out) == CLEANED
    assert [(o.description, o.status) for o in log.operations] == [
        ("merge 2 spellings in weather", "applied"),
        ("trim spaces in weather", "applied"),
        ("drop duplicate rows", "applied"),
        ("cap outliers in temp (iqr)", "applied"),
    ]


def test_no_lowercase_step_when_nothing_has_a_capital(tmp_path: Path) -> None:
    (tmp_path / "messy.csv").write_text("temp,weather\n1.0,rain\n2.0,sun\n", encoding="utf-8")

    log = simple_rules(tmp_path / "messy.csv", tmp_path)

    assert not any(o.description.startswith("merge") for o in log.operations)


def test_run_then_score_on_the_weather_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.chdir(tmp_path)

    assert run.main(["seattle-weather", "--cleaner", "rules"]) == 0
    assert run.main(["seattle-weather", "--cleaner", "rules"]) == 0  # free, so it may run again
    capsys.readouterr()
    assert score.main(["seattle-weather"]) == 0

    out = tmp_path / "runs" / "eval" / "seattle-weather" / "seed-1"
    assert (out / "rules" / "messy.sha256").is_file()
    text = " ".join(capsys.readouterr().out.split())
    # By construction: the rules undo these three exactly, and never a misspelling.
    for line in (
        "Repeated rows 40 of 40 fixed",
        "Extra spaces 40 of 40 fixed",
        "Capital letters 10 of 10 fixed",
        "Misspellings 0 of 30 fixed",
    ):
        assert line in text
    assert "Our system" not in text


def test_score_says_so_when_nothing_was_cleaned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.chdir(tmp_path)

    assert score.main(["seattle-weather"]) == 1
    assert "eval.run" in capsys.readouterr().err
