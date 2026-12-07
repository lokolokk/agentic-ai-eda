"""Smoke test: does Qwen honour strict json_schema in our region?

Alibaba's docs contradict each other on Singapore support, so this settles it with two tiny calls:

1. A flat schema in strict mode: the reply must parse and match the schema.
2. A schema using `uniqueItems`, which strict mode should reject with HTTP 400.
   If it is accepted, strict mode may be silently ignored.

Run (reads the key from .env, never prints it):

    uv run --env-file .env python scripts/check_qwen_json_schema.py
"""

import json
import os
import sys

import openai

DEFAULT_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen4-max"

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["drop_duplicates", "impute_median", "trim_whitespace"]},
        "column": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["op", "column", "reason"],
    "additionalProperties": False,
}

UNSUPPORTED_SCHEMA = {
    "type": "object",
    "properties": {"tags": {"type": "array", "items": {"type": "string"}, "uniqueItems": True}},
    "required": ["tags"],
    "additionalProperties": False,
}

MESSAGES = [
    {"role": "system", "content": "You propose one data-cleaning operation. Reply in JSON."},
    {
        "role": "user",
        "content": "Column <col>age</col> is numeric with 12% missing values. Propose one fix.",
    },
]


def ask(client: openai.OpenAI, model: str, name: str, schema: dict):
    return client.chat.completions.create(
        model=model,
        messages=MESSAGES,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": name, "strict": True, "schema": schema},
        },
        extra_body={"enable_thinking": False},
    )


def matches_plan_schema(reply: dict) -> bool:
    allowed = PLAN_SCHEMA["properties"]["op"]["enum"]
    return (
        set(reply) == {"op", "column", "reason"}
        and reply["op"] in allowed
        and all(isinstance(reply[k], str) for k in reply)
    )


def main() -> int:
    if not os.environ.get("DASHSCOPE_API_KEY"):
        print("DASHSCOPE_API_KEY is not set. Copy .env.example to .env and fill it in.")
        return 2

    base_url = os.environ.get("QWEN_BASE_URL") or DEFAULT_BASE_URL
    model = os.environ.get("QWEN_MODEL") or DEFAULT_MODEL
    client = openai.OpenAI(api_key=os.environ["DASHSCOPE_API_KEY"], base_url=base_url)
    print(f"base_url={base_url}\nmodel={model}\n")

    print("1) strict json_schema, flat schema")
    try:
        response = ask(client, model, "cleaning_op", PLAN_SCHEMA)
    except openai.AuthenticationError:
        print("   FAIL: 401. Check the key, and that QWEN_BASE_URL is the URL issued with it.")
        return 1
    except openai.APIStatusError as err:
        print(f"   FAIL: HTTP {err.status_code}: {err.message}")
        return 1

    content = response.choices[0].message.content or ""
    try:
        reply = json.loads(content)
    except json.JSONDecodeError:
        print(f"   FAIL: reply is not JSON: {content[:200]!r}")
        return 1
    ok = matches_plan_schema(reply)
    print(f"   {'PASS' if ok else 'FAIL'}: reply={reply}")
    print(f"   tokens: {response.usage.prompt_tokens} in / {response.usage.completion_tokens} out")

    print("\n2) unsupported keyword (uniqueItems) should be rejected")
    try:
        ask(client, model, "tags", UNSUPPORTED_SCHEMA)
        print("   WARN: accepted. Strict mode may be ignored for unsupported keywords.")
    except openai.BadRequestError as err:
        print(f"   PASS: rejected with HTTP 400 ({err.message[:120]})")
    except openai.APIStatusError as err:
        print(f"   WARN: unexpected HTTP {err.status_code}: {err.message[:120]}")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
