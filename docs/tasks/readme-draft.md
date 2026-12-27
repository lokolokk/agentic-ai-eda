# README draft (milestone 8)

Built up one section at a time with the user, who approved the whole page on 2026-12-27. The demo video goes right under the line of tool names. The real `README.md` changes when milestone 8 is built, after the plan is approved.

Order of work (user, 2026-12-27): README first, then the demo video (no live demo, decided the same day). Readers: technical people first, but everyone can follow it. A technical term always comes with an example.

## 1. Opening (approved 2026-12-27)

# Agentic EDA

**An AI agent that turns a messy CSV into clean data, charts and a report. The AI suggests, you approve the risky fixes, and code checks the numbers.**

Python · LangGraph · Qwen · DuckDB · Streamlit

### Why it matters

I asked a messy weather file one question: *which weather is the windiest?*

| | Answer |
|---|---|
| Before cleaning, with only the spelling fixed | Rain ❌ |
| After the agent's cleaning | **Snow** ✅ |

Two impossible wind speeds on snowy days were enough to hide the right answer. I planted the mistakes in this file myself, so I know the true answer.

### How it works

![How it works](../diagrams/how-it-works.png)

*This follows one fix. The real run made eight.*

> Numbers behind it (checked 2026-12-27 on `messy_weather.csv`): spelling and spaces fixed, rain 3.96 and snow 3.52; repeats dropped and negative winds emptied, snow 4.31 and rain 4.04. Grouping the raw file as it is puts `"snow "` (with a space, 8 rows, 5.34) on top, so never say "the raw file says rain".

## 2. What makes it trustworthy, and the tools (approved 2026-12-27)

### What makes it trustworthy

| Technique | In the weather example | Why I built it this way |
|---|---|---|
| **Human-in-the-loop approval** | The run pauses. The 20 wind speeds stay as they are until you click Yes. | [ADR-0004](../adr/0004-approval-node-only-interrupts.md) |
| **Whitelisted operations** | The AI picks "empty these cells" from a list of 9 fixes. It can't write its own code to change your data. | [ADR-0003](../adr/0003-flat-cleaning-plan-schema.md) |
| **Cell-level verification** | After the fix, code compares every cell. If anything outside the wind column had changed, the fix would be undone. | [ADR-0005](../adr/0005-verify-each-operation-by-re-profiling.md) |
| **Claim checking** | The AI writes "4.31". Code calculates it again, and a wrong number removes the sentence. | [ADR-0007](../adr/0007-insights-as-checked-claims.md) |
| **Summaries only** | The AI sees counts and totals, never your rows. | [ADR-0009](../adr/0009-llm-sees-summaries-only.md) |

### Built with

| Tool | What it does here |
|---|---|
| **LangGraph** | Runs the steps in order and pauses for approval |
| **Qwen API** | Suggests fixes, picks charts and writes findings |
| **Pydantic** | Checks the format of every AI reply before it is used |
| **DuckDB** | Cleans the data and calculates the numbers |
| **Plotly** and **Streamlit** | Draw the charts and run the app |
| **pytest** | Tests the AI steps with saved replies, so they cost nothing |

> Links above are written for this folder; in `README.md` they start with `docs/`.

## 3. Does it work? (approved 2026-12-27, short version)

### Does it work?

I planted mistakes in clean public tables, kept the answer key, and compared my agent with simple cleaning rules that use no AI (12 test tables):

| | Simple rules | My agent |
|---|---|---|
| Planted mistakes found | **77.1%** | 76.3% |
| Good cells damaged | 3.24% | **0.06%** |

**It finds about as many mistakes and damages about 50 times fewer good cells.** For example, a wind speed of `7.0` was saved as `-7.0`. The rules changed it to `-0.5`, a made-up number. The agent emptied it.

**Limits:** it misses most extreme numbers, and only the cleaning was scored, not the charts or answers.

*Tested with DeepSeek; the app uses Qwen.* Full results: [improvement run](../../eval/results/improvement-run.md)

> For the interview, not the README: testing raised the score from 66.5% to 76.3% (one new fix: empty a single cell). Not shown safer than AI writing its own code. An automatic rule approved the fixes. "Found" means changed or emptied, not restored. Four datasets, three rounds each.

## 4. Run it (approved 2026-12-27, two commands only)

### Run it

Free, no API key (replays saved AI answers):

```bash
uv sync
EDA_AGENT_REPLIES=tests/replies/recorded/sample_chat uv run streamlit run app/main.py
```

Windows, your own data and all options: [how to run it](../run.md)

> To build: `docs/run.md`, with everything the old README says about commands, plus the click-by-click steps for the free replay: use the sample file, leave the question empty (a typed question is not recorded and stops the run), Run, Yes to both fixes, then ask "which countries buy the most?". Tried on 2026-12-27 without a key: it works on Windows (Git Bash) up to that first chat question. Not tried on Mac or Linux.

## 5. Learn more and credits (approved 2026-12-27)

### Learn more

- [Architecture](../architecture.md): every step, module and data flow
- [Design decisions](../adr/): 20 short pages, one per choice
- [Evaluation](../../eval/results/): how the scores were measured, and every number

*Data: Seattle weather from NOAA (public domain). Shop sales sample from Chen, D. (2015), Online Retail, UCI Machine Learning Repository, CC BY 4.0.*
