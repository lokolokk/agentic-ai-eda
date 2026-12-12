"""llm.ask: validates Qwen's reply, retries with the error, logs each call, never leaks the key."""

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import openai
import pytest
from pydantic import BaseModel, ConfigDict

from eda_agent.config import Config
from eda_agent.llm import Answer, LLMError, Prompt, ask, qwen_sender

KEY = "sk-test-not-real-1234"
PROMPT = Prompt(name="inspector_v1", text="You rank data issues.")


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    column: str


def config(**prices: float) -> Config:
    return Config(api_key=KEY, base_url="https://example.test/v1", model="qwen-test", **prices)


class FakeSend:
    """Plays back canned answers and records the messages it was sent."""

    def __init__(self, *texts: str | None, finish: str = "stop") -> None:
        self.texts = list(texts)
        self.finish = finish
        self.calls: list[list[dict]] = []

    def __call__(self, messages: list[dict], name: str, schema: dict) -> Answer:
        self.calls.append([dict(m) for m in messages])
        return Answer(
            text=self.texts.pop(0), input_tokens=100, output_tokens=20, finish_reason=self.finish
        )


def log_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_a_good_reply_is_parsed_and_logged(tmp_path: Path) -> None:
    log = tmp_path / "llm_log.jsonl"
    send = FakeSend('{"column": "Quantity"}')

    result = ask(
        PROMPT,
        "<profile>...</profile>",
        Pick,
        config=config(price_input_per_m=1.0, price_output_per_m=5.0),
        log_path=log,
        send=send,
    )

    assert result == Pick(column="Quantity")
    assert send.calls[0] == [
        {"role": "system", "content": "You rank data issues."},
        {"role": "user", "content": "<profile>...</profile>"},
    ]
    assert log_lines(log) == [
        {
            "prompt": "inspector_v1",
            "model": "qwen-test",
            "temperature": 0,
            "input_tokens": 100,
            "output_tokens": 20,
            "cost": 0.0002,
            "retries": 0,
            "ok": True,
        }
    ]


def test_bad_json_is_retried_with_a_short_error(tmp_path: Path) -> None:
    send = FakeSend("{not json", '{"column": "Quantity"}')

    result = ask(PROMPT, "data", Pick, config=config(), log_path=tmp_path / "log", send=send)

    assert result.column == "Quantity"
    retry = send.calls[1]
    assert retry[2] == {"role": "assistant", "content": "{not json"}
    assert retry[3]["role"] == "user"
    assert "Invalid JSON" in retry[3]["content"]
    assert log_lines(tmp_path / "log")[0]["retries"] == 1


def test_the_retry_message_names_the_field_without_echoing_the_reply(tmp_path: Path) -> None:
    def no_quantity(pick: Pick) -> None:
        if pick.column == "Quantity":
            raise ValueError("Quantity is not allowed here")

    send = FakeSend(
        '{"column": "Quantity"}', '{"column": "x", "extra": "' + "z" * 50 + '"}', '{"column": "x"}'
    )

    ask(
        PROMPT,
        "data",
        Pick,
        config=config(),
        log_path=tmp_path / "log",
        send=send,
        check=no_quantity,
    )

    first, second = send.calls[1][-1]["content"], send.calls[2][-1]["content"]
    assert "Quantity is not allowed here" in first
    assert "extra: Extra inputs are not permitted" in second
    for message in (first, second):
        assert "input_value" not in message
        assert "zzzz" not in message
        assert "http" not in message


def test_three_bad_replies_raise_and_still_log(tmp_path: Path) -> None:
    log = tmp_path / "log"
    send = FakeSend("nope", "nope", "nope")

    with pytest.raises(LLMError, match=r"no valid answer after 3 tries \(inspector\)"):
        ask(PROMPT, "data", Pick, config=config(), log_path=log, send=send)

    assert len(send.calls) == 3
    line = log_lines(log)[0]
    assert (line["ok"], line["retries"], line["input_tokens"]) == (False, 2, 300)


