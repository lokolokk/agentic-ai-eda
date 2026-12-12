"""Stub agents: right inputs and outputs, no work yet and no LLM call."""

from eda_agent.agents.chart import chart
from eda_agent.agents.insight import insight
from eda_agent.agents.inspector import inspector
from eda_agent.agents.planner import planner
from eda_agent.schemas import CleaningPlan, Profile

PROFILE = Profile(rows=1, duplicate_rows=0, columns=[])


def test_stub_agents_return_empty_answers() -> None:
    assert inspector(PROFILE) == []
    assert planner([]) == CleaningPlan()
    assert chart(PROFILE) == []
    assert insight(PROFILE) == []
