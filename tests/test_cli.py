"""CLI: one command turns a CSV into a run folder, and failures are one readable line."""

import io
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from eda_agent import cli
from eda_agent.schemas import (
    CheckedClaim,
    Claim,
    Decision,
    Impact,
    Operation,
    Pending,
    Profile,
    SavedInsights,
    SavedPlan,
)

SAMPLE = Path(__file__).parents[1] / "samples" / "online_retail_5k.csv"
TINY = Path(__file__).parent / "fixtures" / "tiny.csv"


@pytest.fixture(autouse=True)
def work_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def freeze_clock(monkeypatch: pytest.MonkeyPatch) -> Path:
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 7, 14, 30, 5)

    monkeypatch.setattr(cli, "datetime", Frozen)
    return Path("runs") / "2026-12-07_143005"


REPLIES = Path(__file__).parent / "replies"


def no_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_has_terminal", lambda: False)


def at_a_terminal(monkeypatch: pytest.MonkeyPatch, typed: list[str]) -> list[str]:
    """Pretend a person sits at the keyboard and types `typed`. Returns the prompts they saw."""
    prompts: list[str] = []
    lines = iter(typed)

    def fake_input(prompt: str = "") -> str:
        prompts.append(prompt)
        return next(lines)

    monkeypatch.setattr(cli, "_has_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", fake_input)
    return prompts


def pending(
    issue_id: str, op: str, count: int, pct: float, *, restore: bool = False, **fields: object
) -> Pending:
    base = {
        "issue_id": issue_id,
        "op": op,
        "column": "",
        "operator": "",
        "value": "",
        "method": "",
        "target_type": "",
        "mapping": [],
        "reason": "because",
    }
    return Pending(
        issue_id=issue_id,
        operation=Operation.model_validate({**base, **fields}),
        impact=Impact(issue_id=issue_id, count=count, unit="rows", pct=pct),
        severity="" if restore else "HIGH",
        explanation="why it matters",
        restore=restore,
    )


