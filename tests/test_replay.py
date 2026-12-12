"""Replay: a sender that reads saved replies instead of calling Qwen."""

import json
from pathlib import Path

import pytest
from fakes import config
from pydantic import BaseModel, ConfigDict

from eda_agent.llm import LLMError, Prompt, ask
from eda_agent.replay import replay_sender


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    column: str


PROMPT = Prompt(name="inspector_v1", text="rank")


def ask_once(folder: Path, tmp_path: Path) -> Pick:
    return ask(
        PROMPT,
        "data",
        Pick,
        config=config(),
        log_path=tmp_path / "log",
        send=replay_sender(folder),
    )


def test_replies_play_back_in_order_per_agent(tmp_path: Path) -> None:
    (tmp_path / "inspector.1.json").write_text('{"column": "a"}', encoding="utf-8")
    (tmp_path / "inspector.2.json").write_text('{"column": "b"}', encoding="utf-8")
    send = replay_sender(tmp_path)
    messages = [{"role": "user", "content": "x"}]

    first = send(messages, "inspector", {})
    second = send(messages, "inspector", {})

    assert (json.loads(first.text), json.loads(second.text)) == ({"column": "a"}, {"column": "b"})
    assert (first.input_tokens, first.finish_reason) == (None, "stop")


def test_a_missing_reply_is_a_loud_one_line_error(tmp_path: Path) -> None:
    with pytest.raises(LLMError, match=r"no saved reply 1 for inspector in .*; record one"):
        ask_once(tmp_path, tmp_path)


def test_a_replayed_bad_reply_is_retried_like_a_real_one(tmp_path: Path) -> None:
    (tmp_path / "inspector.1.json").write_text("nope", encoding="utf-8")
    (tmp_path / "inspector.2.json").write_text('{"column": "a"}', encoding="utf-8")

    assert ask_once(tmp_path, tmp_path).column == "a"
