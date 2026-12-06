"""Smoke test: the package and its modules import."""

import importlib

import pytest

MODULES = [
    "eda_agent",
    "eda_agent.agents.triage",
    "eda_agent.agents.planner",
    "eda_agent.agents.chart",
    "eda_agent.agents.insight",
    "eda_agent.stages.ingest",
    "eda_agent.stages.profile",
    "eda_agent.stages.clean",
    "eda_agent.stages.verify",
    "eda_agent.stages.report",
]


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name: str) -> None:
    importlib.import_module(name)
