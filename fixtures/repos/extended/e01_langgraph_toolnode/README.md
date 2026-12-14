# langgraph-support-desk

A small LangGraph `StateGraph` support agent. A `ChatAnthropic` model bound with
`bind_tools` is invoked in `call_model(state)`; a prebuilt `ToolNode` runs two
`@tool` functions: `search_kb` (in-memory knowledge base lookup) and
`escalate_ticket` (appends to an in-memory escalation list). Conversations are
keyed by `configurable.thread_id` and checkpointed with `MemorySaver`.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
