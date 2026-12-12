"""Smoke test: the package and its modules import."""

import importlib
from importlib.metadata import version

import pytest

MODULES = [
    "eda_agent",
    "eda_agent.agents.inspector",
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


@pytest.mark.parametrize("name", ["langgraph", "duckdb", "pydantic", "jinja2"])
def test_runtime_dependency_imports(name: str) -> None:
    importlib.import_module(name)


def test_langgraph_version_is_pinned() -> None:
    assert version("langgraph") == "1.2.25"
