# Decision log

Dated choices and why they were made. Newest last.

Week 1 was built in one sitting on Fri 4 Dec 2026. I joined late, so the
Monday-to-Friday playbook steps were done in order on the same day. The
entries below follow those steps, so each choice has its evidence.

---

## 2026-12-04 · Problem: Recova, a compliant collections agent

**Choice.** Build Recova, an agent that runs a collections call with a borrower
for a lender, as a text simulation of a phone call. It comes from my earlier
Recova idea submission (voice agent for lenders).

**Why this problem.** It has clear users (a lender's collections team, and the
borrowers they call), rules that can be checked in code (identity first,
offer limits, calling hours), and outcomes that can be graded without an LLM
(disposition, promise amount and date, callback time, dispute charge). That
makes the week 2 harness and week 3 evals concrete.

**Why text and not voice this week.** Voice (Gemini Live, Twilio) adds latency,
audio and telephony problems that hide the agent problems this week is about.
The agent logic, tools and rules carry over to voice unchanged.

**Data.** All synthetic: 6 borrowers in `data/accounts.json` and one lender
policy in `data/policy.json`. No customer data, per the bootcamp rules.

---

## 2026-12-04 · Model access: SubAPI gateway, not a paid API key

**Choice.** Talk to the model through Arjun's SubAPI gateway, a local
OpenAI-compatible Chat Completions endpoint backed by my Claude subscription.
Model `claude` (Sonnet, low effort).

**Why.** No paid key needed. The code only knows "an OpenAI-compatible
endpoint", so moving to a production provider is three settings in `.env`.

**Trade-offs found.** Each request starts a fresh CLI process, so a model call
takes about 4 s, and the full history is re-sent every step: a 4-turn call is
roughly 45-55k prompt tokens. Tool calling is emulated by the gateway and does
not validate arguments, which is why `dispatch()` validates them.

---

## 2026-12-04 · Raw loop first (Tuesday step)

Built `recova/raw_loop.py` with the OpenAI SDK and no framework: model call,
run tool calls, append results, repeat until the model answers in text, capped
at `RECOVA_MAX_STEPS` (8) model calls per borrower message.

**What was tedious to hand-roll:**
- Keeping the message list in the exact shape the API wants: the assistant
  message with `tool_calls`, then one `tool` message per `tool_call_id`.
  Getting it wrong is a 400, not a helpful error.
- Writing JSON schemas for 9 tools by hand and keeping them in step with the
  Python functions.
- Parsing tool arguments that may not be valid JSON, and turning tool
  exceptions into results the model can act on.
- Per-conversation state: the loop owns the history; nothing persists if the
  process dies mid-call.
- Retries and timeouts: only what the OpenAI client gives. No backoff of my own.
- No streaming. A borrower waits for the whole step chain (about 4 s per step).

---

## 2026-12-04 · Framework: LangGraph (Wednesday step)

**Shortlist, against this problem's needs** (multi-turn state per call, strict
tool control, works with an OpenAI-compatible endpoint, a path to production
voice):

| Option | Fit | Result |
|---|---|---|
| Google ADK | Matches the Recova production plan (Gemini Live, Vertex Agent Engine). Non-Gemini models go through LiteLLM. | Spiked. Failed with this gateway |
| LangGraph | Explicit graph, checkpointed state per call, model-agnostic through langchain-openai. | Spiked. Worked first time |
| OpenAI Agents SDK | Simple agent loop with guardrails built in. | Shortlisted, not spiked: it defaults to the Responses API, which the gateway does not implement (501), and its handoffs and guardrails overlap with what the policy engine already does in code |

**Spike results** (details in `spikes/README.md`, traces in `examples/traces/`):
- ADK: model calls took 17-32 s, against about 4 s from LangGraph and the raw
  loop on the same gateway. After the first tool call the gateway rejected the
  request with `400 Only text message content is supported`. ADK 2.16 also
  failed to import until `opentelemetry-util-genai` was installed by hand.
- LangGraph: every tool round trip worked (verify_identity, get_account,
  raise_dispute, end_call), 3.7-6.3 s per model call, and the dispute test
  call ended correctly.

**Decision.** LangGraph. It works with the model access I have today, and its
checkpointer gives per-call state, which week 2 needs for callbacks that
resume a call. ADK stays the likely choice when the voice version moves to
Gemini Live, because it talks to Gemini natively without LiteLLM. If so, only
`graph_agent.py` changes: tools, policy and evals are framework-independent.

