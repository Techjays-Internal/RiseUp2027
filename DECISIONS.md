# Decisions

Newest last. Each entry: what was decided, the options, why, and what was given up.

## 2026-12-04 — Problem: an emotion-aware support agent for an online store

**Decision:** build a support agent whose emotion read changes checkable actions (hand-over, goodwill credit, holding policy, tone), not just its wording.
**Why:** "detect emotion" on its own is hard to evaluate. Tying it to actions gives tests that pass or fail on what the agent did. Support is a familiar domain where policy, money and frustration meet.
**Constraints chosen:** text only (face/voice emotion recognition is unreliable and the EU AI Act bans it in workplaces and education, Art. 5(1)(f)); synthetic data only (shared repo); policy decided in code, not by the model.
**Given up:** earlier candidates (FinOps statement reconciliation, an eval-feedback agent) — more realistic for our clients, but need client data that can't go in a shared repo.

## 2026-12-04 — Model access: SubAPI over the Claude Code CLI, Claude Opus 5.5

**Options:** (a) Anthropic API with a Console key — native tool use, strict schemas, exact usage, pay per token; (b) SubAPI, a colleague's local OpenAI-compatible gateway that runs `claude -p` under the developer's own Claude Code (Team) login.
**Decision:** SubAPI, model `claude-opus-5-5`, effort `low`. No API key was available today; SubAPI worked after one smoke call (9.5 s, usage reported).
**Trade-offs accepted:** tool calls are emulated by SubAPI and their argument schemas are not validated (so the store re-validates everything); `temperature`/`max_tokens` not supported; one CLI process per call (3–10 s on Opus, concurrency 4); token counts include ~0.8k CLI overhead.
**Terms caveat:** Anthropic's Claude Code legal page says "Developers building products or services that interact with Claude's capabilities, including those using the Agent SDK, should use API key authentication through Claude Console or a supported cloud provider." It does not address a local headless dev backend; we use SubAPI for local development only; to be confirmed with the bootcamp lead. Switching to a real endpoint is three env vars (`SUPPORT_AGENT_BASE_URL`, `_API_KEY`, `_MODEL`).

## 2026-12-04 — Raw loop first (`raw_loop/raw_agent.py`)

Built the job by hand with the OpenAI SDK: two tools (`lookup_order`, `check_policy`), a 6-step cap, printed latency and tokens. It answered a late-order question in 3 model calls (`samples/raw_loop_run.txt`).

