"""Settings from env vars. Load them with `uv run --env-file .env ...`; never hardcode them."""

import os

from pydantic import BaseModel, SecretStr

REQUIRED = ("DASHSCOPE_API_KEY", "QWEN_BASE_URL", "QWEN_MODEL")


class ConfigError(Exception):
    """A setting is missing or invalid. The message names it, never its value."""


class Config(BaseModel, frozen=True):
    api_key: SecretStr  # SecretStr keeps the key out of repr, str and logs
    base_url: str
    model: str
    price_input_per_m: float | None = None  # per million tokens; no price → cost is not logged
    price_output_per_m: float | None = None


def load_config() -> Config:
    missing = [name for name in REQUIRED if not os.environ.get(name)]
    if missing:
        raise ConfigError(f"missing setting: {', '.join(missing)} (see .env.example)")
    return Config(
        api_key=os.environ["DASHSCOPE_API_KEY"],
        base_url=os.environ["QWEN_BASE_URL"],
        model=os.environ["QWEN_MODEL"],
        price_input_per_m=_price("QWEN_PRICE_INPUT_PER_M"),
        price_output_per_m=_price("QWEN_PRICE_OUTPUT_PER_M"),
    )


def _price(name: str) -> float | None:
    value = os.environ.get(name)
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        raise ConfigError(f"{name} must be a number") from None
