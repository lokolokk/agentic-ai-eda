# Todo: milestone 3, LLM brain

One task ≈ one commit. Each task: write the test first, make it pass, run `/verify`, commit. Plan: [plan.md](plan.md). Approved test changes: `test_stub_agents`, `test_graph`, `test_report`, `test_profile`, `test_cli`, `test_schemas`, expected values only.

## Phase 1: the LLM call

### T1: Config and dependencies (XS)

- [x] `openai` moves to runtime dependencies (D1); `uv lock`, `uv sync` work
- [x] `config.py` reads key, base URL, model and optional prices from env; a missing key raises `ConfigError` naming `DASHSCOPE_API_KEY`, never its value
- [x] `live` marker registered; default `pytest` skips it
- Files: `pyproject.toml`, `uv.lock`, `src/eda_agent/config.py`, `tests/test_config.py`

### T2: Schemas (S)

- [x] `Flag`, `Issue` (8 kinds, HIGH/MEDIUM/LOW), `DismissedIssue`, `Operation` (8 ops, flat params, `merge_categories` as `{from, to}` pairs, `drop_rows_where` as column + operator + value), `CleaningPlan`, `Decision`
- [x] `is_lossless(operation)`: true only for `trim_whitespace`, and for `parse_type` when told every value converts
- [x] A test walks the reply JSON schemas: no `anyOf`, `oneOf`, `uniqueItems`, `patternProperties`, or dict fields
- Note: `cap_outliers` takes a method (`iqr` or `percentile_1_99`); code computes the limits, not the LLM
- Files: `src/eda_agent/schemas.py`, `tests/test_schemas.py`, `tests/test_reply_schemas.py`

### T3: `llm.py` (M)

- [x] `ask()` sends strict `json_schema` with thinking off, validates with Pydantic, runs `check`, makes 3 tries in all (2 retries with the error message), then raises `LLMError`
- [x] Each call appends one line to `llm_log.jsonl`: model, prompt version, tokens, cost (or null), retries. A test checks the key never appears.
- [x] Tests use a fake client: good reply; bad JSON then good (1 retry); failed check ×3 → `LLMError`
- [x] The retry message holds only field path + message from `errors()`, not the echoed reply
- [x] Only bad answers retry (a check signals a broken rule with `ValueError`; any other error in a check is a bug and does not retry). The OpenAI SDK retries a network error itself (up to 3 times, not logged). Client timeout 120 s. Auth errors never show the key.
- Files: `src/eda_agent/llm.py`, `tests/test_llm.py`

### T4: Paid schema probe (XS, paid: ask first)

- [x] `scripts/check_m3_schemas.py` calls `ask()` itself (real `qwen_sender`, real `strict_schema()`) for `InspectorReply` and `PlannerReply` on small realistic data; both are accepted, the replies parse and a log line is written
- [x] On an HTTP 400, print the full original error (key scrubbed) so a rejected keyword is visible
- Result (2026-12-11, `qwen4-max`): both schemas accepted first try, no retries; Inspector 670 in / 505 out tokens, Planner 745 / 288
- Files: `scripts/check_m3_schemas.py`

### Checkpoint A (after T4)

- [x] `/verify` passes; Qwen accepts our schemas; review with you
- [x] Confirm with you: `cap_outliers` takes a method and code computes the limits (changed from LLM-typed limits in T2)
- [x] Decide with you: the Qwen `temperature` (not set yet; matters for repeatable runs and the eval)
- [x] Decide with you: constant-column and inf/nan flags have no issue kind or operation (profile facts only, or change the lists)
- Decided 2026-12-12: `cap_outliers` keeps its method; temperature 0, logged; constant-column and inf/nan are profile facts only (no code flag, no new kind or operation)

## Phase 2: the agents

### T5: Richer profile (M)

