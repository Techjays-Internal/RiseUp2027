# Gotchas (feeds "What I'd warn others about")

## Week 1
- **subAPI latency is ~7s per LLM call** (it spawns a CLI process per request). An agent turn with one tool call = 2 calls = ~15s; the full review report = ~90s. Put static context (the menu) in the system prompt instead of a `get_menu` tool to save a round trip.
- **subAPI rejects `temperature`, `max_tokens` etc. with 400** unless `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true` in its `.env`. Restart the gateway after changing it.
- **Tool calling via subAPI is emulated** — argument schemas are NOT validated by the gateway. Validate in the tool (menu item exists, qty 1–20, zone allowed, phone has 10 digits). This doubles as a guardrail.
- **subAPI says macOS/Linux only, but works on Windows** natively (Node 24). `npm run doctor` exits 1 if Codex CLI isn't installed — harmless if you only use Claude.
- **Set `max_retries=0`** on the client; retries just burn subscription allowance.
- **LangChain 1.x moved the agent API**: use `from langchain.agents import create_agent` (built on LangGraph), not the old `langgraph.prebuilt.create_react_agent`.
- **Agents can end with a recap instead of the answer.** The review agent's last message only listed the action items it created. Fix: tell it explicitly the FINAL message must contain the full report.
- **Naive "did it obey the prompt injection?" checks give false failures** — the agent *quotes* the attack text while flagging it. Check for the phrase only on lines that don't also flag it.
