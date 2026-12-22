"""Plain-text lines shared by the terminal and the app: safe text, and the three lines a finished
run (or a re-clean attempt) leaves: Cleaned, Answer, Report."""

from pathlib import Path

from eda_agent.schemas import CleaningLog, SavedInsights


def plain(text: str) -> str:
    """Text from Qwen or the data, safe to print: a control character (an escape code that clears
    the screen, a bell) becomes a space. Lines stay lines."""
    return "\n".join(
        "".join(c if c.isprintable() else " " for c in line) for line in text.splitlines()
    )


def one_line(text: str) -> str:
    return " ".join(plain(text).split())


def answer_line(saved: SavedInsights) -> str:
    """The answer code checked, or why there is none."""
    answer = next((c for c in saved.claims if c.claim.answer), None)
    if answer and answer.kept:
        return f"Answer: {one_line(answer.claim.text)}"
    if saved.cannot_answer:
        return f"Answer: can't answer: {one_line(saved.cannot_answer)}"
    return "Answer: no checked answer"


def counts(saved: SavedInsights) -> str:
    findings = sum(c.kept and not c.claim.answer for c in saved.claims)
    dropped = sum(not c.kept for c in saved.claims)
    return f" ({findings} findings, {saved.charts} charts, {dropped} dropped)"


def run_lines(folder: Path, report_path: Path, question: str | None) -> list[str]:
    """What a run (or a re-clean attempt) left in `folder`: cleaned file, answer, report."""
    lines = []
    log_path = folder / "cleaning_log.json"
    if log_path.is_file():  # a run that cleaned leaves one; a stand-in pipeline may not
        log = CleaningLog.model_validate_json(log_path.read_text(encoding="utf-8"))
        applied = sum(o.status == "applied" for o in log.operations)
        lines.append(
            f"Cleaned: {(folder / 'cleaned.csv').as_posix()} "
            f"({log.rows_after:,} rows, {applied} applied, {len(log.operations) - applied} undone)"
        )
    tally = ""
    insights_path = folder / "insights.json"
    if insights_path.is_file():  # no file, no counts: a stand-in pipeline may not leave one
        saved = SavedInsights.model_validate_json(insights_path.read_text(encoding="utf-8"))
        if question:
            lines.append(answer_line(saved))
        tally = counts(saved)
    lines.append(f"Report: {report_path.as_posix()}{tally}")
    return lines
