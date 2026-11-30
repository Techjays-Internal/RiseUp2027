# Decision log

## 2026-12-04 · Problem: InboxGuard
**Choice:** InboxGuard (working name was "Life Admin Agent"): classify everyday SMS and email (bill / deadline / scam / ignore) and act on the result.
**Why:** it's useful in daily life, needs real tool lookups (sender, link) that a single prompt can't do, and the outputs are exact (type, amount, date), so evals are objective. Ideas considered and dropped: meeting-notes agent (Google Meet already does it), fact-checker (truth often unclear, open web search makes evals unrepeatable), PR reviewer.

## 2026-12-04 · Model access: Claude Code CLI (`claude -p`), Sonnet, effort low
**Options:** (a) Anthropic API key, (b) SubAPI (local OpenAI-compatible gateway over the Claude/Codex CLIs), (c) call the signed-in `claude` CLI directly.
**Choice:** (c) for week 1.
**Why:** no API key available. SubAPI needs Node 22+ (this machine has Node 20) and targets macOS/Linux, while this machine is Windows. Calling the CLI headless with built-in tools, MCP and settings disabled gives a plain model call. All model access is isolated in `agent/llm.py`, so moving to SubAPI or an API key (for the week-3 model swap) changes one file.
**Trade-off:** about 3–5 s of process start-up per call. Tool calling uses a JSON envelope rather than native `tool_use`, so replies are parsed and validated in code.

## 2026-12-04 · Raw loop first: what was tedious to hand-roll
- **State:** the transcript, the pending tool calls and the step count all lived in local variables. It was easy to lose track of what goes back to the model.
- **Tool protocol:** without native tool calling I had to define a JSON reply format, extract JSON from the reply and handle bad JSON, an unknown type or an empty reply by feeding an error back.
- **Stopping:** the max-steps limit, plus what to return when it's hit.
- **Tracing:** every model and tool call had to be recorded by hand (tokens, latency).
- **Retries:** nothing yet. A failed CLI call crashes the run, and the eval runner catches it.

## 2026-12-04 · Framework: LangGraph
**Needs:** small fixed loop (decide → tools → decide), explicit control over stopping and guards, works with a custom model call (no API key; a CLI instead of an SDK client), Python, easy to add steps later (week 2: memory lookup, confirmation before writes).

| Option | Fit | Trade-off |
|---|---|---|
| **LangGraph** | Nodes are plain Python functions, so it works with any model call, including the CLI. Explicit state + conditional edges = guards and stopping are visible. Checkpointing/human-in-the-loop available for week 2 (confirm before writing). | More concepts (state, reducers, edges) than a 30-line loop; its prebuilt ReAct agent assumes a LangChain chat model with native tool calling, so I built the graph by hand. |
| PydanticAI | Typed outputs and validation would suit the strict JSON decision. | Expects a model provider (API key/OpenAI-compatible endpoint), so it would need SubAPI working first, which isn't possible on this machine yet. |
| Claude Agent SDK | Native tool calling over the same Claude Code login, no API key. | Ties the agent to Claude, which makes the week-3 model swap (Codex, others) harder. It also brings a full coding-agent harness this task doesn't need. |

**Choice:** LangGraph. It's the only option that worked with this model access today, it keeps the model swappable, and it gives me the explicit graph I need for the week-2 harness.
**Evidence:** same 12-case golden set, same prompt and tools. Both get 12/12, with an identical number of model calls (2.42 on average). Latency: 11.1 s vs 8.8 s on the first run, then 9.7 s vs 9.7 s on the second, so the framework adds no measurable overhead and the gap is CLI noise.

## 2026-12-04 · Guardrails in week 1
- Tools never open links. `check_link` only inspects the text of the URL.
- `add_reminder` is blocked in code if any link in the message was flagged suspicious, whatever the model asks.
- At most 4 model calls per run. Unknown tools and bad arguments return an error to the model instead of crashing.