- [x] Per column: negatives, zeros, leading/trailing-space count, inf/nan count, std, top 5 values, value shapes, text length min/max, blank count, constant flag, all-unique flag
- [x] Sample: `Description` 962 values with extra spaces, `UnitPrice` 12 zeros, `Quantity` 72 negatives, `InvoiceNo` shape `A999999` × 70
- [x] `test_profile` expected values updated (approved)
- Note: CSV ingest turns empty cells (quoted or not) into missing, so a true empty string never reaches the profile. `blanks` counts empty or whitespace-only text; `blank_to_missing` therefore acts on whitespace-only values. Text columns list every value when they have 20 or fewer, else the top 5; values cut to 50 characters; no top values for all-unique columns.
- Files: `src/eda_agent/schemas.py`, `src/eda_agent/stages/profile.py`, `tests/test_profile.py`

### T6: Rules (S)

- [x] `flag(profile)` returns flags with ids for: duplicates, missing, negatives, zeros, extra spaces, blank values. Constant columns and inf/nan stay profile facts (checkpoint A).
- [x] On the sample: duplicates 79, `CustomerID` missing 1,205, `Quantity` negatives
- Files: `src/eda_agent/stages/rules.py`, `tests/test_rules.py`

### T7: Inspector agent (M)

- [x] Prompt `prompts/inspector_v1.txt`; profile, flags and question delimited and truncated
- [x] Checks: unknown kind → retry (schema); labels out of order → retry (`check`); after `ask` returns, agent code drops issues with an unknown column and adds back any missing flag
- [x] Tests on fake replies; `test_stub_agents` updated (approved)
- Note: the real agent is `inspect_profile`; the old stub `inspector(profile)` stays until T10 wires the graph (and `test_stub_agents` line goes then). `agents/summary.py` turns the profile into marked, truncated text; `llm.load_prompt` reads `prompts/`; `tests/fakes.py` holds the fake sender.
- Files: `src/eda_agent/agents/inspector.py`, `src/eda_agent/prompts/inspector_v1.txt`, `tests/test_inspector.py`, `tests/test_stub_agents.py`

### T8: Planner agent (M)

- [x] Prompt `prompts/planner_v1.txt`; at most one operation per issue, or none with a reason; one (off) for each dismissed issue
- [x] Clean every Inspector sentence (explanations, reasons, meanings) with `summary.clean()` before it goes into the Planner prompt, and match columns through `summary.shown_names` as the Inspector does
- [x] Checks → retry: each issue and dismissed flag appears once across operations + skipped; column missing or wrong type for the operation; `value` casts to the column type; `merge_categories` old values exist in the column's top values
- [x] Lossless or destructive is set by code, never by the LLM
- Note: the real function is `plan_operations(profile, flags, inspected, question, ...)`; the old stub `planner(issues)` stays until T10. `CleaningPlan` gained `skipped`. Operations carry the file's real column names and values (Qwen's shown forms are mapped back).
- Files: `src/eda_agent/agents/planner.py`, `src/eda_agent/prompts/planner_v1.txt`, `tests/test_planner.py`

### T9: Impact counts (S)

