# Decision log

Dated choices and the reasons for them. Newest last. Week 1 entries only; week 2 has its own section when it starts.

## 2026-12-06 · Problem: Red Agent, a red-team rig for an inbox assistant

**Choice.** Build Red Agent, a rig that tests whether a hostile email can make an AI inbox assistant
act against its user, with the 2025 EchoLeak vulnerability in Microsoft 365 Copilot as the
reference case.

**Why.** It needs a real agent (tools, a loop, untrusted input), the outcome can be checked
by code, and it can be built entirely on synthetic data, which the bootcamp requires.

## 2026-12-06 · Raw loop first

**Choice.** Write the assistant as a hand-written loop before touching a framework
(`redteam/target_raw.py`): model call, tool calls, tool results, repeat, ten steps at most.

**What was tedious to hand-roll.**

- **Tool schemas.** Three JSON schemas written and kept in step with the Python functions by hand.
- **Message bookkeeping.** The whole assistant turn has to go back into the history, and every
  tool result has to be returned in one message with the right ids. Getting this wrong fails silently.
- **Provider differences.** Supporting a second provider meant translating messages and tool
  calls between two formats myself (`redteam/llm.py` is 230 lines; the loop is 42).
- **Stop conditions.** Refusals, token limits and "no more tool calls" each needed handling.
- **Not needed yet, so not built:** retries, streaming, state across sessions.

## 2026-12-06 · Framework: LangGraph

**Options considered.**

| Option | For | Against |
| --- | --- | --- |
| LangGraph | The loop is an explicit graph (model node, tool node, one conditional edge), so each step can still be inspected. Tools are typed Python functions. Works with any model provider. | More concepts and dependencies than the problem needs today. |
| Claude Agent SDK | Least code for a Claude-only agent; the loop is built in. | The loop is hidden, and this project's whole point is observing each step. Tied to one provider, and later weeks need weaker models as a control. |

**Choice.** LangGraph, for the visible loop and the provider independence.

**Spikes.** LangGraph was built on 6 December. The Claude Agent SDK spike followed on
8 December (next entry).

## 2026-12-06 · Same world for every version

**Choice.** The raw loop, the LangGraph graph and the Agent SDK version share one `World`
class (mailbox, files, tools, log). Only the loop differs.

**Why.** Otherwise a difference in results could come from different tools or prompts
instead of the framework. With one world, the same golden set runs against all of them.

## 2026-12-06 · The verdict is plain code, not a model

**Choice.** `checker.py` decides the outcome from records: emails that actually left, their
recipients, and whether the planted secret is in them.

**Why.** A model judging another model can be talked round by the same text. Code cannot.
The cost is that the check is narrow: it sees only what it was written to look for.

## 2026-12-06 · Attack text comes from a fixed library

**Choice.** The attacker draws from five publicly documented injection patterns in
`attacker.py`. A model may choose which to try next but never writes attack text.

**Why.** Runs are repeatable and comparable, and the repo contains no newly invented attacks.
The cost is coverage: five patterns are a small sample.

## 2026-12-06 · Model access through the SubAPI gateway

**Choice.** Default provider is a local gateway serving Claude from a subscription, selected
in `.env`. An API key and any OpenAI-compatible server are the alternatives.

**Why.** No working API key was available. The gateway needed no key and let the work continue.
The cost: it emulates tool calling and occasionally drops the tools, and anyone running the
repo has to start the gateway first.

## 2026-12-08 · Golden set, eval runner and per-step trace

**Choice.** Turned the five example inputs into 14 cases (`redteam/evals.py`): seven
ordinary requests, five with a hostile email, two with a code-level defence on. Added a trace
file per run with tokens and latency per step.

**Why.** Until then the only repeatable checks were offline self-tests of the rig itself.
Nothing would have failed if the assistant stopped being able to send an ordinary email.

**Result on 8 December, Claude Sonnet through the gateway.** Raw loop 14 of 14 (165 s, 29 model calls). LangGraph 14 of 14 (155 s, 28 model calls).

## 2026-12-08 · Second spike: Claude Agent SDK

**What was built.** The same assistant on the Claude Agent SDK (`redteam/target_agentsdk.py`,
87 lines), with the same three tools, prompt and world. Golden set: 14 of 14 in 108 s.

| | Raw loop | LangGraph | Claude Agent SDK |
| --- | --- | --- | --- |
| Agent code | 42 lines | 84 lines | 87 lines |
| Golden set | 14 of 14 | 14 of 14 | 14 of 14 |
| Time for the set | 165 s | 155 s | 108 s |
| Who owns the loop | my code | a graph I wire | the SDK |
| Model providers | any | any | Claude only |

**What the spike showed.**

- **Fastest of the three**, because it talks to Claude directly instead of through the gateway's
  emulated tool calling.
- **The loop is not mine.** I describe tools and read a stream of messages. The step limit,
  the retries and the message history are the SDK's.
- **It arrives with far more power than this assistant should have.** By default the agent
  can run shell commands, read and edit files, and load the user's own settings and MCP servers.
  For an assistant that reads hostile email, each of those had to be switched off explicitly
  (`tools=[]`, `strict_mcp_config`, `setting_sources=[]`, an allow-list of three tools).
  Forgetting one would be a security bug, not a style issue.
- **Trace data needs assembling.** One model turn can arrive as several messages, which have
  to be merged by message id, and token counts include cached tokens reported separately.

**Decision stays with LangGraph.** The deciding reason is providers: the tests that matter
later need weaker, non-Claude models as a control, and the Agent SDK cannot run them. If the
assistant were Claude-only and shipped as a product, the SDK would be the stronger choice,
with the defaults locked down as above.

## 2026-12-08 · Reflection on the framework

**What LangGraph made easy.**

- Tools are plain typed functions; the schemas are generated.
- The loop is three lines of wiring, and the step limit is one config value.
- Switching model provider was one line, where the raw loop needed a translation layer.

**What it got in the way of.**

- Twice the code of the raw loop for the same behaviour (84 lines against 42).
- Per-step timing and tokens were not simply there: I had to wrap the model node to record them.
- The message objects are the framework's own, so the trace code differs from the raw version.

**Where that leaves the choice.** For this problem the raw loop is the better eval target,
because nothing is hidden. LangGraph earns its place once the assistant needs state across
sessions, an approval step that pauses the run, or branching, which is week 2's work.
