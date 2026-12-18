"""The only place that calls Qwen. Validates each reply, retries with the error, logs every call.

Config and the sender are passed in, never kept in graph state: state is checkpointed, and the
key must not be stored with it.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Protocol

import openai
from pydantic import BaseModel, ValidationError

from eda_agent.config import Config
from eda_agent.schemas import strict_schema

ATTEMPTS = 3
TIMEOUT_SECONDS = 120  # the SDK default is 600 s per try
TEMPERATURE = 0  # most repeatable answers; logged with every call


class LLMError(Exception):
    """Qwen could not give a valid answer. The message is one line and never holds the key."""


MAX_CALLS = 8  # Qwen calls one chat message may make (retries count)
TOO_MANY = "This took too many steps. Try a simpler question."


class TooManySteps(LLMError):
    """One chat message needed more than MAX_CALLS Qwen calls."""


@dataclass(frozen=True)
class Prompt:
    name: str  # file stem with its version, e.g. "inspector_v1"
    text: str

    @property
    def agent(self) -> str:
        return self.name.rsplit("_v", 1)[0]


@dataclass(frozen=True)
class Answer:
    text: str | None
    input_tokens: int | None
    output_tokens: int | None
    finish_reason: str | None


def load_prompt(name: str) -> Prompt:
    """Read a versioned prompt file from `prompts/`, e.g. "inspector_v1"."""
    text = resources.files("eda_agent").joinpath("prompts", f"{name}.txt").read_text("utf-8")
    return Prompt(name=name, text=text.strip())


class Sender(Protocol):
    def __call__(self, messages: list[dict], name: str, schema: dict) -> Answer: ...


class CallLimit:
    """A sender that counts its calls and refuses the one past the limit, before it is made.

    `reset()` starts a new chat message. The limit is read at each call, so it can be changed.
    """

    def __init__(self, inner: Sender, limit: int | None = None) -> None:
        self.inner = inner
        self.limit = limit
        self.calls = 0

    def reset(self) -> None:
        self.calls = 0

    def __call__(self, messages: list[dict], name: str, schema: dict) -> Answer:
        if self.calls >= (self.limit if self.limit is not None else MAX_CALLS):
            raise TooManySteps(TOO_MANY)
        self.calls += 1
        return self.inner(messages, name, schema)


def ask[T: BaseModel](
    prompt: Prompt,
    data: str,
    reply: type[T],
    *,
    config: Config,
    log_path: Path,
    check: Callable[[T], None] | None = None,
    send: Sender | None = None,
) -> T:
    """Ask Qwen for a `reply`. Bad answers are retried with a short error; others propagate."""
    send = send or qwen_sender(config)
    schema = strict_schema(reply)
    messages = [
        {"role": "system", "content": prompt.text},
        {"role": "user", "content": data},
    ]
    tokens_in: int | None = 0
    tokens_out: int | None = 0
    attempt = 0
    ok = False
    try:
        for attempt in range(ATTEMPTS):  # noqa: B007 - attempt is logged in finally
            answer = send(messages, prompt.agent, schema)
            tokens_in = _add(tokens_in, answer.input_tokens)
            tokens_out = _add(tokens_out, answer.output_tokens)
            problem, result = _read(answer, reply, check)
            if result is not None:
                ok = True
                return result
            messages = [
                *messages,
                {"role": "assistant", "content": answer.text or ""},
                {"role": "user", "content": f"{problem}\nReply again with the full JSON."},
            ]
        raise LLMError(f"Qwen gave no valid answer after {ATTEMPTS} tries ({prompt.agent})")
    finally:
        _log(log_path, prompt, config, tokens_in, tokens_out, attempt, ok)


def _read[T: BaseModel](
    answer: Answer, reply: type[T], check: Callable[[T], None] | None
) -> tuple[str, T | None]:
    """Return (problem, None) for a bad answer, ("", result) for a good one."""
    if answer.finish_reason == "length":
        return "Your reply was cut off. Keep each explanation to one short line.", None
    if not answer.text:
        return "Your reply was empty.", None
    try:
        result = reply.model_validate_json(answer.text)
        if check:
            check(result)
    except ValidationError as error:
        return _describe(error), None
    except ValueError as error:  # raised by `check`: a rule the reply broke
        return f"Your reply broke a rule: {error}", None
    return "", result


def _describe(error: ValidationError) -> str:
    """Field path and message only: no echoed input, no docs links."""
    lines = []
    for item in error.errors(include_url=False, include_input=False):
        path = ".".join(str(part) for part in item["loc"]) or "reply"
        message = item["msg"].removeprefix("Value error, ")
        lines.append(f"- {path}: {message}")
    return "Your reply was invalid:\n" + "\n".join(lines)


def _add(total: int | None, more: int | None) -> int | None:
    return None if total is None or more is None else total + more


def _log(
    path: Path,
    prompt: Prompt,
    config: Config,
    tokens_in: int | None,
    tokens_out: int | None,
    attempt: int,
    ok: bool,
) -> None:
    cost = None
    if None not in (tokens_in, tokens_out, config.price_input_per_m, config.price_output_per_m):
        cost = round(
            (tokens_in * config.price_input_per_m + tokens_out * config.price_output_per_m) / 1e6,
            8,
        )
    line = {
        "prompt": prompt.name,
        "model": config.model,
        "temperature": TEMPERATURE,
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "cost": cost,
        "retries": attempt,
        "ok": ok,
    }
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(line) + "\n")


def qwen_sender(config: Config, client: openai.OpenAI | None = None) -> Sender:
    """Chat Completions with strict json_schema and thinking off (ADR-0002, ADR-0003)."""
    key = config.api_key.get_secret_value()
    client = client or openai.OpenAI(
        api_key=key, base_url=config.base_url, max_retries=3, timeout=TIMEOUT_SECONDS
    )

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        try:
            response = client.chat.completions.create(
                model=config.model,
                messages=messages,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": name, "strict": True, "schema": schema},
                },
                temperature=TEMPERATURE,
                extra_body={"enable_thinking": False},
            )
        except openai.AuthenticationError:
            raise LLMError(
                "Qwen rejected the key; check DASHSCOPE_API_KEY and the region URL"
            ) from None
        except openai.OpenAIError as error:
            detail = " ".join(str(error).replace(key, "***").split())[:200]
            raise LLMError(f"Qwen call failed: {type(error).__name__}: {detail}") from None
        choice = response.choices[0]
        usage = response.usage
        return Answer(
            text=choice.message.content,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
            finish_reason=choice.finish_reason,
        )

    return send
