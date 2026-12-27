# How to run it

Needs [uv](https://docs.astral.sh/uv/). Run every command from the project folder.

```
uv sync
```

For your own data you also need a Qwen API key: copy `.env.example` to `.env` and fill it in. Without a key you can replay saved AI answers, free.

## Free replay in the app (no key)

Saved answers from a real past run on the sample shop file.

Windows (PowerShell):

```
$env:EDA_AGENT_REPLIES = "tests/replies/recorded/sample_chat"; uv run streamlit run app/main.py
```

Mac, Linux or Git Bash:

```
EDA_AGENT_REPLIES=tests/replies/recorded/sample_chat uv run streamlit run app/main.py
```

Tried on Windows. Not yet tried on Mac or Linux.

Then follow these steps exactly. Only they are saved: anything else stops with "saved reply is stale".

1. Click **Use the sample file**.
2. Leave the question box empty and click **Run**.
3. Answer **Yes** to both fixes, then **Send answers**.
4. In the chat, send these three messages in this order, one at a time:
   - `which countries buy the most?`
   - `which customers bought on more than one invoice?`
   - `which customers will leave?`
5. The last one cleans again and shows two cards. Answer **Yes** on "Apply this fix?" (drop rows with no CustomerID) and **No** on "Keep this fix?" (CustomerID to text), then **Send answers**.

Afterwards, in PowerShell: `Remove-Item Env:EDA_AGENT_REPLIES`.

## The app with your own data

```
uv run --env-file .env streamlit run app/main.py
```

This calls Qwen, so every run costs money (about 5 or 6 calls on the sample). The app reads the settings only if you pass `--env-file`.

A one-page app:

- Upload a CSV (or use the sample) and see its size and first rows.
- Watch eight numbered steps as the agent runs.
- Answer one card for each risky fix. Fixes that lose no data are listed beside them.
- Read the answer with its three numbers, the trail, the charts with their claims and what cleaning changed (the changed cells with what they were).
- The column on the right holds the follow-up chat (Chart, SQL, Re-clean, "Add to report"), a "Chat width" slider and the downloads of `cleaned.csv` and `report.html`. A re-clean asks about each changed fix before it redoes anything.

The page says which mode it is in under the steps.

## The terminal

```
uv run --env-file .env eda-agent samples/online_retail_5k.csv --question "which products sell the most?"
```

It asks y/n/note for each fix that needs approval:

```
drop 79 duplicate rows   -> 79 rows (1.58%)   y/n/note:
```

| Option | What it does |
|---|---|
| `--question "..."` | Optional. Changes which issues and fixes come first, and gets an answer at the top of the report |
| `--yes` | Approves every proposed fix and restores nothing, so it works without a terminal. Without a terminal and without `--yes` it stops before any Qwen call |
| `--chat` | Asks what you want to find out first, and after the report keeps asking `Ask a follow-up:`. Type `quit` to end |

Ctrl+C stops with one line and keeps the files already written.

After your answers it cleans a copy of the data and prints where it went:

```
Cleaned: runs/2026-12-16_113316/cleaned.csv (4,909 rows, 4 applied, 0 undone)
Answer: By units sold (sum of Quantity), WORLD WAR 2 GLIDERS ASSTD DESIGNS is the best-selling product with 2976 units.
Report: runs/2026-12-16_113316/report.html (5 findings, 5 charts, 0 dropped)
```

### The chat

A router picks one tool per message:

| Tool | Example | What happens |
|---|---|---|
| Chart | "units per day in the UK" | Prints the checked claims (`✓ ...`) and a `Chart:` path under `followups/<n>/` |
| SQL | "how many customers bought twice?" | Qwen writes one read-only query that returns row numbers. Code runs it, counts the rows and checks the claim. Any other result is shown to you only, with the first rows on screen and all of them in `followups/<n>/result.csv` (a text cell that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet does not run it) |
| Re-clean | "drop the rows with no customer" | Qwen plans the cleaning again. You see only what changes and answer one `Redo? [y/n]` (only `y` or `yes` is a yes, even with `--yes`). A `y` cleans the input again into `attempt_<n>/` with its own report, and the chat reads that from then on |
| Can't do | | One line saying why. The message is saved in `cant_do.jsonl` |

`add` puts the answer on screen into the report the chat reads, as a plain Follow-ups section (`followups.json` lists them). One message costs at most 8 Qwen calls.

A SQL question looks like this (saved replies, `--yes`):

```
Ask a follow-up: how many customers bought twice?
✓ 33 customers bought on two or more invoices.
33 rows (first 10), all in runs/2026-12-20_003752/followups/1/result.csv
InvoiceNo | StockCode | Description | ...
Ask a follow-up: add
Added to the report: runs/2026-12-20_003752/report.html (1 follow-up)
```

### Saved replies in the terminal

Set `EDA_AGENT_REPLIES=tests/replies/sample` and add `--yes` (free, no key). For a chat, use `tests/replies/chat_sql` (a SQL answer), `chat_sample` (a chart) or `chat_reclean`.

These hand-written folders are for tests: their numbers are made up and one claim is wrong on purpose.

## What you get

The input must be a UTF-8 CSV with a header row. Each run makes a new folder under `runs/`:

- `data.parquet`: your input, never changed.
- `cleaned.csv` and `cleaned.parquet`: the cleaned data.
- `cleaning_log.json`: each fix, what the prompt said (planned) and what it did (actual).
- `insights.json`: every table behind the charts, and every claim, kept or dropped with what code found.
- `plan.json`, `profile.json`, `profile_clean.json`, `llm_log.jsonl`, `report.html`.

In `cleaned.csv` the values are the same but the text may be written differently: in the sample, a `UnitPrice` of `18` comes out as `18.0`.

### Reading the report

- It opens with the answer, then a five-line trail (AI decided, You decided, Code checked), then the charts with each chart's checked claims right under it, the data and cleaning details, and the dropped claims that belong to no chart. The charts load Plotly from the web.
- Code checks the numbers in a claim, not words like "most" or "highest".
- The Cleaning section shows planned vs actual for each fix. `⚠ more than planned` means an earlier fix left more for it to change (for example blank cells became missing, and then a drop removed them too).
- A fix in red was undone because it changed something outside its job.

## A local model (not tested)

`llm.py` speaks the OpenAI-style chat API, and so does Ollama, so a local model could stand in for Qwen by changing `QWEN_BASE_URL` and `QWEN_MODEL` in `.env`. This is a later option. The small-group rule stays either way: groups under 5 rows are hidden from the model ([PRD](prd.md)).

## More

- [Product requirements](prd.md): what it does and why
- [Architecture](architecture.md): pipeline, modules, data flow
- [Research report](research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md): prior art and stack risks behind the decisions
