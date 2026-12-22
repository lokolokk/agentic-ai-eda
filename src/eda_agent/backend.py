"""Which Qwen the run talks to: the real one from the environment, or saved replies."""

import os
import sys
from pathlib import Path

from eda_agent.config import Config, load_config
from eda_agent.llm import Sender
from eda_agent.replay import replay_sender


def backend() -> tuple[Config, Sender | None]:
    """Real Qwen from the environment, or saved replies if EDA_AGENT_REPLIES names a folder."""
    replies = os.environ.get("EDA_AGENT_REPLIES")
    if replies:
        print(f"Using saved replies from {replies}: no Qwen calls", file=sys.stderr)
        return Config(api_key="replay", base_url="replay", model="replay"), replay_sender(
            Path(replies)
        )
    return load_config(), None


def mode_line() -> str:
    """One line for the app's page: is Qwen called, or are saved replies played?"""
    replies = os.environ.get("EDA_AGENT_REPLIES")
    if replies:
        return f"Saved replies from {Path(replies).name}: no Qwen calls, free."
    return "Real Qwen: every run costs money."