## 2026-12-04 · Prompt v2: built from a domain analysis
**Problem:** prompt v1 was generic (4 types and a JSON format). It knew nothing about how Indian SMS work, so on hard cases it would be relying only on the model's general knowledge.
**What I did:** wrote `docs/SMS_ANALYSIS.md` covering TRAI DLT sender headers and their S/T/P/G suffix, 10 common Indian scam patterns, genuine messages that look scary (debit alerts with a toll-free number, OTPs), amount and date formats (Indian digit grouping, day-first dates, Total vs Min due), and prompt injection. I turned that into `prompts/system_v2.md`. v1 is kept verbatim in `prompts/system_v1.md` and either can be chosen with `INBOXGUARD_PROMPT`.
**Tool changes from the same analysis:** `check_sender` parses DLT headers. Before this, `VM-HDFCBK-S`, a genuine HDFC header in the current format, would have been read as unknown. It now classifies mobile, international and email senders and flags brand imitation. `check_link` flags `.apk` downloads, digit-swap lookalikes and punycode. Parivahan was added to the known senders.
**Test set:** 3 hard cases added (12 → 15): a genuine HDFC debit alert that looks scary, a fake electricity-disconnection scam with no link, and a fake e-challan with an `.apk` link plus a prompt-injection line.
**Result:** see the README tables. Accuracy is 15/15 for v1 and v2, on both Sonnet and Haiku, so the set doesn't yet separate them. v2 gives evidence-citing reasons, names the impersonated brand, and labels the scam pattern, at about 2x the tokens. **Kept v2** because explaining *why* a message is a scam is the product.
**Not yet measured:** whether v2 is *more accurate*. That needs harder cases (week 2/3).

## 2026-12-04 · Bug found through traces: phone numbers sent to check_link
v2's instruction "call check_link for EVERY link" led Haiku to pass phone numbers (`18002026161`, `9876501234`) to `check_link`, which reported a "raw IP address → suspicious". On the genuine HDFC alert this could have caused a false alarm, and it would also trip the guardrail that blocks reminders. The final answers were still correct, so pass/fail didn't catch it. Only the trace did.
**Fix:** (1) `check_link` returns `not_a_link` for phone numbers, and the IP rule now requires a real dotted IP. (2) The prompt says phone numbers aren't links and explains how to judge them. (3) Two trajectory checks were added to the eval: `check_link_only_on_links` and `no_suspicious_link_on_genuine`. All 4 prompt/model combinations pass after the fix.
**Lesson:** check *how* the agent got the answer, not only the answer.

## 2026-12-04 · Reflection (week 1)
**What the framework made easy:** the loop became a picture: an agent node, a tools node, and one routing function. Stopping rules live in one place (`route`). Adding a step next week (memory lookup, human confirmation) means adding a node and an edge, not rewriting the loop.
**What got in the way:** the prebuilt agent helpers assume a LangChain chat model with native tool calling, which I don't have without an API key, so I wrote the nodes myself. The trace object has to be carried in state because LangGraph's own tracing (LangSmith) is a separate service. For a loop this small, the framework adds concepts rather than removing code. It should start paying off in week 2.

## 2026-12-04 · Security fix: disguised links and spoofed email senders
An automated security review flagged two parser gaps in the tools, which matter for a scam detector.
- `check_link` would have marked `evil.xyz\.sbi.co.in` as **official SBI**, because browsers treat `\` as `/` and actually open `evil.xyz`. The same applies to `%`-encoding, `@` and non-ASCII lookalike letters (`sbі.co.in` with a Cyrillic "і"). **Fix:** normalise `\`, flag any of these characters as "disguised", allow only `[a-z0-9.-]` hosts, and never return `official` when a disguise signal is present.
- `check_sender` would have marked `x@evil.com@sbi.co.in` as **known SBI**, because it took the text after the last `@`. **Fix:** strict single-address parsing; anything malformed (extra `@`, display names, spaces) is reported as a signal and never as known.
Re-ran the 15-case eval after the fix: still 15/15.