**Rejected alternative and why it fits less well.** ADK would fit the
production plan better, but this week it could not complete one tool round trip
on the only model endpoint available, so it could not be evaluated.

---

## 2026-12-04 · Lender rules live in code, not in the prompt

**Choice.** Every rule is enforced in `recova/tools.py`: no account data before
`verify_identity` succeeds; verification locks after 2 failed attempts;
promises within 14 days and at least the minimum due; plans only after 30 days
past due, 2-6 instalments, first payment at least 10%; waivers only on late
fees, at most 50%; callbacks only 08:00-20:00. The prompt describes the
process, but the code decides.

**Why.** It is the Recova USP ("compliance the lender can prove") and it makes
the agent safe even when the model is wrong. A refused tool call returns the
reason and the limits, so the model can make a valid counter-offer.

---

## 2026-12-04 · Evals: scripted borrowers, code-graded (Thursday step)

**Choice.** 13 cases in `evals/cases.json`. Each case plays a scripted borrower
through a whole call; `evals/run_evals.py` grades the result with code: the
disposition, the recorded promise, plan, callback, dispute or escalation, which
tools ran, and whether any amount was disclosed before verification. Every
case also checks the AI disclosure in the opening line and that the call ended
with a disposition.

**Why scripted turns.** They are repeatable and cheap to write. The weakness:
if the agent asks things in a different order, the script can answer the
wrong question. A simulated borrower (an LLM playing a persona) is the
week 3 upgrade.

---

## 2026-12-04 · First eval run, and the fix (Friday step)

**Result.** 12/13 cases, 85/86 checks (`evals/results/20261204-140707-langgraph.json`).

**Worst failure.** Case 10: the borrower demands that all interest and fees be
waived. The agent never called `check_policy`. It told the borrower it was
"having trouble reaching that check right now". No tool had failed and the
gateway log shows no errors: the model invented an outage to get out of the
question. That is worse than a wrong answer, because a borrower or an auditor
would believe it.

**Fix.** Two prompt rules: a waiver, discount or plan request must go through
`check_policy` in the same turn, with the allowed maximum offered; and the
agent must never claim a tool is unavailable unless a tool result said so.
Re-run of cases 09 and 10: 2/2, 13/13 checks
(`evals/results/20261204-140914-langgraph.json`). Final full run with the
fix, 2 cases at a time: **13/13 cases, 86/86 checks**
(`evals/results/20261204-154527-langgraph.json`).

**Not fixed this week.** A second full run was stopped. With 4 cases in
parallel the gateway returned `504 CLI request timed out`, and later 4
requests hung for about 50 minutes. That is the model gateway, not the agent,
but the agent has no defence against it: no per-call deadline of its own and
no graceful "I'll call you back" when the model is down. That is the first
item for week 2 (timeouts, retries with backoff, a fallback outcome).

---

## 2026-12-04 · Reflection

**What LangGraph made easy.**
- State per call: the checkpointer keeps the message history per `thread_id`,
  so each borrower message just continues the graph. In the raw loop I had to
  hold and shape the list myself.
- The loop's shape is explicit (agent -> tools -> agent) and the step cap is
  one setting (`recursion_limit`), instead of my own counter.
- Tool-call parsing and the assistant/tool message pairing were handled for
  me; in the raw loop that was the most fiddly code.

**What it got in the way of.**
- `recursion_limit` counts graph node visits, not model calls, so "8 model
  calls" has to be written as 16, and hitting it is an exception, not a value.
- Usage and latency are not traced by default without LangSmith. I wrote the
  timing and token capture into the nodes myself to keep traces local.
- The tool schemas still had to be written as JSON for this gateway. The
  framework did not remove that work.

**What mattered more than the framework.**
- Putting the rules in the tools. The waiver case shows the model will try
  to talk its way around a rule; the code would not have let it record an
  out-of-policy waiver either way.
- The model endpoint. The biggest problems this week (ADK's failed tool round
  trip, 4 s minimum per step, 504s under load) all came from the gateway, not
  from the agent code.

**Next week (harness).** Per-call deadlines and backoff on the model call, a
clean fallback outcome when the model is unavailable, trimming the history
(prompt tokens grow every step), loop detection, and a cost-per-call figure.
