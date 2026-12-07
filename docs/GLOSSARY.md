# Agentic EDA

An agentic pipeline that profiles a table, finds data-quality issues and cleans them in a way that is gated, verified and measured.

## Language

### Pipeline

**Run**:
One pass of the pipeline over one input file.
_Avoid_: Job, execution, session

**Run folder**:
The folder that holds one run's outputs.
_Avoid_: Output dir, workspace

**Step**:
Any part of the pipeline, either a stage or an agent.
_Avoid_: Node, task

**Stage**:
A step done by plain code, with no LLM (ingest, profile, clean, verify, report).
_Avoid_: Tool, function

**Agent**:
A step where the LLM decides (triage, planner, chart, insight).
_Avoid_: Bot, assistant

**Stub agent**:
An agent placeholder that returns an empty answer and makes no LLM call.
_Avoid_: Mock agent, fake agent

### Data

**Profile**:
Summary statistics of a table. It is the only view of the data the LLM gets.
_Avoid_: Summary, report, stats