- [x] `measure()` counts rows or cells each operation would touch, with bound parameters; changes nothing
- [x] Whitespace means the same everywhere: `\s`, trimmed with `regexp_replace(col, '^\s+|\s+$', '', 'g')`, never `trim()` (which strips spaces only). M4's trim uses it too.
- [x] `all_convert` = round trip: every non-null value cast to the target type and back equals the original (so `"007"` → 7 → `"7"` is not lossless; a double `2.5` → integer is not; BIGINT → text is)
- [x] Bind comparison values as numbers, not cast to the column type, so `Quantity < 0.5` works on a BIGINT column
- [x] Sample: drop duplicates 79 rows, `UnitPrice = 0` 12 rows, trim `Description` 962 cells
- Note: `measure()` also says if an operation is lossless (`Impact.lossless`, from `is_lossless` and the round trip) and shows a detail line (cap limits, fill value). `cap_limits` is reused by milestone 4. For milestone 4: trim skips whitespace-only cells (they are `blank_to_missing`'s), a whole-number fill value is `round()`ed as `measure` shows, and merge mappings apply all at once (chains are refused in the Planner).
- Files: `src/eda_agent/stages/impact.py`, `tests/test_impact.py`

### Checkpoint B (after T9)

- [x] `/verify` passes; each agent works on saved fake replies; review with you (you reviewed 2026-12-13, with the T15 review)

## Phase 3: approval, CLI, report

### T10: Graph and approve node (M)

- [x] New nodes `rules`, `inspector`, `planner`, `measure`, `approve`; `approve` only calls `interrupt()` with all pending operations
- [x] `InMemorySaver` with the schemas allow-list; no msgpack warning; `thread_id` per run
- [x] `Config` and the sender are never in graph state (the checkpointer would store the key); nodes get them by closure
- [x] `test_graph` updated (approved): step order, checkpointer, state keys, files
- Done together with a minimal CLI (`--yes` required, `EDA_AGENT_REPLIES=<folder>` plays saved replies, no-terminal error) because `test_cli` and `/verify` step 3 need the new graph to run. T11 adds prompts and `--question`.
- Added: `approval.py` (what runs alone, what waits, what `--yes` does), `replay.py` (saved-reply sender), `Decision.source`, `Pending`, hand-written replies in `tests/replies/{tiny,sample}`. `/verify` step 3 now runs on those replies.
- Files: `src/eda_agent/graph.py`, `tests/test_graph.py`

### T11: CLI (M)

- [x] `--question`, `--yes`; y/n/note per destructive operation; restore prompt for dismissed issues; `--yes` restores nothing
- [x] No terminal and no `--yes` → `Error: no one to approve operations; add --yes`, before any LLM call, no run folder left (also for `< NUL`, which `isatty()` calls a terminal on Windows: `_has_terminal` checks the console mode too)
- [x] `LLMError` and `ConfigError` → one line, exit 1
- [x] `test_cli` updated (approved): `--yes`, saved replies, new files
- [x] A real terminal check with `sys.stdin.isatty()` and its own error type (today the error fires whenever `--yes` is missing). Test with `isatty` patched; check PowerShell and Git Bash (mintty may report no terminal). Done: `isatty` + console-mode check, `NoTerminalError`, PowerShell reaches the prompt. PowerShell and Git Bash both show the prompts (you checked by hand, 2026-12-13)
- [x] Ctrl+C at a prompt prints one line, not a traceback, and keeps the files already written (tested with a faked `input`; you pressed Ctrl+C at a real PowerShell prompt on 2026-12-13: one line, no traceback)
- [x] Answers: `y`, `yes`, `n` or `no` (any case), then an optional note; anything else (`maybe`, `nope`, empty) asks again. Typed answers get `source="you"`; `check_answers` refuses `source="auto"` from outside the graph
- [x] `--question` is passed through to `run_pipeline`
- Note: `parse_answer` (in `approval.py`) reads `y`/`yes`/`n`/`no` (any case) then the note; `yes` is not "y" + note "es". Empty Enter, `maybe`, `nope` ask again: never a default yes. `NoTerminalError`, `describe`, `prompt_line` and `ask_each` live in `cli.py`. Ctrl+C, Ctrl+Z or closed input at a prompt: "Stopped. Files written so far are kept in <run folder>", exit 130. `_has_terminal()` also checks the Windows console mode, because `isatty()` is True for `< NUL`. Prompts checked by hand in PowerShell and Git Bash.
- Files: `src/eda_agent/cli.py`, `src/eda_agent/approval.py`, `tests/test_cli.py`, `tests/test_approval.py`

### T12: Report and `plan.json` (S)

- [x] Report shows the question ("answer comes after cleaning"), issues with labels, dismissed issues with reasons, operations with size, decisions and notes
- [x] `plan.json` holds operations, decisions and notes
- [x] `test_report` updated (approved): "Not built yet" × 2
- Note: `report()` takes `question`, `inspected`, `plan`, `impacts`, `decisions`; `write_plan()` saves `plan.json` (`SavedPlan`: question + operations, each with its impact and decision with note). Both run in the `report` node: no new node or state key. Empty Issues / Plan sections say "No issues found." / "No operations proposed.", so "Not built yet" is down to 2 (Charts, Insights). The report lists the Planner's `skipped` reasons under "No fix proposed". `describe()` and `describe_impact()` moved to `approval.py` so the CLI and the report share them. Approved test edits: `test_report` (count 4 → 2), `test_graph` and `test_cli` (file list gains `plan.json`).
- Files: `src/eda_agent/stages/report.py`, `src/eda_agent/templates/report.html.j2`, `tests/test_report.py`

### Checkpoint C (after T12)

- [x] `/verify` passes; one real paid run on the sample (ask first) works end to end; review with you
- Result (2026-12-13, `qwen4-max`, `--yes --question "which countries buy the most?"`): exit 0, no retries, temperature 0 accepted. Inspector 2,117 in / 450 out tokens, Planner 2,525 / 332. Cost is null (no prices set). Run wrote `data.parquet`, `llm_log.jsonl`, `plan.json`, `profile.json`, `report.html`. Report reviewed and approved by you.

## Phase 4: ship

### T13: Saved replies (S, paid: ask first)

- [x] A `live` test records Qwen's replies for `tiny.csv` and the sample into `tests/replies/`; default tests replay them
- [x] Store a fingerprint with each recorded reply (prompt name + hash of the user message); a mismatch fails with "saved reply is stale: the prompt or data changed since recording" instead of replaying it
- Note: recorded into `tests/replies/recorded/{tiny,sample}`, not over the hand-written `tiny` and `sample` folders: real Qwen proposed different operations (no zero-price drop, no restore of F4), so the prompt, restore and note tests keep their hand-written replies. Fingerprint = sha256 of everything Qwen sees (system prompt, data, retry messages, reply schema; line endings normalised), a stronger form of "prompt name + hash of the user message": a prompt edit without a version bump is caught too. Stored next to each reply as `<agent>.<n>.sha256`; hand-written replies have none and always play. Recorded with `question=None`, so replay tests run without `--question`. Recorded 2026-12-13, `qwen4-max`, 4 calls, no retries. Re-record: `uv run --env-file .env pytest -m live tests/test_live.py`. `/verify` step 3 stays on the hand-written sample (moving it is T14's D3). That fingerprints match on CI (Linux) is only proven at T15: the summary prints raw `mean` and `std`, so if CI says "stale", check float formatting there first.
- Files: `tests/test_live.py`, `tests/replies/`, `tests/conftest.py`

### T14: Docs and `/verify` step 3 (S)

- [x] `architecture.md` "Built so far", ADR-0002 (if D1), README usage, `handoff.md`
- [x] Verify step 3 runs the sample with `--yes` on saved replies (D3, you OK'd hand-written: it reaches the lossy-drop and restore prompts and never goes stale; recorded replies are covered by `test_recorded.py`)
- Note: ADR-0002 already had the plain-`openai` change (D1). D3: step 3 stays on the hand-written replies (you OK'd it; recorded ones go stale on a prompt edit). Also updated: `GLOSSARY.md` (saved reply, fingerprint), `prd.md` ("Why the question comes first"), `handoff.md` now hands over to milestone 4.
- Files: `docs/`, `README.md`, `.claude/skills/verify/SKILL.md`

### T15: PR

- [x] `review-2axis` on the branch; fix real findings (no hard violations; 5 small fixes in `52e95c2`; refactor smells and the `llm.py` retry text left as is)
- [ ] PR `m3-llm-brain` → `main` with the `pr` skill; ask before push
- [ ] CI green; you approve and merge (no squash)
