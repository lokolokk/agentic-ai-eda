"""Shared test setup."""

import pytest

QWEN_SETTINGS = ("DASHSCOPE_API_KEY", "QWEN_BASE_URL", "QWEN_MODEL")


@pytest.fixture(autouse=True)
def no_paid_calls(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Forget the Qwen settings, so a test that forgets to fake Qwen fails instead of billing.

    Tests marked `live` are the only ones allowed to keep them.
    """
    if "live" not in request.keywords:
        for name in (*QWEN_SETTINGS, "EDA_AGENT_REPLIES"):
            monkeypatch.delenv(name, raising=False)
