"""Replay: a sender that reads saved replies instead of calling Qwen."""

import json
from pathlib import Path

import pytest
from fakes import FakeSend, config
from pydantic import BaseModel, ConfigDict

from eda_agent.llm import LLMError, Prompt, ask
from eda_agent.replay import fingerprint, recording_sender, replay_sender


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


MESSAGES = [{"role": "system", "content": "rank"}, {"role": "user", "content": "5000 rows"}]
SCHEMA = {"type": "object"}


def test_a_recorded_reply_plays_back_when_nothing_changed(tmp_path: Path) -> None:
    record = recording_sender(FakeSend('{"column": "a"}', '{"column": "b"}'), tmp_path)
    record(MESSAGES, "inspector", SCHEMA)
    record(MESSAGES, "inspector", SCHEMA)

    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "inspector.1.json",
        "inspector.1.sha256",
        "inspector.2.json",
        "inspector.2.sha256",
    ]
    send = replay_sender(tmp_path)
    assert json.loads(send(MESSAGES, "inspector", SCHEMA).text) == {"column": "a"}
    assert json.loads(send(MESSAGES, "inspector", SCHEMA).text) == {"column": "b"}


@pytest.mark.parametrize(
    ("messages", "schema"),
    [
        ([MESSAGES[0], {"role": "user", "content": "5001 rows"}], SCHEMA),  # the data changed
        ([{"role": "system", "content": "rank harder"}, MESSAGES[1]], SCHEMA),  # the prompt changed
        (MESSAGES, {"type": "array"}),  # the reply schema changed
    ],
)
def test_a_changed_prompt_data_or_schema_makes_the_saved_reply_stale(
    tmp_path: Path, messages: list[dict], schema: dict
) -> None:
    recording_sender(FakeSend('{"column": "a"}'), tmp_path)(MESSAGES, "inspector", SCHEMA)

    with pytest.raises(LLMError, match="saved reply is stale: the prompt or data changed"):
        replay_sender(tmp_path)(messages, "inspector", schema)


def test_line_endings_do_not_change_the_fingerprint() -> None:
    windows = [{"role": "user", "content": "a\r\nb"}]
    unix = [{"role": "user", "content": "a\nb"}]

    assert fingerprint(windows, SCHEMA) == fingerprint(unix, SCHEMA)
    assert fingerprint(windows, SCHEMA) != fingerprint([{"role": "user", "content": "a b"}], SCHEMA)


def test_a_hand_written_reply_has_no_fingerprint_and_always_plays(tmp_path: Path) -> None:
    (tmp_path / "inspector.1.json").write_text('{"column": "a"}', encoding="utf-8")

    answer = replay_sender(tmp_path)([{"role": "user", "content": "anything"}], "inspector", SCHEMA)

    assert json.loads(answer.text) == {"column": "a"}