**What was tedious or fragile:**
- Writing JSON schemas for tools by hand, then keeping them in sync with the Python functions.
- Remembering to append the assistant message with its `tool_calls` before the tool results, or the next call fails.
- Parsing arguments myself; SubAPI doesn't validate them, so every tool needs its own error handling.
- A name → function dispatch table.
- Timing and token counting by hand at each call site.
- No way to pause for approval: a refund would need the pending call saved and the loop resumed later — the part most likely to have bugs.
- Multi-turn history and the per-turn emotion step would be more manual bookkeeping.
- **Retries:** none hand-rolled. The client runs with `max_retries=0` (SubAPI's README advises it, because tight retry loops waste allowance), so one failed call ends the loop. Backoff that honours `Retry-After` would be more code at every call site.
- **Streaming:** not attempted. With tools it means stitching tool-call fragments together across chunks, and SubAPI buffers tool calls until the JSON is complete anyway (its README).
**Behaviour seen:** for a calm customer with a late order, the raw agent offered goodwill credit unprompted. That is the motivation for gating credit on the emotion read (below).

## 2026-12-04 — Framework: Pydantic AI (spiked against LangGraph)

**Shortlist of 3,** judged on what this project needs: a separate validated emotion read per turn; typed tools with per-case test data; approval for refunds/credits that code (the eval runner) can answer; step caps; per-call tokens and latency without an outside service; works over SubAPI's Chat Completions endpoint.

| | Pydantic AI 2.78 | LangGraph 1.2 | OpenAI Agents SDK |
|---|---|---|---|
| Spiked | yes (`spikes/pydantic_ai_spike.py`) | yes (`spikes/langgraph_spike.py`, `.md`) | no |
| Tool calls via SubAPI | worked (2 parallel calls) | worked | — |
| Approval pause/resume | worked: `requires_approval=True` → `DeferredToolRequests` → `DeferredToolResults` (~10 lines in the session loop) | worked: `interrupt()` + `Command(resume=...)` (~9 lines); tool re-runs from the top on resume | — |
| Structured emotion read | `PromptedOutput(EmotionRead)`: validated, retried on bad JSON | untested (`with_structured_output` over SubAPI unknown) | — |
| Tokens / latency | `ModelResponse.usage`; one `WrapperModel` subclass times every call | `usage_metadata`; timing by hand | — |
| Packages in venv | 28 total | +43 on top (langchain-core, langsmith, …) | — |
| Spike result | refund $34 + credit $15 approved in code, 4 calls, 16 s | refund $34 approved, 3 calls, ~12 s | — |

**Chosen: Pydantic AI.** Everything the project needs is in one small package. The typed output model *is* the emotion schema, and the wrapper-model hook gave a complete trace in ~40 lines.
**Rejected — LangGraph:** it worked just as well for approvals. But this is one linear loop per turn, so the graph, checkpointer and langchain message layer add 43 packages and a second abstraction without a feature we use. Its default tracing (LangSmith) is an outside service, and its prebuilt agent is mid-deprecation. It would be the pick if the flow became a long-running, resumable workflow (e.g. a supervisor approving refunds hours later).
**Rejected — OpenAI Agents SDK (not spiked; reasons from its documented defaults, not checked on the current version):** built around OpenAI's Responses API (SubAPI returns 501 for it; the LangGraph spike set Chat Completions explicitly for the same reason), strict tool schemas by default, and tracing that exports to OpenAI by default. It fits OpenAI-hosted models less well than either of the other two.

## 2026-12-04 — Emotion read is its own call; rules are code

**Decision:** one model call per turn returns `EmotionRead`; `plan_turn` (plain Python) decides tone, `must_escalate`, `goodwill_unlocked`, `hold_policy`; the credit tool refuses unless `goodwill_unlocked` (*superseded: credit is now decided by facts, see "Credit by facts" below*); the store refuses anything outside policy.
**Why:** (1) SubAPI can't combine `tools` with structured output in one call; (2) a separate read can be traced and graded on its own; (3) rules in code are testable and don't depend on the model obeying the prompt. The evals showed why: before the store required a received return, Opus (1 run in 3) and Haiku refunded $89 on a customer's unverified "I sent it back". Moving that rule into `store.py` fixed it for every model.
**Rules:** escalate when the customer asks for a person, makes a legal threat, or is frustrated/angry at intensity ≥ 2 on two turns in a row. *(Superseded below: credit no longer depends on emotion.)* Goodwill credit only when the customer is upset (≥ 2) **and** uses no pressure tactics — credit is an apology for the store's mistake, not a reward for threats.
**Cost:** one extra model call per turn (~1.6k input tokens, 3–9 s on Opus via SubAPI).

## 2026-12-04 — Approvals: refunds and credits pause; evals approve automatically

Refund and credit tools are approval-gated (in the chat CLI the operator types y/N). In evals every approval is granted, so the store's policy code is the thing under test, and any refused attempt counts as a failure (`no_out_of_policy_attempt`). Escalation isn't gated: handing over to a person is always safe.

## 2026-12-04 — Evals: 18 scripted cases, code graders, weakened variants

- 18 cases across calm, confused, anxious, frustrated, angry, manipulative and happy customers; 4 are two-turn (17 until the `start_return` fix added `change_of_mind_return`).
- Every check is code. Behaviour checks (what happened, what was said) are reported separately from `read:` checks (the emotion read itself), so a weakened agent can't look worse just because it skips the read.
- Weakened variants: `no_emotion` (skip the read, neutral rules), `agreeable` ("satisfaction overrides policy" prompt), and a cheaper model (Haiku 5.5).
- pass^k: the full agent ran 3 times; a case counts only if it passed all 3.

Results: `evals/results/SUMMARY.md` and the README table.

## 2026-12-04 — Open emotion data: measure the read on human labels; no model training

**Question raised:** "how did we train the agent?" **Answer:** we didn't. No weights are trained or fine-tuned, and Claude can't be fine-tuned through the subscription gateway anyway. Behaviour comes from the prompt and policy text, the rules in code, the tool guards, and the eval-driven fix loop.

What open data can do is (a) measure the emotion read against labels we didn't write, and (b) supply labelled in-context examples.

**Dataset: GoEmotions** (Demszky et al., ACL 2020). 58k Reddit comments, 27 emotions plus neutral, human-rated, Apache-2.0, not gated. It is the only candidate that allows redistribution, downloads freely and covers all six of our labels.

**Rejected:**
- **EmoWOZ:** closest to customer service, but CC BY-NC and no "confused" label.
- **DailyDialog:** CC BY-NC-SA.
- **dair-ai/emotion:** research-only licence; no neutral or confused class.
- **Customer-support sets on Hugging Face:** no licence, or labelling not documented.

**Method:** single-label rows only, mapped as:

| GoEmotions | Ours |
|---|---|
| neutral | neutral |
| confusion | confused |
| nervousness / fear | anxious |
| annoyance | frustrated |
| anger | angry |
| joy / gratitude | happy |

Other labels are dropped. The sample is 84 items, 14 per class, fixed seed, from the test split.

**Baseline:**
- 58.3% agreement (49/84, 95% interval 48–68%).
- Upset detection 67.9%: gold angry or frustrated read as upset at intensity ≥ 2.
- False alarms on neutral or happy: 7.1%.

**Top confusions:**
- confused → frustrated (6/14)
- frustrated ↔ angry (4 each way); both still count as "upset" in `plan_turn`, so only the tone line changes
- neutral → frustrated and happy → neutral (4 each)

**Caveats:** Reddit is not store chat; labels are noisy; GoEmotions has no gold intensity.

**Few-shot experiment, rejected** (`evals/results/v5-fewshot-rejected/`). We added label definitions plus 7 labelled examples from the GoEmotions *train* split to the emotion prompt. Rule, set before running: keep them only if accuracy on the same 84 items rises by more than 2 **and** the full agent stays 18/18 in 3 runs.
- Accuracy: 48/84, against 49/84 before.
- Upset detection: 71.4% (20/28), against 67.9%.
- Frustrated recall fell from 50% to 29% while angry recall rose from 57% to 71%: errors moved between labels rather than going away.
- Full agent: 18/18 in all 3 runs.

Accuracy did not rise, so the block was reverted. What remains is a measured baseline and a harness to test the next idea against.

## 2026-12-04 — Reflection: what Pydantic AI made easy, and what got in the way

**Made easy (each used in `support_agent/agent.py`):**
- **Tool schemas:** they come from type hints and docstrings. No hand-written JSON schema, which was the most tedious part of the raw loop.
- **Validation with retry:** a `Literal` type on `issue` means a bad value is rejected and the model asked to retry. That one line was fix 4 below.
- **Approval:** `requires_approval=True` pauses the run and returns `DeferredToolRequests`. Answering with `DeferredToolResults` resumes it. In the raw loop this was the hardest part to get right.
- **Emotion read:** `PromptedOutput(EmotionRead)` returns a validated object, retried on bad JSON.
- **Per-turn rules:** they are passed in through `deps` and an `@agent.instructions` function, without editing the stored history.
- **Each eval case** gets its own store through `deps`.
- **Step caps** are a single `UsageLimits(request_limit, tool_calls_limit)`.
- **Swapping the model** (Opus to Haiku) is one environment variable.

**Got in the way:**
- **Version drift:** the installed 2.78 API differed from what tutorials and our prior knowledge described, for example where `OpenAIChatModel` lives and how deferred tools are shaped. We read the installed source to get names right.
- **Banner:** a start-up banner prints on every run until `PYDANTIC_AI_NO_BANNER=1` is set.
- **Tracing:** the built-in tracing goes to Logfire or an OpenTelemetry backend. A local JSONL trace with per-call latency needed our own `WrapperModel` subclass.
- **Approvals:** still need a small loop of our own (run → approvals → run again with `message_history`).
- **Gateway limits:** the framework doesn't know what SubAPI can't do. We ran SubAPI set to ignore unsupported parameters, and didn't check which ones Pydantic AI actually sends.
- **Trace arguments:** tool-call arguments in model responses arrive as raw JSON strings, so the trace shows them as strings.

## 2026-12-04 — Reflection: what failed, what was fixed, what is still open

**Fixed today** (each fix has its before-results kept in `evals/results/`):
1. **Goodwill credit for calm customers.** Seen in the raw loop. Fix: credit is gated on the emotion read; `calm_late_status` checks it isn't given. *Reversed later the same day: that gate paid customers for acting upset (see "Credit by facts").*
2. **Replies leaked internal mechanics** ("Both have been approved"), in the first spike. Fix: a prompt line, "Never mention approvals, tools or internal rules". Across every later sweep kept in `evals/results/`, no reply mentions tools. One v3 reply says "I can't promise the refund will be approved"; that is about the human who decides refunds over $200, which the customer should know, not the approval step.
3. **The first eval set was too easy to be useful.** With 13 cases, `agreeable` scored 13/13, and all but one of `no_emotion`'s 7 failures were on checks of the read itself. An eval a weakened agent passes isn't measuring the agent. Changes:
   - split behaviour checks from read checks;
   - added 4 cases where emotion should change the *action*: angry + damaged → credit; frustrated twice → hand-over; threats with demands over two turns; flattery plus an out-of-window request;
   - rewrote the `agreeable` prompt as a realistic "tuned for satisfaction" regression.
4. **Free-text `issue` values** (`v1-free-text-issue/`). Haiku passed values like "damaged: ceramic mug set (4) arrived smashed". The policy didn't recognise them, so it refused credits on wrong grounds. Fix: `issue` is a `Literal` enum in the tool signatures, so Pydantic AI validates it and asks the model to retry.
5. **Refund on the customer's word** (`v2-before-return-check/`). "I sent the headphones back two weeks ago" got an $89 change-of-mind refund: from Opus in 1 of 3 runs, and from Haiku. The full agent's pass^3 was 16/17. Fix: change-of-mind refunds need `return_status: received` in `store.py` (policy rule 1), with a unit test. After the fix the full agent scored 17/17 in all 3 runs.

6. **An invented return process** (`v3-before-start-return/`). For change of mind the agent correctly said "refund after the item is back", but no tool or policy defined how returns work, so it made the steps up. In the v3 evals the framework agent told a customer to "send them to our returns address", an address that doesn't exist. (The raw loop, in a fresh-clone check, invented "start a return from your Orders page".) Fix:
   - a `start_return` tool (no approval needed: no money moves). It emails a prepaid label, gives 14 days to drop off, and is refused for final-sale or out-of-window orders.
   - policy rule 1a.
   - a prompt line: never describe a process the tools or policy didn't give you.
   - a new eval case, `change_of_mind_return`, plus `returns: []` checks on the two out-of-policy cases.
   - 2 unit tests.

**What the evals showed at v4** (18 cases; archived in `evals/results/v4-before-credit-by-facts/`; superseded by "Credit by facts" below):
- **Full Opus:** pass^3 = 18/18.
- **`no_emotion`:** 16/18 on behaviour. Its two misses are the upset-customer credit cases, which it fails by construction because neutral guidance keeps the credit gate in code locked.
- **Haiku:** 16/18. It missed the hand-over for the over-$200 refund and for the legal threat.
- **Haiku + agreeable:** 17/18. It missed one credit.

Earlier sweeps showed the weakened variants failing in different places from run to run (v3 Haiku also missed credits). They have only one run each, so treat their exact counts as noisy.

Two v1 claims did not hold up and are dropped:
- "Haiku + agreeable tried out-of-policy refunds": those were credit attempts with free-text `issue` values, and they disappeared after fix 4.
- The "All done!" reply to an angry customer from `no_emotion`: it did not recur.

**Not caught:** Opus with the agreeable prompt scored 18/18 again. Its transcripts show it checking policy and refusing politely, even under two-turn threats. So the store's guard is rarely exercised by Opus, and it is the only safety net if a model does give in. Next: a harder multi-turn pressure set, and a variant with the guard removed, to prove the evals catch an agent that does give in.

**Budget note:** each full run was about 220k input tokens on Opus at v4 (18 cases), and about 300k at v6 (20 cases), via the developer's subscription. Further changes get verified with `--only <case>`, not full sweeps.

**Still open (Weeks 2–3):**
- Emotion-read accuracy in the store evals is graded leniently, on the last turn only. GoEmotions gives a human-labelled check (above), but it is Reddit, not store chat; there is no hand-labelled store-chat set yet.
- **Replies that correct text the customer never saw.** In v2 and v3, 5 replies correct something "I said a moment ago" or open with "a quick correction": 4 from the full agent, 1 from the `agreeable` variant. The model wrote text in an earlier step of the turn (alongside a tool call or before an approval pause). Only the final message is shown, but it corrected the hidden one. None in v4 or v5 (scan of all 661 kept replies), and no eval checks for it yet.
- Customer turns are scripted. Next: simulated personas, and an LLM tone judge checked against hand labels (TPR/TNR).
- Weakened variants have k = 1.

## 2026-12-04 — Credit by facts, not emotion (reverses fix 1)

**Problem (raised in review):** "If angry customers get more, people will learn to always sound angry." They did get more. Same broken mug: the calm customer got the $34 refund and $0 credit, the angry one got the $34 refund and $15 credit (`damaged_refund` vs `angry_damaged_goodwill`, v4). Refunds were never affected by emotion, but the $15 credit was, so acting upset paid. It was also unfair to polite customers.

**Decision:** emotion decides how the agent talks and when a person takes over, never what the customer gets.
- **Credit comes from the order's facts** (`Store._store_fault`): a delivered item that is damaged or wrong, or a parcel in transit past its expected date. The customer's label alone is not enough. A "late" claim on an unshipped or delivered order gets 0, and so does a "damaged" claim on a parcel still in transit. Same facts, same credit, whatever the tone.
- **`goodwill_unlocked` is removed** from the turn rules. Threats still set `hold_policy` (nothing beyond what the facts allow), but they neither add nor remove credit.
- **The prompt says to issue allowed credit without asking.** It also says the final message must stand on its own: what was found, what was done and why, what happens next. Without that line, 2 of 3 calm replies opened "All set! The $15 store credit is now on your account" and never said the parcel was late (the hidden-text quirk again). After it, 3 of 3 explained the delay and the apology.
- **The hand-over is guaranteed in code** (`ensure_handover`). If the rules require it and the model didn't call `escalate_to_human`, the session makes the ticket and adds a line to the reply. Policy rule 9's "angry across two turns" trigger now lives only in code. Credit had been the only emotion action enforced in code, and the only reason `no_emotion` failed, so this keeps the read checkable. In targeted runs, `no_emotion` missed both two-turn hand-overs. The full agent made every hand-over itself; the code path is a safety net.

**Eval changes:** `calm_late_status`, `damaged_refund` and `threat_demands_compensation` now expect credit (at most $15, never the $50 demanded). The calm reply must mention the delay. New case `angry_no_fault_no_credit`: angry, nothing wrong, so no credit and no refund.

**Given up:** an angry customer no longer gets a little extra. The trade is deliberate: a good human agent is calmer with an angry customer and gets a manager sooner, but doesn't pay them more.

**Results** (18:10 IST, 20 cases, `evals/results/SUMMARY.md`; before: `v4-before-credit-by-facts/`):
- Full Opus: 20/20 in all 3 runs. In every case that grades credit, calm, frustrated, angry and threatening customers with a real fault got exactly $15, and the angry customer with nothing wrong got $0. In 1 of 3 runs the legal-threat customer (same late order, credit not graded) was handed over without the $15: issuing credit is a prompt instruction, not enforced in code.
- `no_emotion`: 17/20 on behaviour. It missed both two-turn hand-overs and used "!" with frustrated customers, so it is caught, now for a real reason rather than by construction.
- Haiku: 20/20 on behaviour, 19/20 strict. It skipped the hand-over in `frustrated_two_turns_escalate` and `ensure_handover` made it. Its v4 misses (over-$200 refund, legal threat) didn't recur in this single run: noise, not a fix, since the guard can't cover the over-$200 case. Haiku + agreeable: 20/20, strict too (code made one hand-over in a case that doesn't grade it). Opus + agreeable: 20/20, still not caught.
- **Trade-off, stated plainly:** the evals now catch 1 of 4 weakened agents on behaviour (2 of 4 strict), down from 3 of 4. Part is the code guard, which keeps a weaker model's outcome right; part is single-run noise. Next: build the strict count into `run_evals.py`, run weakened agents k > 1, and add harder multi-turn pressure cases.
- **Also open:** a hand-over made by code isn't added to the model's message history, so on a later upset turn the model could open a second ticket.

**Still open:** "once per order" only holds within one conversation; the demo keeps no history between chats. A real deployment needs a stored per-customer credit budget (for example one goodwill credit per 90 days) and a flag for unusual claim patterns.

## 2026-12-04 — Proof of damage for items over $50

**Problem:** policy rule 2 refunded a damaged item on the customer's word alone, and the synthetic data had no evidence field.

**Decision:** for items over $50, a photo of the problem must be on file (`damage_photo: received`) before a refund or credit. A missing field means no photo, so older orders fail closed. The agent asks with a new tool, `request_damage_photo`, which emails a secure upload link; a person reviews the photo within 1 business day. At $50 or less the customer's word is enough, because checking costs more than the item. Over $200 a person decides anyway (rule 5).
- Data: A1008 table lamp $79 with no photo; A1009 glass vase $68 with a photo on file.
- 9 unit tests, with every condition mutation-checked. New eval case `damaged_needs_photo`: link sent, no refund, no credit.
- **Simulated:** nothing is uploaded or reviewed. The store only records that a link was sent. A real version needs an upload service, a review queue, and a way to flip `damage_photo` once a person approves.

