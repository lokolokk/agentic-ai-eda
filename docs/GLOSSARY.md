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
A step where the LLM decides (inspector, planner, chart, insight, router).
_Avoid_: Bot, assistant

**Stub agent**:
An agent placeholder that returns an empty answer and makes no LLM call.
_Avoid_: Mock agent, fake agent

### Data

**Profile**:
Summary statistics of a table. It is the only view of the data the LLM gets.
_Avoid_: Summary, report, stats

### Issues

**Flag**:
A possible data-quality problem found by a code rule, before the LLM sees it.
_Avoid_: Alert, warning

**Issue**:
A data-quality problem that the Inspector passes on: a kept flag or one the LLM added.
_Avoid_: Problem, error, finding

**Dismissed issue**:
A flag the LLM judged a false alarm. It is shown with the reason, and the user can restore it.
_Avoid_: Deleted flag, ignored issue

### Cleaning

**Operation**:
One cleaning step picked from the whitelist, with its parameters filled in.
_Avoid_: Fix, action, transform

**Whitelist**:
The fixed set of operations the Planner may choose from. Only developers add to it.
_Avoid_: Menu, allowed list

**Lossless operation**:
An operation that keeps every value's meaning, so it runs without approval.
_Avoid_: Safe fix, auto fix

**Code's fix**:
An operation code adds itself after the Planner, for edge spaces and only-spaces cells (numbered C1, C2). It runs without approval, whatever the LLM said.
_Avoid_: Auto fix, forced fix

**Destructive operation**:
An operation that drops, empties or changes values, so it waits for the user's approval.
_Avoid_: Risky fix

**Scope**:
The part of the table an operation may change: its column's cells, or whole rows for an operation that drops rows.
_Avoid_: Fence, target

**Cell check**:
Code comparing every cell before and after one operation, to find changes outside its scope.
_Avoid_: Check (that word means code checking an LLM reply), validation, diff

**Undone operation**:
An approved operation that failed its cell check, so its change was taken back.
_Avoid_: Rolled back, reverted, failed operation

**Cleaned data**:
The table after every approved operation has run. The input data is never changed.
_Avoid_: Output data, fixed data

### Charts and insights

**Chart spec**:
A chart ordered from a fixed menu (type, columns, total), which code checks and draws.
_Avoid_: Chart code, plot

**Totals table**:
A small table code computes from the cleaned data for a chart spec or for the insight agent (money spent by Country, top 10). Besides the profile, it is the only data the insight agent sees.
_Avoid_: Query result, aggregation, chart data

**Others, Total, (missing)**:
Rows code adds to a bar or table with sum or count. "Others" is the groups left out by `top`, "Total" is every row that passed the filter, "(missing)" is rows with no value in the `by` column. A mean table has none of Others and Total. Each row has a `kind`, so a real group named "Total" is still a group.
_Avoid_: Rest, Grand total, Unknown

**Measure**:
The number a total adds up: one number column, or one number column times another (money spent = Quantity × UnitPrice). Every answer names its measure.
_Avoid_: Metric, KPI, value

**Claim**:
One insight sentence whose numbers code recomputes before it is shown.
_Avoid_: Insight (that is the report section), finding, fact

**Dropped claim**:
A claim whose number code could not confirm. It is listed at the bottom of the report with what code found.
_Avoid_: Rejected claim, hallucination

**Key findings**:
The 3 to 5 strongest checked claims, shown at the top of the report. With a question they come right after the answer.
_Avoid_: Summary, highlights

### Chat

**Router**:
The agent that reads each chat message and picks one Tool. It never answers a question or computes a number.
_Avoid_: Dispatcher, planner

**Tool**:
One thing chat can do for a message: Chart, SQL, Re-clean or Can't do. The router picks from this fixed set; only developers add tools.
_Avoid_: Function, command, skill, plugin, stage

**Turn**:
One chat message, the tool it got and what that tool was set to. The last 5 are shown to the router.
_Avoid_: Message log, history entry

**Follow-up**:
The answer to one chat message, kept in its own folder `followups/<n>/` of the run. The first report is never changed by it, except when the user types `add`.
_Avoid_: Reply, answer folder

**Picked rows**:
The rows a SQL query selects by returning only their row numbers. Code fetches them and counts them, and only that count reaches the AI, as a one-row table.
_Avoid_: Query result, matches

**Re-clean attempt**:
A second cleaning of the input started from chat, written to `attempt_<n>/` with its own chart, insight and report. The first run stays as it was, and the chat reads the newest finished attempt.
_Avoid_: Second run, redo run, retry

**Redo**:
The question before a Re-clean attempt. It shows only what differs from the cleaning before. The terminal asks one `Redo? [y/n]`: only `y` or `yes` is a yes, and `y` approves what was listed, restores nothing and leaves out what the new plan left out. The app asks card by card: a Yes / No for each new fix and a "Keep this fix?" for each left-out one, with nothing picked.
_Avoid_: Confirm, re-run prompt

### App and report

**Station map**:
The pipeline drawn as a row of stations (Upload, Issues, Plan, Approve, Clean, Charts, Claims, Report). The current step is lit, done steps get ✓, Approve gets its own "waiting for you" color.
_Avoid_: Progress bar, stepper, graph view

**Trail**:
The 5 lines under an answer that show how it was made: Issues and Plan, Approve, Cell check, Charts, Claims check. Each line opens for detail and carries a Who-did-it tag.
_Avoid_: Log, timeline, audit trail

**Who-did-it tag**:
The label on a Trail line: AI decided, You decided, or Code checked.
_Avoid_: Badge, status, actor

**Worth-showing note**:
A line code writes under a chart whose table says too little for its form, such as "Only 2 days of data, so this compares the days. It can't show a trend." It changes how the chart is drawn, never the chart spec ([ADR-0018](adr/0018-worth-showing-is-a-code-rule-at-draw-time.md)).
_Avoid_: Warning, caveat, disclaimer

### Eval

**Planted mistake**:
An error the eval puts into a clean table on purpose and writes down in the answer key.
_Avoid_: Injected error (except in ADR-0011), corruption, noise

**Answer key**:
The list of every planted mistake: row, column, type, original value and planted value. No cleaner sees it.
_Avoid_: Ground truth, mask, error log

**Cleaner**:
One way of cleaning a table that the eval scores: simple rules, our system, or (in the full run) the AI writing any code.
_Avoid_: Baseline, rival, competitor

**Fixed, softened, missed**:
The marks for one planted mistake: exactly the original again; an extreme or negative number that is closer but not the original; still wrong.
_Avoid_: Repaired, partial, failed

**Good cell broken**:
A cell with no planted mistake that differs from the clean table after cleaning.
_Avoid_: Collateral damage, false positive

### Tests

**Saved reply**:
A file holding one Qwen reply, played back instead of calling Qwen. Hand-written ones cover odd cases; recorded ones are real answers.
_Avoid_: Mock reply, cassette

**Fingerprint**:
A hash of everything Qwen was sent (prompt, data, schema), stored next to a recorded reply. A different hash means the reply is stale.
_Avoid_: Checksum, cache key
