"""Config: settings come from env vars; the key is never shown."""

import pytest

from eda_agent.config import ConfigError, load_config

ENV = {
    "DASHSCOPE_API_KEY": "sk-test-not-real",
    "QWEN_BASE_URL": "https://example.test/compatible-mode/v1",
    "QWEN_MODEL": "qwen-test",
}


def set_env(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for name in (*ENV, "QWEN_PRICE_INPUT_PER_M", "QWEN_PRICE_OUTPUT_PER_M"):
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_reads_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, **ENV, QWEN_PRICE_INPUT_PER_M="1.2", QWEN_PRICE_OUTPUT_PER_M="6")

    config = load_config()

    assert config.api_key.get_secret_value() == "sk-test-not-real"
    assert config.base_url == "https://example.test/compatible-mode/v1"
    assert config.model == "qwen-test"
    assert (config.price_input_per_m, config.price_output_per_m) == (1.2, 6.0)


def test_prices_are_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, **ENV)

    config = load_config()

    assert (config.price_input_per_m, config.price_output_per_m) == (None, None)


@pytest.mark.parametrize("missing", list(ENV))
def test_a_missing_setting_names_the_variable(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    set_env(monkeypatch, **{k: v for k, v in ENV.items() if k != missing})

    with pytest.raises(ConfigError, match=missing):
        load_config()


def test_the_key_never_shows_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, **ENV)

    config = load_config()

    assert "sk-test-not-real" not in repr(config)
    assert "sk-test-not-real" not in str(config)
