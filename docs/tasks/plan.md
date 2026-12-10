# Plan: milestone 3, LLM brain

Source: [M3 intent in prd.md](../prd.md#milestone-3-intent-confirmed-2026-12-09), [ADR-0013](../adr/0013-rules-flag-llm-adds-and-soft-dismisses.md). Tasks: [todo.md](todo.md).

## Overview

```
uv run eda-agent samples/online_retail_5k.csv --question "which countries buy the most?"
→ issues (ranked, labelled), dismissed issues, operations with their size
→ y/n/note per destructive operation
→ runs/<time>/plan.json, llm_log.jsonl, report.html   (data not changed: M4)
```

## Decisions

Settled in the interview and grill: see the M3 intent in `prd.md`. Build rules that follow from them:

| # | Rule | Why |
|---|---|---|
| 1 | Code checks run inside `llm.py`'s retry loop. A failed check becomes a retry with the error message, not a crash. | ADR-0003 validate-and-retry |
| 2 | Reply schemas stay flat: no `anyOf`, `oneOf`, `uniqueItems`, `patternProperties` or dict fields. `merge_categories` uses a list of `{from, to}` pairs. A test checks the generated schema. | Qwen strict mode (ADR-0003) |
| 3 | `drop_rows_where` takes column + operator (from a fixed list) + value. Never a free-text condition. Values are bound as query parameters. | No LLM-written code or SQL |
| 4 | Every flag has an id (`F1`…). Each flag ends up as an issue or a dismissed issue; if the LLM drops one, code adds it back as an issue. | ADR-0013 floor |
| 5 | Unknown column or kind in an LLM-added issue: dropped. Labels out of order, >1 operation per issue, or an operation on a missing or wrong-type column: retry. | Grill Q2, Q5, Q12 |
| 6 | One `interrupt()` carries all pending operations. The CLI asks them one at a time. | ADR-0004; the app (M6) reuses it |
| 7 | Checkpointer: `InMemorySaver` with `eda_agent.schemas` on the msgpack allow-list. Each run gets a `thread_id`. | LangGraph 1.2.25 warns, and will block, unlisted Pydantic types (checked 2026-12-10) |
| 8 | Profile values, value shapes and `--question` are truncated and delimited in prompts. | ADR-0009 |
| 9 | `llm_log.jsonl` logs tokens. Cost uses prices from config; with no prices set, cost is `null`. | Prices change; never hardcoded |
| 10 | The no-terminal check runs after input checks and before the first LLM call. A run stopped there leaves no run folder. | Grill Q8; keeps `test_cli` bad-input checks unchanged |
| 11 | `pytest` skips `live` tests by default (`addopts`); the `live` marker is registered. | CI has no key |

## Interfaces

```python
# config.py
def load_config() -> Config            # key, base URL, model, optional prices; missing key → ConfigError naming the variable

# llm.py (the only Qwen caller)
class LLMError(Exception): ...
def ask(prompt: str, data: str, reply: type[T], *, check: Callable[[T], None] | None,
        log_path: Path, client: Client | None = None) -> T
# Client = OpenAI SDK by default; tests pass a client that replays saved replies

# stages/rules.py
def flag(profile: Profile) -> list[Flag]
# stages/impact.py
def measure(parquet_path: Path, plan: CleaningPlan) -> list[Impact]   # counts only, changes nothing

# agents/triage.py, agents/planner.py
def triage(profile, flags, question, log_path) -> TriageResult        # issues + dismissed
def planner(profile, triage, question, log_path) -> CleaningPlan

# graph.py
ingest → profiler → rules → triage → planner → measure → approve (interrupt) → report
def run_pipeline(csv_path, run_dir, *, question=None, decide: Callable[[list[Pending]], list[Decision]]) -> Path

# cli.py
eda-agent <csv> [--question TEXT] [--yes]
```

Report stage also writes `plan.json` (operations, decisions, notes).

## Task order

```
T1 config ─► T2 schemas ─► T3 llm.py ─► T4 paid schema probe
T5 profile ─► T6 rules ─► T7 triage ─► T8 planner ─► T9 impact
T9 ─► T10 graph ─► T11 CLI ─► T12 report ─► T13 saved replies ─► T14 docs ─► T15 PR
```

Riskiest first: the LLM call and Qwen's acceptance of our schemas (T3, T4). Checkpoints after T4, T9 and T12.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Qwen strict mode rejects the generated Pydantic schemas (`$defs`, `title`, Optional fields) | High | Flat-schema test (T2), then one paid probe (T4) before building agents |
| The LLM ignores the rules (bad order, extra operations) | Med | Code checks + retry with the error (rule 1); after 3 tries a one-line error |
| A cell value or column name tries to instruct the LLM | Med | Delimit and truncate (rule 8); code checks every reply; the LLM can't run code |
| Saved replies go stale when a prompt changes | Low | Prompt files are versioned; re-record with `pytest -m live` (paid, your OK) |
| `/verify` step 3 can't prompt from my shell (no terminal) | Med | Step 3 uses `--yes` (see open question D3) |

## Open questions (need your OK)

- **D1. LLM client.** ADR-0002 says LangChain's `ChatOpenAI`. My pick: the plain `openai` SDK, already used by `scripts/check_qwen_json_schema.py`. One less library, and strict `json_schema` is easy to send. ADR-0002 gets updated.
- **D2. Saved replies.** `architecture.md` says VCR cassettes (whole HTTP recordings). My pick: save only Qwen's reply text, one JSON file per call. Nothing to strip (no key, no workspace URL), easy to read. `architecture.md` gets updated.
- **D3. `/verify` step 3.** It says "no key, costs nothing", and that stops being true. My pick: step 3 runs the sample with `--yes` on saved replies (free). A real paid run happens only at checkpoint T12 and before the PR, with your OK each time. Changing the verify skill needs your OK.
- **D4. A 6th test.** `tests/test_schemas.py:40-43` builds `Issue()` with no fields. `Issue` gets required fields, so that line must change. OK?
