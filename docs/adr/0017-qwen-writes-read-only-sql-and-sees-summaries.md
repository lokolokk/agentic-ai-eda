---
status: accepted
date: 2026-12-17
---

# Qwen may write read-only SQL over the cleaned table and sees only summaries

The chart form cannot answer every question ("customers who bought in January but not February"), so the chat agent's SQL tool lets Qwen write its own query. This reverses "no LLM-written code in the app" for SQL only; charts stay specs (ADR-0006), and Qwen still never writes Python or shell. SQL is declarative and DuckDB can be locked down, which in-process Python cannot (ADR-0006's reason).

Locks: only the cleaned table is visible and no file can be read, the connection is read-only, one statement only, 10 seconds at most for most queries (see "Known limit" below). A blocked or failed query goes back to Qwen with the error for one retry, then the agent answers Can't do.

What comes back to Qwen follows ADR-0009: a number with fewer than 5 rows behind it is hidden. Code trusts only a row count it adds itself to a query that totals by group; for any other query it assumes one row per number and hides it (when in doubt, hide). The user sees the full result. Code adds the row count as the Total, so a claim like "37 customers" is checked like any other total (ADR-0007).

## How the locks are built (spike, 2026-12-17, DuckDB 2.0.1)

`stages/sql.py`, threat tests in `tests/test_sql.py`. Each call gets a fresh in-memory database holding only the table `data`, then three layers:

- **Settings:** external access off, the local file system disabled, extensions off, Python variables not readable as tables, 1 GB of memory, then the configuration is locked ([Securing DuckDB](https://duckdb.org/docs/2.0/operations_manual/securing_duckdb/overview)). No `allowed_paths`: an allowed path is writable too ([duckdb#28083](https://github.com/duckdb/duckdb/issues/28083)).
- **One statement of type SELECT:** without this, `COMMIT`, `ATTACH ':memory:'`, `SET VARIABLE` and `CREATE TEMP TABLE` run.
- **Read-only transaction:** without this, `WITH x AS (DELETE FROM data RETURNING *) SELECT ...` runs. DuckDB 2.0 allows [data-modifying CTEs](https://duckdb.org/docs/2.0/sql/query_syntax/with) and types them as SELECT.

Also: a timer interrupts the query after 10 seconds, and a result over 10,000 rows is refused.

Known limit (found in the M6 review): the timer only stops queries that DuckDB checks for interrupts, and the planning check (`EXPLAIN`) has no timer. `SELECT repeat('a', 2000000000)` ran 323 s with a 3 s timer. Qwen's SQL runs in-process, so the hard stop (a child process killed after N seconds) comes with the sandbox in M8, before the public demo. A table too big for the memory cap is one clean error line, not a crash.

The error sent back for the retry is DuckDB's own message only for parser, binder and catalog errors from planning against an empty copy of the table. DuckDB quotes cell values in runtime errors (`CAST(name AS INT)` says the name), so those get a line written by code.

Known limits:

- DuckDB's docs say these settings are defense in depth, "not a substitute for proper sandboxing" of untrusted SQL. Decided with the user, 2026-12-17: in-process for M6 (local, the owner's own data), and in a sandbox for the public demo (M8), where strangers type into the app.
- Counting the rows a query returns is not enough: `FROM data d, range(5) WHERE <one customer>` returns one real row 5 times and would pass the 5-row rule (tried on the sample). The T7 design must count rows of `data` itself.
- Two queries that differ by one row reveal that row by subtraction. A per-result 5-row rule cannot see this.

## How a SQL answer is counted (decided with the user, 2026-12-17)

Qwen picks the rows, code does the math. For an answer Qwen may comment on, its query returns only the ids of rows in `data` (from `read_parquet(..., file_row_number=true)`). Code fetches those real rows by id, then totals and counts them itself, like a chart table, and the 5-row rule applies to its counts. A row returned twice counts once, and a made-up value cannot get in.

A question that needs its own math (average basket size per order: total each order, then average) still runs as a full query. The user sees the result; Qwen gets it as hidden and writes nothing about it.

Rejected: Qwen writes the totals and code adds a count, or code reads Qwen's query and allows only some totals. The first can be cheated (see known limits), the second needs a large allowlist over DuckDB's parse tree.

How it is built (M6 T7, `stages/sql.py`, `steps.sql_tool_step`):

- **The id column** is DuckDB's own `file_row_number` (0-based row number in the Parquet file, [read_parquet](https://duckdb.org/docs/2.0/data/parquet/overview)). `data` has it as an extra column, and code fetches rows by it from the same file, so the numbers match. A file that already has a column of that name cannot use SQL (DuckDB refuses; the user gets one line).
- **Which result is a list of rows:** exactly one column, named `file_row_number`, holding whole numbers. Code takes the distinct ids, fetches the real rows and counts them (NULL, negative and unknown ids count for nothing). Anything else is a full result: the user sees it (first 10 rows in the terminal, up to 10,000 in `result.csv`), Qwen sees nothing, and there is no insight write (one call fewer). The terminal says so in one line from code ("The AI did not see this result..."), not as a missing answer. A ✓ count only comes from the id path. Ids come from Qwen, so ids no row can have (negative, past a BIGINT) are left out.
- **Qwen reads one table:** a single Total row, `n` = rows found. Fewer than 5: hidden by the usual mask. A note on T1 says what it is, so Qwen writes at most one claim, about the Total.
- **Row cap:** an id result may be as long as the table has rows (more means a row came back twice: error "return each id once"); any other result keeps the 10,000 limit.
- **Retry:** the failed query and the `SqlError` line go to the router once more (`<sql_failed>`); a second failure, or a retry that is not `sql`, is a Can't do with code's line, never Qwen's words.
- Known limits: the count can still carry one cell's value (`WHERE file_row_number < (SELECT Quantity FROM data WHERE ...)` picks as many rows as that number); same family as the subtraction leak. "One row for each customer" is Qwen's query, not checked: code checks the count of rows, not what a row stands for. Column names the AI is shown differently from the file's (over 60 characters, `<` or `>`) do not work in SQL.

## Considered options

- **Chart form only:** rejected. Questions outside the form would all be Can't do.
- **Qwen writes Python or pandas:** rejected. Not a security boundary in-process (ADR-0006).
- **Trust the query's own counts:** rejected. A query can fake a count column and pass single rows through.

**Added 2026-12-23.** A query that picks rows may also return `show_...` columns, for example the customer and how many invoices. They go to the user's table and `result.csv` only, never to Qwen. Code still counts the rows behind a claim; the values in those columns are the query's own, and the page says so.
