# Agentic EDA

**An AI agent that turns a messy CSV into clean data, charts and a report. The AI suggests, you approve the risky fixes, and code checks the numbers.**

Python · LangGraph · Qwen · DuckDB · Streamlit

https://github.com/user-attachments/assets/3fc6d25e-8dbc-457c-9ff5-a9f1e379a64f

### Why it matters

I asked a messy weather file one question: *which weather is the windiest?*

| | Answer |
|---|---|
| Before cleaning, with only the spelling fixed | Rain ❌ |
| After the agent's cleaning | **Snow** ✅ |

Two impossible wind speeds on snowy days were enough to hide the right answer. I planted the mistakes in this file myself, so I know the true answer.

### How it works

![How it works](docs/diagrams/how-it-works.png)

*This follows one fix. The real run made eight.*

### What makes it trustworthy

| Technique | In the weather example | Why I built it this way |
|---|---|---|
| **Human-in-the-loop approval** | The run pauses. The 20 wind speeds stay as they are until you click Yes. | [ADR-0004](docs/adr/0004-approval-node-only-interrupts.md) |
| **Whitelisted operations** | The AI picks "empty these cells" from a list of 9 fixes. It can't write its own code to change your data. | [ADR-0003](docs/adr/0003-flat-cleaning-plan-schema.md) |
| **Cell-level verification** | After the fix, code compares every cell. If anything outside the wind column had changed, the fix would be undone. | [ADR-0005](docs/adr/0005-verify-each-operation-by-re-profiling.md) |
| **Claim checking** | The AI writes "4.31". Code calculates it again, and a wrong number removes the sentence. | [ADR-0007](docs/adr/0007-insights-as-checked-claims.md) |
| **Summaries only** | The AI sees counts and totals, never your rows. | [ADR-0009](docs/adr/0009-llm-sees-summaries-only.md) |

### Built with

| Tool | What it does here |
|---|---|
| **LangGraph** | Runs the steps in order and pauses for approval |
| **Qwen API** | Suggests fixes, picks charts and writes findings |
| **Pydantic** | Checks the format of every AI reply before it is used |
| **DuckDB** | Cleans the data and calculates the numbers |
| **Plotly** and **Streamlit** | Draw the charts and run the app |
| **pytest** | Tests the AI steps with saved replies, so they cost nothing |

### Does it work?

I planted mistakes in clean public tables, kept the answer key, and compared my agent with simple cleaning rules that use no AI (12 test tables):

| | Simple rules | My agent |
|---|---|---|
| Planted mistakes found | **77.1%** | 76.3% |
| Good cells damaged | 3.24% | **0.06%** |

**It finds about as many mistakes and damages about 50 times fewer good cells.** For example, a wind speed of `7.0` was saved as `-7.0`. The rules changed it to `-0.5`, a made-up number. The agent emptied it.

**Limits:** it misses most extreme numbers, and only the cleaning was scored, not the charts or answers.

*Tested with DeepSeek; the app uses Qwen.* Full results: [improvement run](eval/results/improvement-run.md)

### Run it

Free, no API key (replays saved AI answers):

```bash
uv sync
EDA_AGENT_REPLIES=tests/replies/recorded/sample_chat uv run streamlit run app/main.py
```

Windows, your own data and all options: [how to run it](docs/run.md)

### Learn more

- [Architecture](docs/architecture.md): every step, module and data flow
- [Design decisions](docs/adr/): 20 short pages, one per choice
- [Evaluation](eval/results/): how the scores were measured, and every number

*Data: Seattle weather from NOAA (public domain). Shop sales sample from Chen, D. (2015), Online Retail, UCI Machine Learning Repository, CC BY 4.0.*
