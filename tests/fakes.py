"""Test helpers: a fake Qwen sender and a config that holds no real key."""

from eda_agent.config import Config
from eda_agent.llm import Answer

KEY = "sk-test-not-real-1234"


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
