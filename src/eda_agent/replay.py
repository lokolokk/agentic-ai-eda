"""Replay: answer from saved reply files instead of calling Qwen. Free, needs no key.

Files are `<agent>.<n>.json` (n counts from 1) holding the reply text. A missing file is a loud
error, never a fall back to real Qwen. Hand-written replies stand in until milestone 3's last
task records real ones.
"""

from pathlib import Path

from eda_agent.llm import Answer, LLMError, Sender


def replay_sender(folder: Path) -> Sender:
    used: dict[str, int] = {}

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        used[name] = used.get(name, 0) + 1
        path = folder / f"{name}.{used[name]}.json"
        if not path.is_file():
            raise LLMError(f"no saved reply {used[name]} for {name} in {folder}; record one")
        return Answer(
            text=path.read_text(encoding="utf-8"),
            input_tokens=None,
            output_tokens=None,
            finish_reason="stop",
        )

    return send
