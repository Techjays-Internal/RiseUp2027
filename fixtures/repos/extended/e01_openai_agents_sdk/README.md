# bank-triage-agents

A small banking assistant built on the OpenAI Agents SDK. A triage `Agent` answers
general questions and hands off to a payments `Agent`, which owns two
`@function_tool` functions: `get_balance` and `transfer_funds` (in-memory accounts).
`bank.main.run` calls `Runner.run_sync` and passes a `RunConfig(group_id=...)` so
turns of one conversation are grouped together.

Run: `OPENAI_API_KEY=... python -m bank.main`

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
