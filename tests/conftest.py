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


@pytest.fixture
def no_masking(monkeypatch: pytest.MonkeyPatch) -> None:
    """Show Qwen every row, however few. For tests of something else that use toy tables of 1 to 5
    rows; the hiding rule has its own tests in test_mask.py."""
    monkeypatch.setattr("eda_agent.stages.mask.MIN_ROWS", 1)
