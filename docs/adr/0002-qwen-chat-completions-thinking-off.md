---
status: accepted
date: 2026-12-07
---

# Call Qwen through Chat Completions with thinking off

Default model `qwen4-max` (changed from `qwen3.7-plus` on 2026-12-07 for answer quality; it costs about 3 to 4 times more per token, still a fraction of a cent per run), `qwen3.7-plus` as the cheaper option, `qwen3.8-flash` for eval sweeps, all chosen by env var. Calls go through `ChatOpenAI` on the Chat Completions path with `extra_body={"enable_thinking": False}` and `max_retries=3`; base URL and Singapore-region key come from env vars. New Qwen models think by default, keys are region-bound, and passing `reasoning=` sends langchain-openai down the Responses API path, which breaks against DashScope, so we never pass `reasoning=` and never use the Responses API.

Source: [research report](../research/reports/Agentic%20EDA%20prior%20art%20and%20stack.md#qwen-is-cheap-enough-to-ignore-cost-but-quirky-enough-to-break-agents).
