"""The eda-agent command: run the pipeline on one CSV."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from eda_agent.graph import run_pipeline
from eda_agent.stages.ingest import IngestError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="eda-agent", description="Profile a CSV and write an HTML report."
    )
    parser.add_argument("csv", type=Path, help="path to a UTF-8 CSV file")
    args = parser.parse_args(argv)

    run_dir = Path("runs") / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    try:
        run_dir.mkdir(parents=True)
    except FileExistsError:
        return _fail(f"run folder already exists: {run_dir.as_posix()}")

    try:
        report_path = run_pipeline(args.csv, run_dir)
    except IngestError as error:
        if not any(run_dir.iterdir()):
            run_dir.rmdir()
        return _fail(str(error))

    print(f"Report: {report_path.as_posix()}")
    return 0


def _fail(message: str) -> int:
    print(f"Error: {message}", file=sys.stderr)
    return 1
