---
status: accepted
date: 2026-12-02
---

# Evaluate on injected errors against two baselines

`eval/` holds a seeded error injector that logs each error, two baselines (rules-only, and the LLM writing unconstrained pandas code), the Raha hospital and beers datasets as a real-error control, a 50 to 100 question InfiAgent-DABench slice for the analysis layer, and two approval policies (auto-approve, rule-based reject). Results are mean ± std over 3 seeds, per error type. No widely used open-source EDA agent publishes such numbers, and the claim that matters is beating rules-only on detection recall without damaging more clean cells. Injected errors are easier than real ones, which is why the Raha control stays.

**Update 2026-12-24:** the hospital table's errors are not real. They were made by inserting the letter `x` ([CleanBench](https://arxiv.org/html/2612.17791v1)), so it cannot be the real-error control; the replacement is open, and beers still has to be checked. Built in steps: one table, four error types and the rules-only baseline first ([plan](../tasks/plan.md)).

**Update 2026-12-26:** the improvement step (versions old, a and ab) runs on `deepseek-v4.1-flash-1017`, because the free quota of `qwen4-max` was nearly used up. The old version is run again on DeepSeek as the baseline, so the model and the pipeline never change in the same comparison. The app stays on `qwen4-max` ([plan](../tasks/plan.md#improvement-step-a-and-b-planned-2026-12-26)).

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#judge-the-pipeline-on-injected-errors-it-must-find-and-fix).