@pytest.fixture
def replay_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer from hand-written replies: free, and needs no key."""
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(REPLIES / "sample"))


def test_sample_runs_end_to_end(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    run_dir = freeze_clock(monkeypatch)

    assert cli.main([str(SAMPLE), "--yes"]) == 0

    assert capsys.readouterr().out == (
        "Cleaned: runs/2026-12-07_143005/cleaned.csv (4,909 rows, 3 applied, 0 undone)\n"
        "Report: runs/2026-12-07_143005/report.html (4 findings, 3 charts, 1 dropped)\n"
    )
    assert sorted(p.name for p in run_dir.iterdir()) == [
        "cleaned.csv",
        "cleaned.parquet",
        "cleaned_rows.parquet",
        "cleaning_log.json",
        "data.parquet",
        "insights.json",
        "llm_log.jsonl",
        "plan.json",
        "profile.json",
        "profile_clean.json",
        "report.html",
    ]
    # Expected numbers come from samples/README.md.
    profile = Profile.model_validate_json((run_dir / "profile.json").read_text(encoding="utf-8"))
    nulls = {c.name: c.nulls for c in profile.columns}
    assert (profile.rows, profile.duplicate_rows) == (5000, 79)
    assert (nulls["CustomerID"], nulls["Description"]) == (1205, 12)


def test_saved_replies_are_announced_so_they_never_pass_for_real_qwen(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    freeze_clock(monkeypatch)

    cli.main([str(SAMPLE), "--yes"])

    assert (
        f"Using saved replies from {REPLIES / 'sample'}: no Qwen calls\n" in capsys.readouterr().err
    )


def test_without_yes_nobody_approves_so_it_stops_before_any_llm_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    freeze_clock(monkeypatch)
    no_terminal(monkeypatch)
    # An empty replay folder: any LLM call would fail, so this also proves none was made.
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(tmp_path / "empty"))

    assert cli.main([str(TINY)]) == 1

    assert capsys.readouterr().err.splitlines()[-1] == (
        "Error: no one to approve operations; add --yes"
    )
    assert list(Path("runs").iterdir()) == []


def test_stdin_that_is_a_terminal_is_a_different_error_from_bad_input() -> None:
    assert not issubclass(cli.NoTerminalError, cli.IngestError)


def test_an_empty_input_device_is_not_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    # On Windows, NUL (`< NUL`) answers isatty() with True, but nobody can type into it.
    with open(os.devnull, encoding="utf-8") as nothing:
        monkeypatch.setattr(sys, "stdin", nothing)

        assert cli._has_terminal() is False


def test_prompts_show_what_each_operation_does_and_how_much_it_touches() -> None:
    dup = pending("I1", "drop_duplicates", 79, 1.58)
    zero = pending("I3", "drop_rows_where", 12, 0.24, column="UnitPrice", operator="==", value="0")
    returns = pending(
        "F4",
        "drop_rows_where",
        72,
        1.44,
        restore=True,
        column="Quantity",
        operator="<",
        value="0",
    )

    assert cli.prompt_line(dup) == "drop 79 duplicate rows   -> 79 rows (1.58%)   y/n/note: "
    assert cli.prompt_line(zero) == (
        "drop rows where UnitPrice == 0   -> 12 rows (0.24%)   y/n/note: "
    )
    assert cli.prompt_line(returns) == (
        "drop rows where Quantity < 0   -> 72 rows (1.44%)   restore and apply? y/n/note: "
    )


def test_each_operation_is_asked_in_order_and_typed_answers_are_from_you(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = [
        pending("I1", "drop_duplicates", 79, 1.58),
        pending("I3", "drop_rows_where", 12, 0.24, column="UnitPrice", operator="==", value="0"),
    ]
    prompts = at_a_terminal(monkeypatch, ["y", "n it is a free gift"])

    decisions = cli.ask_each(asked)

    assert decisions == [
        Decision(issue_id="I1", approved=True, note="", source="you"),
        Decision(issue_id="I3", approved=False, note="it is a free gift", source="you"),
    ]
    assert prompts == [cli.prompt_line(p) for p in asked]


def test_an_unreadable_answer_asks_the_same_question_again(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = [pending("I1", "drop_duplicates", 79, 1.58)]
    prompts = at_a_terminal(monkeypatch, ["", "maybe", "YES"])

    decisions = cli.ask_each(asked)

    assert [(d.approved, d.source) for d in decisions] == [(True, "you")]
    assert prompts == [cli.prompt_line(asked[0])] * 3
    assert capsys.readouterr().out.count("Please answer y or n") == 2


def test_a_dismissed_issue_is_off_unless_you_restore_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = [
        pending(
            "F4",
            "drop_rows_where",
            72,
            1.44,
            restore=True,
            column="Quantity",
            operator="<",
            value="0",
        )
    ]
    at_a_terminal(monkeypatch, ["n"])

    decisions = cli.ask_each(asked)

    assert [(d.issue_id, d.approved) for d in decisions] == [("F4", False)]
    assert "F4 dismissed: why it matters" in capsys.readouterr().out


def test_the_sample_asks_three_questions_and_the_third_is_a_restore(
    monkeypatch: pytest.MonkeyPatch, replay_sample: None
) -> None:
    run_dir = freeze_clock(monkeypatch)
    # Hand counts on the sample: 79 duplicates, 12 zero prices, 72 negative quantities, of 5000.
    prompts = at_a_terminal(monkeypatch, ["y", "n zero price is a gift", "maybe", "yes"])

    assert cli.main([str(SAMPLE)]) == 0

    assert prompts == [
        "drop 79 duplicate rows   -> 79 rows (1.58%)   y/n/note: ",
        "drop rows where UnitPrice == 0   -> 12 rows (0.24%)   y/n/note: ",
        "drop rows where Quantity < 0   -> 72 rows (1.44%)   restore and apply? y/n/note: ",
        "drop rows where Quantity < 0   -> 72 rows (1.44%)   restore and apply? y/n/note: ",
    ]
    assert (run_dir / "report.html").exists()


def saved_plan(run_dir: Path) -> SavedPlan:
    return SavedPlan.model_validate_json((run_dir / "plan.json").read_text(encoding="utf-8"))


def test_yes_on_the_sample_saves_the_plan_and_restores_nothing(
    monkeypatch: pytest.MonkeyPatch, replay_sample: None
) -> None:
    run_dir = freeze_clock(monkeypatch)

    assert cli.main([str(SAMPLE), "--yes", "--question", "which countries buy the most?"]) == 0

    saved = saved_plan(run_dir)
    assert saved.question == "which countries buy the most?"
    # Counts are hand counts on the sample: 79 duplicates, 12 zero prices, 962 untrimmed
    # Descriptions, 72 negative quantities, all of 5000 rows (962 / 5000 = 19.24%).
    assert [
        (o.operation.issue_id, o.impact.count, o.impact.pct, o.decision.approved, o.decision.source)
        for o in saved.operations
    ] == [
        ("I1", 79, 1.58, True, "--yes"),
        ("I3", 12, 0.24, True, "--yes"),
        ("I4", 962, 19.24, True, "auto"),
        ("F4", 72, 1.44, False, "--yes"),
    ]
    html = (run_dir / "report.html").read_text(encoding="utf-8")
    assert "<td>I1</td><td>HIGH</td>" in html and "<td>I5</td><td>LOW</td>" in html
    assert "F4: A negative quantity is a return." in html
    assert "<li>I2: An id: leave it missing, never invent one.</li>" in html
    assert "<li>I5: There is no name to fill in.</li>" in html


def test_what_you_type_is_recorded_in_the_plan_and_the_report(
    monkeypatch: pytest.MonkeyPatch, replay_sample: None
) -> None:
    run_dir = freeze_clock(monkeypatch)
    at_a_terminal(monkeypatch, ["y", "n zero price is a gift", "yes restore it"])

    assert cli.main([str(SAMPLE)]) == 0

    decisions = {o.decision.issue_id: o.decision for o in saved_plan(run_dir).operations}
    assert [(d.approved, d.note, d.source) for d in decisions.values()] == [
        (True, "", "you"),
        (False, "zero price is a gift", "you"),
        (True, "", "auto"),
        (True, "restore it", "you"),
    ]
    html = (run_dir / "report.html").read_text(encoding="utf-8")
    assert "<td>not approved</td><td>you</td><td>zero price is a gift</td>" in html
    assert "<td>restored and approved</td><td>you</td><td>restore it</td>" in html


def test_yes_at_a_terminal_asks_nothing(
    monkeypatch: pytest.MonkeyPatch, replay_sample: None
) -> None:
    freeze_clock(monkeypatch)
    prompts = at_a_terminal(monkeypatch, [])

    assert cli.main([str(SAMPLE), "--yes"]) == 0

    assert prompts == []


@pytest.mark.parametrize("stop", [KeyboardInterrupt, EOFError])
def test_ctrl_c_at_a_prompt_is_one_line_and_keeps_what_was_written(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    replay_sample: None,
    stop: type[BaseException],
) -> None:
    run_dir = freeze_clock(monkeypatch)
    at_a_terminal(monkeypatch, [])

    def stopped(prompt: str = "") -> str:
        raise stop

    monkeypatch.setattr("builtins.input", stopped)

    assert cli.main([str(SAMPLE)]) == 130

    err = capsys.readouterr().err.splitlines()
    assert err[-1] == "Stopped. Files written so far are kept in runs/2026-12-07_143005"
    assert sorted(p.name for p in run_dir.iterdir()) == [
        "data.parquet",
        "llm_log.jsonl",
        "profile.json",
    ]


def test_ctrl_c_before_anything_is_written_says_so_and_leaves_no_folder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run_dir = freeze_clock(monkeypatch)

    def stopped(csv: Path) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "check_input", stopped)

    assert cli.main([str(SAMPLE), "--yes"]) == 130

    err = capsys.readouterr().err.splitlines()
    assert err[-1] == "Stopped. Nothing was written."
    assert not run_dir.exists()


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        (["--question", "which countries buy the most?"], "which countries buy the most?"),
        ([], None),
    ],
)
def test_question_goes_to_the_pipeline(
    monkeypatch: pytest.MonkeyPatch, replay_sample: None, extra: list[str], expected: str | None
) -> None:
    freeze_clock(monkeypatch)
    seen: dict = {}

    def fake_run(csv, run_dir, **kwargs):
        seen.update(kwargs)
        return Path("report.html")

    monkeypatch.setattr(cli, "run_pipeline", fake_run)

    cli.main([str(SAMPLE), "--yes", *extra])

    assert seen["question"] == expected


def test_a_missing_key_is_one_line_naming_the_setting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("EDA_AGENT_REPLIES", "DASHSCOPE_API_KEY", "QWEN_BASE_URL", "QWEN_MODEL"):
        monkeypatch.delenv(name, raising=False)

    assert cli.main([str(TINY), "--yes"]) == 1

    assert capsys.readouterr().err.startswith("Error: missing setting: DASHSCOPE_API_KEY")
    assert list(Path("runs").iterdir()) == []


def test_a_qwen_failure_is_one_line_and_keeps_the_data_and_profile(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    run_dir = freeze_clock(monkeypatch)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(tmp_path / "no_replies_here"))

    assert cli.main([str(TINY), "--yes"]) == 1

    assert (
        capsys.readouterr().err.splitlines()[-1].startswith("Error: no saved reply 1 for inspector")
    )
    # The log is written even for a failed call: a failed paid run is when you need the tokens.
    assert sorted(p.name for p in run_dir.iterdir()) == [
        "data.parquet",
        "llm_log.jsonl",
        "profile.json",
    ]


def test_bad_input_prints_one_line_and_leaves_no_run_folder(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["nope.csv"]) == 1

    assert capsys.readouterr().err == "Error: file not found: nope.csv\n"
    assert list(Path("runs").iterdir()) == []


def test_an_existing_run_folder_is_never_overwritten(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run_dir = freeze_clock(monkeypatch)
    run_dir.mkdir(parents=True)
    (run_dir / "report.html").write_text("old", encoding="utf-8")

    assert cli.main([str(TINY)]) == 1

    assert capsys.readouterr().err == ("Error: run folder already exists: runs/2026-12-07_143005\n")
    assert (run_dir / "report.html").read_text(encoding="utf-8") == "old"
    assert [p.name for p in run_dir.iterdir()] == ["report.html"]


def test_python_dash_m_works() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "eda_agent", "--help"], capture_output=True, text=True
    )

    assert result.returncode == 0
    assert "eda-agent" in result.stdout


def test_the_sample_run_cleans_the_data(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    # --yes on the hand-written replies approves drop duplicates (79 rows) and drop zero prices
    # (12 rows, none of them a duplicate of another): 5,000 - 79 - 12 = 4,909 by hand in DuckDB.
    run_dir = freeze_clock(monkeypatch)

    assert cli.main([str(SAMPLE), "--yes"]) == 0

    cleaned = Profile.model_validate_json(
        (run_dir / "profile_clean.json").read_text(encoding="utf-8")
    )
    assert (cleaned.rows, cleaned.duplicate_rows) == (4909, 0)


# --- the Answer line, the counts and UTF-8 output (T8) ---


def claim(text: str, *, kept: bool = True, answer: bool = False) -> CheckedClaim:
    return CheckedClaim(
        claim=Claim(kind="total", table="T1", group="g", value="1", text=text, answer=answer),
        kept=kept,
        found="found it",
    )


def write_insights_file(run_dir: Path, *claims: CheckedClaim, cannot_answer: str = "") -> None:
    saved = SavedInsights(
        question="q", charts=0, tables=[], claims=list(claims), cannot_answer=cannot_answer
    )
    (run_dir / "insights.json").write_text(saved.model_dump_json(), encoding="utf-8")


def fake_pipeline(monkeypatch: pytest.MonkeyPatch, *claims: CheckedClaim, **more: str) -> None:
    """A pipeline that only leaves insights.json and a report path."""

    def fake_run(csv, run_dir, **kwargs):
        write_insights_file(run_dir, *claims, **more)
        return run_dir / "report.html"

    monkeypatch.setattr(cli, "run_pipeline", fake_run)


def test_with_a_question_the_answer_is_printed_before_the_report_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    freeze_clock(monkeypatch)

    assert cli.main([str(SAMPLE), "--yes", "--question", "which countries buy the most?"]) == 0

    # The answer claim and 3 findings are kept; Norway's claim (75, not 73) is dropped.
    assert capsys.readouterr().out.splitlines()[1:] == [
        "Answer: United Kingdom bought the most: 42845 units.",
        "Report: runs/2026-12-07_143005/report.html (3 findings, 3 charts, 1 dropped)",
    ]


def test_a_question_the_tables_cannot_answer_prints_the_reason(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    freeze_clock(monkeypatch)
    fake_pipeline(monkeypatch, claim("a finding"), cannot_answer="The tables hold no dates.")

    cli.main([str(TINY), "--yes", "--question", "which month?"])

    assert capsys.readouterr().out.splitlines() == [
        "Answer: can't answer: The tables hold no dates.",
        "Report: runs/2026-12-07_143005/report.html (1 findings, 0 charts, 0 dropped)",
    ]


def test_a_dropped_answer_prints_no_checked_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    freeze_clock(monkeypatch)
    fake_pipeline(monkeypatch, claim("wrong 5", kept=False, answer=True), claim("a finding"))

    cli.main([str(TINY), "--yes", "--question", "which month?"])

    assert capsys.readouterr().out.splitlines() == [
        "Answer: no checked answer",
        "Report: runs/2026-12-07_143005/report.html (1 findings, 0 charts, 1 dropped)",
    ]


def test_an_answer_that_spans_lines_is_printed_on_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    freeze_clock(monkeypatch)
    fake_pipeline(monkeypatch, claim("France sold\n 110   units.", answer=True))

    cli.main([str(TINY), "--yes", "--question", "q"])

    assert "Answer: France sold 110 units.\n" in capsys.readouterr().out


def test_without_a_question_there_is_no_answer_line_but_still_counts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    freeze_clock(monkeypatch)
    fake_pipeline(monkeypatch, claim("a finding"), claim("wrong", kept=False))

    cli.main([str(TINY), "--yes"])

    assert capsys.readouterr().out == (
        "Report: runs/2026-12-07_143005/report.html (1 findings, 0 charts, 1 dropped)\n"
    )


def test_a_pipeline_that_leaves_no_insights_file_prints_no_counts_and_no_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replay_sample: None
) -> None:
    freeze_clock(monkeypatch)
    monkeypatch.setattr(cli, "run_pipeline", lambda csv, run_dir, **kw: Path("report.html"))

    cli.main([str(TINY), "--yes", "--question", "q"])

    assert capsys.readouterr().out == "Report: report.html\n"


def test_output_is_utf_8_even_when_the_console_is_cp1252(
    monkeypatch: pytest.MonkeyPatch, replay_sample: None
) -> None:
    # Piped output on Windows defaults to cp1252, which cannot write these characters.
    freeze_clock(monkeypatch)
    fake_pipeline(monkeypatch, claim("Norway → 大 ✓ 1 unit.", answer=True))
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", console)

    assert cli.main([str(TINY), "--yes", "--question", "q"]) == 0

    console.flush()
    assert "Answer: Norway → 大 ✓ 1 unit." in raw.getvalue().decode("utf-8")
