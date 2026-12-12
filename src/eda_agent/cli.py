"""The eda-agent command: run the pipeline on one CSV."""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from eda_agent.approval import approve_all
from eda_agent.config import Config, ConfigError, load_config
from eda_agent.graph import run_pipeline
from eda_agent.llm import LLMError, Sender
from eda_agent.replay import replay_sender
from eda_agent.stages.ingest import IngestError, check_input


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="eda-agent", description="Profile a CSV, find issues and plan the cleaning."
    )
    parser.add_argument("csv", type=Path, help="path to a UTF-8 CSV file")
    parser.add_argument("--yes", action="store_true", help="approve every proposed operation")
    args = parser.parse_args(argv)

    run_dir = Path("runs") / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    try:
        run_dir.mkdir(parents=True)
    except FileExistsError:
        return _fail(f"run folder already exists: {run_dir.as_posix()}")

    try:
        # Cheap checks first, so a mistake never costs an LLM call.
        check_input(args.csv)
        config, send = _backend()
        if not args.yes:
            raise IngestError("no one to approve operations; add --yes")
        report_path = run_pipeline(args.csv, run_dir, config=config, decide=approve_all, send=send)
    except (IngestError, ConfigError, LLMError) as error:
        if not any(run_dir.iterdir()):
            run_dir.rmdir()
        return _fail(str(error))

    print(f"Report: {report_path.as_posix()}")
    return 0


def _backend() -> tuple[Config, Sender | None]:
    """Real Qwen from the environment, or saved replies if EDA_AGENT_REPLIES names a folder."""
    replies = os.environ.get("EDA_AGENT_REPLIES")
    if replies:
        print(f"Using saved replies from {replies}: no Qwen calls", file=sys.stderr)
        return Config(api_key="replay", base_url="replay", model="replay"), replay_sender(
            Path(replies)
        )
    return load_config(), None


def _fail(message: str) -> int:
    print(f"Error: {message}", file=sys.stderr)
    return 1
