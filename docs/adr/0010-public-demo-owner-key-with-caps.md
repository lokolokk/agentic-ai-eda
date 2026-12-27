---
status: accepted
date: 2026-12-05
---

# Public demo uses the owner's key with call caps

**Update 2026-12-27:** on hold. Nothing is deployed for now, and the user gives no live demo either: the README and the video present the project. Whether to deploy at all is decided after the rest of milestone 8 is done. A smaller option came up too: a public page that only plays the saved weather story, with no key and no Qwen calls.

The public demo runs on Streamlit Community Cloud (about 2.7 GB RAM, sleeps after 12 hours idle), so it caps input at about 1 to 2M rows and 200 MB and keeps data on disk as Parquet. Visitors use the owner's Qwen key, limited by a per-visitor call cap **and** a global daily cap, because new sessions can bypass a per-visitor cap. The README documents the sleep, the lost in-memory checkpoints, and that full-scale runs happen locally.

## Considered options

- **Bring your own key:** dropped (2026-12-05); it adds friction for reviewers who just want to try the demo, and Qwen's cost per run is a fraction of a cent.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#27-gb-of-ram-caps-the-public-demo-well-below-10m-rows).

Before the demo ships: Qwen's SQL must run in a sandbox, not in the app's process (decided 2026-12-17, [ADR-0017](0017-qwen-writes-read-only-sql-and-sees-summaries.md)).
