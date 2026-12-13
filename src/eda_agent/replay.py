"""Replay: answer from saved reply files instead of calling Qwen. Free, needs no key.

Files are `<agent>.<n>.json` (n counts from 1) holding the reply text. A missing file is a loud
error, never a fall back to real Qwen. Two kinds of folder exist:

- hand-written replies (`tests/replies/tiny`, `sample`): made up for odd cases, no fingerprint,
  always play;
- recorded replies (`tests/replies/recorded/`): real Qwen replies saved by `recording_sender`,
  each with `<agent>.<n>.sha256`, a fingerprint of what Qwen was sent. If the prompt, the data or
  the reply schema changes, the saved reply no longer answers the new question, so replay fails
  with "stale" instead of playing it.
"""

import hashlib
import json
from pathlib import Path

from eda_agent.llm import Answer, LLMError, Sender


def fingerprint(messages: list[dict], schema: dict) -> str:
    """Hash of everything Qwen sees: prompt, data, retry messages, reply schema."""
    same = [{**m, "content": str(m["content"]).replace("\r\n", "\n")} for m in messages]
    text = json.dumps({"messages": same, "schema": schema}, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def replay_sender(folder: Path) -> Sender:
    used: dict[str, int] = {}

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        used[name] = used.get(name, 0) + 1
        path = folder / f"{name}.{used[name]}.json"
        if not path.is_file():
            raise LLMError(f"no saved reply {used[name]} for {name} in {folder}; record one")
        saved = path.with_suffix(".sha256")
        if saved.is_file() and saved.read_text(encoding="utf-8").strip() != fingerprint(
            messages, schema
        ):
            raise LLMError(
                f"saved reply is stale: the prompt or data changed since recording "
                f"({path.name} in {folder}); re-record with pytest -m live"
            )
        return Answer(
            text=path.read_text(encoding="utf-8"),
            input_tokens=None,
            output_tokens=None,
            finish_reason="stop",
        )

    return send


def recording_sender(inner: Sender, folder: Path) -> Sender:
    """Pass every call to `inner`, and save each reply with its fingerprint for `replay_sender`."""
    used: dict[str, int] = {}
    folder.mkdir(parents=True, exist_ok=True)

    def send(messages: list[dict], name: str, schema: dict) -> Answer:
        answer = inner(messages, name, schema)
        used[name] = used.get(name, 0) + 1
        path = folder / f"{name}.{used[name]}.json"
        path.write_text(answer.text or "", encoding="utf-8")
        path.with_suffix(".sha256").write_text(fingerprint(messages, schema), encoding="utf-8")
        return answer

    return send