def test_a_bug_in_a_check_is_not_retried(tmp_path: Path) -> None:
    def broken(pick: Pick) -> None:
        raise KeyError("bug")

    send = FakeSend('{"column": "Quantity"}', '{"column": "Quantity"}')

    with pytest.raises(KeyError):
        ask(
            PROMPT,
            "data",
            Pick,
            config=config(),
            log_path=tmp_path / "log",
            send=send,
            check=broken,
        )

    assert len(send.calls) == 1


def test_an_empty_or_cut_off_reply_is_retried_with_a_hint(tmp_path: Path) -> None:
    send = FakeSend(None, '{"column": "Qu', '{"column": "Quantity"}')

    ask(PROMPT, "data", Pick, config=config(), log_path=tmp_path / "log", send=send)
    assert "empty" in send.calls[1][-1]["content"]

    cut = FakeSend('{"column": "Qu', '{"column": "Qu', '{"column": "Qu', finish="length")
    with pytest.raises(LLMError):
        ask(PROMPT, "data", Pick, config=config(), log_path=tmp_path / "log2", send=cut)
    assert "cut off" in cut.calls[1][-1]["content"]


def test_cost_is_null_without_prices(tmp_path: Path) -> None:
    ask(
        PROMPT,
        "d",
        Pick,
        config=config(),
        log_path=tmp_path / "log",
        send=FakeSend('{"column": "a"}'),
    )

    assert log_lines(tmp_path / "log")[0]["cost"] is None


def test_the_key_never_reaches_the_log(tmp_path: Path) -> None:
    with pytest.raises(LLMError):
        ask(
            PROMPT,
            KEY,
            Pick,
            config=config(),
            log_path=tmp_path / "log",
            send=FakeSend("a", "b", "c"),
        )

    assert KEY not in (tmp_path / "log").read_text(encoding="utf-8")


class FakeOpenAI:
    """Stands in for openai.OpenAI: records the request, returns one reply or raises."""

    def __init__(self, reply: str = '{"column": "a"}', error: Exception | None = None) -> None:
        self.request: dict = {}
        self.error = error
        self.reply = reply
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request: object) -> SimpleNamespace:
        self.request = request
        if self.error:
            raise self.error
        message = SimpleNamespace(content=self.reply)
        usage = SimpleNamespace(prompt_tokens=7, completion_tokens=3)
        choice = SimpleNamespace(message=message, finish_reason="stop")
        return SimpleNamespace(choices=[choice], usage=usage)


def test_qwen_sender_asks_for_strict_json_with_thinking_off() -> None:
    client = FakeOpenAI()
    send = qwen_sender(config(), client=client)

    answer = send([{"role": "user", "content": "x"}], "pick", {"type": "object"})

    assert answer == Answer(
        text='{"column": "a"}', input_tokens=7, output_tokens=3, finish_reason="stop"
    )
    assert client.request["model"] == "qwen-test"
    assert client.request["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "pick", "strict": True, "schema": {"type": "object"}},
    }
    assert client.request["extra_body"] == {"enable_thinking": False}
    assert client.request["temperature"] == 0
    assert "max_tokens" not in client.request


def test_qwen_errors_become_one_line_without_the_key() -> None:
    request = httpx.Request("POST", "https://example.test/v1")
    response = httpx.Response(401, request=request)
    rejected = openai.AuthenticationError(f"Incorrect API key: {KEY}", response=response, body=None)
    down = openai.APIConnectionError(message=f"cannot reach host for {KEY}", request=request)

    for error in (rejected, down):
        send = qwen_sender(config(), client=FakeOpenAI(error=error))
        with pytest.raises(LLMError) as raised:
            send([{"role": "user", "content": "x"}], "pick", {"type": "object"})
        assert KEY not in str(raised.value)
        assert "\n" not in str(raised.value)

    with pytest.raises(LLMError, match="check DASHSCOPE_API_KEY"):
        qwen_sender(config(), client=FakeOpenAI(error=rejected))([], "pick", {})


def test_usage_may_be_missing() -> None:
    client = FakeOpenAI()
    original = client.create

    def no_usage(**request: object) -> SimpleNamespace:
        reply = original(**request)
        reply.usage = None
        return reply

    client.chat.completions.create = no_usage

    answer = qwen_sender(config(), client=client)([], "pick", {})

    assert (answer.input_tokens, answer.output_tokens) == (None, None)
