---
status: accepted
date: 2026-12-21
---

# The worth-showing check is a code rule at draw time

A chart is made whenever its form fits, even when it says little: "per day" over a 2-day sample is a 2-point line that looks like a trend. Before drawing, plain code checks the chart's full totals table (what the user sees, not Qwen's masked copy; Total and Others never count as groups). A line over time with under 5 points is drawn as bars with a note ("Only 2 days of data, so this compares the days. It can't show a trend."); a bar chart with only one real group becomes one line of text instead of a chart. The note is shown under the chart in the app, the report and chat answers, tagged "Code checked".

The rule changes only how a chart is drawn. The `ChartSpec` Qwen picked, its title, `measure_name`, the totals table and the claim check stay as they are, and nothing new goes into any prompt's `<data>` block, so no recorded reply goes stale and no Qwen call is added.

## Considered options

- **Ask Qwen whether a chart is worth showing:** rejected. An extra paid call per chart, and its answer would need checking anyway.
- **Tell the chart agent the rule in its prompt:** rejected for now. It changes the prompt, so every recorded reply goes stale (a paid re-record), and Qwen could still break the rule, so code would check it all the same.
- **Change the spec to a bar chart:** rejected. Claims and the follow-up memory refer to the spec Qwen picked; changing it would make the trail say something Qwen did not decide.
