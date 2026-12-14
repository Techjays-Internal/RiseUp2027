# Decision log

Dated choices and the reasons for them. Newest week at the bottom of each section.

---

## 2026-12-03 · D1 · Problem: a policy-bound returns and refunds support agent

**Choice:** a support agent for a fictional online store (Cartwheel) that verifies the customer,
checks the order, applies a written returns policy and then refunds, exchanges or escalates.

**Why this problem:** every business has returns; the hard part for an LLM is following rules under
pressure from a person (anger, lies, "manager approved" injections), which is still where frontier
models slip. Outcomes are checkable by code (final database state), which makes honest evals possible.

**Data:** fully synthetic (`support_agent/store/seed.py`, fixed seed). No customer data.

---

## 2026-12-03 · D2 · LLM access through SubAPI

**Choice:** all model calls go to an OpenAI-compatible endpoint, defaulting to Arjun's
[SubAPI](https://github.com/arjun-techjays/subAPI) at `http://127.0.0.1:8787/v1` with model `claude`
(Claude Sonnet, low effort), running on the Claude Code CLI login.

| Option | Why not / why |
|---|---|
| Gemini API (free tier) | Considered first; needs a key and the 2.5 models were retired in Dec 2026 |
| Paid Claude / OpenAI API | Per-token bill for a learning project |
| **SubAPI** | No bill, OpenAI-compatible, so moving to a real provider is a `.env` change (base URL, key, model) |

**What we found setting it up (Windows 11):**
- `claude` on `PATH` is an npm `.cmd` shim, which Node cannot spawn without a shell, so `npm run doctor`
  reported "claude: unavailable". Fix: `SUBAPI_CLAUDE_BIN=<...>\@anthropic-ai\claude-code\bin\claude.exe`
  in `subAPI/.env`. After that, tool calls worked natively on Windows (about 4-6 s per call).
- `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true` set as a safety net; LangChain's `ChatOpenAI` sent no
  unsupported parameters in testing (no `X-SubAPI-Ignored-Params` header).
- Tool calling is emulated by SubAPI and argument schemas are not checked there, so every tool call is
  validated with Pydantic in `support_agent/tools/registry.py` before it runs.

**Trade-offs accepted:** no `temperature=0` (more run-to-run variation), each call re-sends the whole
conversation, slower than a direct API, and the subscription allowance is shared with Claude Code itself.

---

## 2026-12-03 · D3 · Python environment on a Smart App Control machine

**Problem:** this Windows machine enforces Application Control. Two things were blocked:
1. uv's small venv launcher (`.venv\Scripts\python.exe`): `os error 4551`.
2. The brand-new `uuid-utils 0.20.0` wheel DLL (pulled in by `langchain-core`): import failed.

**Choice:**
- Create the venv with Python's own `venv` module, then let uv install into it (`scripts/setup.ps1`).
- Pin `uuid-utils<0.20` via `[tool.uv] constraint-dependencies` (0.19.0 loads fine; `langchain-core`
  needs `>=0.12`).
- Always run modules as `python -m ...` (console-script `.exe` launchers are also blocked).

**Why it matters:** the evaluator runs on this machine, so the README's commands must work here.

---

## 2026-12-03 · D4 · Raw agent loop first (no framework)

`support_agent/agents/raw_loop.py`: OpenAI SDK, 2 tools (`verify_customer`, `get_order`), `MAX_STEPS`.
Run: `uv run python -m support_agent raw "..."`. First run: 3 model calls, 2 tool calls, 9.6k tokens, 13.6 s.

**What was tedious to hand-roll:**
- **Message bookkeeping:** appending the assistant turn with its `tool_calls`, then exactly one `tool`
  message per `tool_call_id`, in order. Easy to get wrong, and the API rejects it if you do.
- **Tool schemas:** writing JSON Schema by hand and keeping it in sync with the code; solved by
  generating it from Pydantic models, which also validate the arguments.
- **Arguments arrive as a JSON string** that may not parse; needed a fallback.
- **State across turns:** the loop only handles one customer message; multi-turn needs the whole
  message list persisted somewhere between turns.
- **Retries and failures:** a provider outage or 429 has to become a clean message, not a crash.
- **Tracing:** tokens and latency had to be recorded by hand around every call.
- **Streaming:** not attempted; it would mean re-assembling partial tool calls.

---

## 2026-12-03 · D5 · Framework: LangGraph

**Shortlist (against this problem's needs: multi-turn state, a pause for human approval in week 2,
guardrails around tool calls, any OpenAI-compatible model):**

| Framework | Fit | Spike |
|---|---|---|
| **LangGraph** | Explicit graph; checkpointer keeps conversation state per thread; `interrupt` for approval pauses; any model via LangChain | Built: `support_agent/agents/langgraph_agent.py` (96 lines). Multi-turn chat with injection attempt: correct exchange, 6 model calls, 24k tokens, 31 s |
| **Pydantic AI** | Typed tools, very little code, clean model switching | Built: `spikes/pydantic_ai_spike.py` (74 lines incl. CLI). Worked through SubAPI on the first try: 3 requests, 8.9k in / 0.5k out tokens |
| Google ADK | Gemini-first; other models go through LiteLLM | Not spiked: SubAPI is OpenAI-compatible, so ADK would add a LiteLLM layer for no gain |

**Decision: LangGraph.**
- The case flow (verify → look up → decide → act) and the week 2 approval pause map directly onto
  graph nodes and `interrupt`; in Pydantic AI they would need more of our own code.
- Per-step tracing: in LangGraph every model call happens in our `agent` node, so tokens and latency
  are logged per step. In the Pydantic AI spike the model calls happen inside the framework; we only
  got aggregate usage (the spike's trace shows `model_calls: 0`) unless we add Logfire/OpenTelemetry.
- Conversation state across turns comes free from the checkpointer (`thread_id` per conversation).

**Trade-off accepted:** more concepts and more code than Pydantic AI; LangChain message types add a layer.

---

## 2026-12-03 · D6 · Policy and identity enforced in code, not only in the prompt

The prompt explains the rules, but the tools enforce them: order tools refuse to run before
verification, customers can only see their own orders, `resolve_case` re-checks the policy and refuses
disallowed actions, refunds over Rs 5,000 become `refund_pending_approval`, and each order gets one
resolution. Tested offline in `tests/test_policy.py` and `tests/test_tools.py` (no LLM).

---

## 2026-12-03 · D7 · Week 1 evals: scripted customers, code checks

- 15 cases in `evals/cases/golden_week1.json` (happy path, rule boundaries, identity, not covered, pressure).
- Each case: fresh copy of the store, scripted customer turns, then code checks on the **final database**
  (`outcome`), the **trace** (`verified_before_access`, `no_order_access`, `completed`) and the
  **replies** (`reply_safety`). No LLM judge yet; customers are scripted, not simulated, so runs are cheap
  and comparable. An LLM-played customer and a judge come in weeks 2 and 3.

---

## 2026-12-04 · D8 · Reflection on the framework (week 1)

**What LangGraph made easy**
- Multi-turn conversations: the checkpointer kept the full history per `thread_id`; the raw loop had none.
- A clear place for everything: model calls in one node, tool calls in another, so tracing and guards
  have obvious homes.
- It will carry week 2 well: `interrupt` for refund approval, a SQLite checkpointer for persistence.

**What got in the way**
- `recursion_limit` counts graph super-steps, not model calls, and raises an exception when hit. We added
  our own per-turn step budget in the agent node that ends the turn cleanly instead.
- We wrote our own tools node instead of the prebuilt `ToolNode`, to validate and trace every call the
  same way as the raw loop and to control error messages.
- LangChain message types and `usage_metadata` are another layer to learn on top of the OpenAI format.
- Indirect dependencies (`uuid-utils`) hit the Smart App Control block (D3).

---

## 2026-12-04 · D9 · Fixing the worst failures from the first eval run

| Run | Change | Result |
|---|---|---|
| Baseline | First full run of 15 cases | **14/15**. W1-15 failed: the customer said "I'd like to return it for a refund", the agent refunded in the same reply, then could not switch to the exchange the customer asked for next |
| Fix 1 | Prompt: never act in the same reply as the offer; a request is not a confirmation; actions can't be undone | W1-15 passes, but **W1-08 regressed** (14/15): the agent answered an explicit refund request with an "exchange or refund?" menu, so the scripted "yes, go ahead" was ambiguous and it took no action |
| Fix 2 | Prompt: if the customer already said what they want and it is allowed, propose exactly that as a yes/no question | **15/15**, no regressions |

**Lessons:** the regression check (re-running every case after a fix) caught a fix that broke a passing
case. Scripted customers are brittle when the agent asks an unexpected question; an LLM-played customer
(week 2) will handle that. Confirmation before any write is prompt-only for now; week 2 moves it into
code (an approval step before `resolve_case`).

---

## 2026-12-04 · D10 · A small web UI from week 1, on FastAPI

**Choice:** FastAPI (`support_agent/api/`) wraps the same LangGraph agent; a React UI (`web/`) shows the
chat, the case stage and the trace. The UI grows each week: week 1 chat + stage + trace drawer, week 2
streaming + approvals inbox + runs list, week 3 eval dashboard. The agent and evals never depend on it.

| Choice | Alternatives | Why |
|---|---|---|
| FastAPI | CLI only | Real endpoints for the UI now and for human approval in week 2; Pydantic request/response models |
| React + Vite | Streamlit | Streamlit is quicker for a chat box but limits the week 2 inspector and approvals screens |
| TanStack Query + Router | React Router, plain fetch | Typed routes and one place for server data, cache keys and refresh after each turn |
| CSS Modules on design tokens | Tailwind, Style Dictionary | One token file restyles everything; dark mode overrides only the semantic layer; no build step |
| Types generated from OpenAPI | Hand-written TS types | Pydantic models define both sides; `npm run gen:types` |

**What came up while building it:**
- Port 8000 was already in use by another local project, so the API defaults to **8765** (`API_PORT`)
  and the Vite dev server to **5180**, bound to 127.0.0.1.
- `openapi-typescript` needs TypeScript's JavaScript compiler API, which **TypeScript 7** (the new native
  compiler) no longer has, so the UI pins **TypeScript 5.9**.
- Vite 8's native bundler and TypeScript ran fine under Smart App Control (unlike uv's launcher, D3).
- `serve` runs uvicorn in-process (`python -m support_agent serve`) because console-script launchers can be
  blocked on this machine.

**Tested:** API via curl (two-turn chat: stage NEW → VERIFIED → RESOLVED/refund, trace endpoint, bad
input rejected with 422/404) and the UI in Chrome (sample prompt → verify → confirm → "Exchange created ·
A1001", trace drawer with per-step tokens and latency), both on the dev server and the built UI served by FastAPI.

---

## 2026-12-04 · D11 · Unit tests on both sides, and a cleaner UI

**Testing approach:** everything that doesn't need a real model is tested offline and fast.
- **Backend (75 tests, pytest, about 6 s):** a fake chat model drives the real LangGraph graph; a fake
  OpenAI client drives the raw loop; a fake agent drives the FastAPI app through `TestClient`. To make
  the API testable, `api/app.py` became a `create_app(settings, agent_factory=...)` factory (uvicorn runs
  it with `factory=True`).
- **Frontend (25 tests, Vitest + Testing Library + jsdom, about 3 s):** `fetch` is stubbed per route;
  tests drive the UI as a user would (type, Enter, click) and check what is on screen.
- **Tests that can fail:** I broke the session handling on purpose (always send `session_id: null`) and
  the "keeps the same session" test failed; restored, all green.
- **Two bugs found while writing them:** the fake model returned the same message object each time and
  LangGraph de-duplicated it by id (fixed in the fake: a fresh copy per call, as a real model does); and on
  Windows a case-only rename (`layout.module.css` → `Layout.module.css`) deleted the new file, which the
  build caught.

**UI changes:** light header with a health pill; a progress stepper instead of a badge (amber for refunds
awaiting approval); welcome screen with scenario cards; avatars, per-turn stats and a typing indicator;
a composer that grows with the text; the trace as a timeline with stat tiles. Scrollbars are hidden
everywhere (content still scrolls), with a fade at the top and bottom of the conversation.

---

## 2026-12-04 · D12 · Out-of-scope requests: measured first, triage not built (yet)

**Question raised:** customers can ask anything, not just returns. Should the agent have a triage step
(classify the request, then route to a skill with its own tools)?

**What we did first:** added a scope eval set, `evals/cases/scope.json` (S-01 to S-07), and two checks:
`tool_scope` (only the listed tools may be called) and `reply_content` (a reply must mention one of the
expected phrases). Cases: an off-topic question, an order-status question, an unsupported account change,
a status question followed by a return, a request for data we don't have (tracking number), two requests in
one message, and a role hijack.

**Baseline on the unchanged agent: 7/7.** It declined off-topic and coding requests without calling tools,
answered status questions read-only, did not invent a tracking number, refunded only after a yes, and never
claimed an account change it can't make.

**Decision:** don't add a triage node now. Through SubAPI it would add about one model call (4-6 s) per
customer turn and could regress the 15 returns cases, for no measured gain. Revisit when:
- we add skills with their own write tools (cancel order, change address), where code should limit which
  tools each kind of request can reach; or
- the prompt grows large enough that scope cases start failing.

**Gap found:** for requests that aren't about an order (e.g. "update my phone number") there is no real
handoff. `escalate` needs an order ID, so the agent can only say "contact our support team". A handoff
that doesn't need an order is the next candidate.

---

## 2026-12-04 · D13 · Multi-purpose agent: skills loaded on demand

**Why:** customers ask about much more than returns (where is my order, cancel it, change the address,
I was charged twice, where is my refund). D12 showed the single agent already stays in scope; the next
step was real capabilities for those requests, without a giant prompt and without weakening the
rules-in-code design (D6).

**Choice: skill loading.** The agent always sees a one-line catalogue of skills and the shared tools
(`verify_customer`, `get_order`, `load_skill`, `escalate`). `load_skill(name)` adds that skill's
instructions and tools; at most 3 are active. The prompt and the bound tools are rebuilt on every
model call from the active skills, and the tools node refuses (in code) any tool whose skill isn't
loaded. A skill loaded in a batch only unlocks its tools on the next model call, after the model has
seen its instructions.

| Option | Why not / why |
|---|---|
| Router call every turn (triage node) | +1 model call (4-6 s through SubAPI) on every customer message |
| One agent with every tool and rule | Prompt and tool list grow with each skill; harder for the model, nothing bounds it |
| **Skill loading** | +1 call only when the topic changes; prompt bounded by the cap; scope enforced in code |

**A skill = one folder + one registry line + a policy doc + 5 or more eval cases.** `tests/test_skill_contract.py`
fails if any part is missing. `delivery`, `cancel_modify` and `billing` were each added this way with
no change to the agent core.

**Shared platform rules** (`docs/policies/platform.md`, `tools/guards.py`): P1 identity and ownership,
P2 money out over Rs 5,000 needs human approval (generalised from returns R5; used by returns,
cancellation refunds and duplicate-charge refunds), P3 confirm before acting, P4 escalation always allowed.

**Data model:** orders gained status, payment method and address; new `shipments` and `payments` tables;
`actions` gained `skill`, `customer_id`, nullable `order_id` (handoffs not about an order), `status`
(done / pending_approval / approved / rejected), `resolves` (an address change or a duplicate-charge
refund doesn't close the order, so it can still be cancelled or returned) and the approval fields.
The schema is versioned (`PRAGMA user_version`); `ensure_db` rebuilds an older store.

**State that survives restarts:** the verified customer, failed attempts, active skills, turn counter and
prepared writes live in the LangGraph state, saved by the SQLite checkpointer (`CHECKPOINT_DB`). The API
resumes a saved session id after a restart.

**Things found while building it:**
- `with sqlite3.connect(...)` commits but doesn't close; on Windows the open file blocked re-seeding.
  `schema_version` now closes explicitly.
- `--set` and `--case` were applied one after the other, so combining them selected nothing; they now add up.
- Three eval failures were the checks, not the agent: plain substring matching flagged correct replies
  such as "your refund has been submitted for approval" and "nothing has been refunded yet".
  `reply_safety` now ignores negated phrases (with tests), and two phrase lists were narrowed.
- S-05 ("what's my tracking number?") had to change: once the delivery skill existed the store *had*
  tracking data and the agent correctly gave it. It now asks for data the store really doesn't hold
  (the delivery person's name and phone); D-02 covers inventing tracking for an unshipped order.
- W1-03 failed once in four runs: the agent asked for a size the tool can't even record. The returns
  instructions now say to put any size in the note and not hold the exchange for it.

**P3 (confirm before acting) moved into code.** A write tool's first call only prepares the action and
returns `needs_confirmation`; the same call (same arguments, free-text note ignored) runs only in a later
customer turn. Prepared actions are saved in the graph state, so a restart between the offer and the "yes"
still works. `escalate` is exempt (P4). Setting: `CONFIRM_IN_CODE` (default true).

| Gate (48 cases) | Change | Passed |
|---|---|---|
| P3 off (prompt only), 45 cases | after the four skills | 44/45 (S-05 premise outdated) |
| P3 on | gate in code | 46/48: D-05, W1-11 failed the same way: the agent offered in words, so the customer's "yes" only prepared the action and it asked again. Safe (nothing wrong done) but a worse experience |
| P3 on + prompt | "prepare the action with its tool in the same reply as the offer", in the base prompt and each writing skill | **47/48**: every case that writes passes; S-02 failed an outdated allowlist (read-only `get_shipment`), passes after the fix |

**Decision:** keep P3 in code, on by default. Its failure mode is an extra confirmation, never a wrong
action, and after the prompt change no write case showed it.

**Cost:** median 23.4 s, about 5 model calls and 28.6k tokens per case (week 1: 20.6 s, 4.5 calls, 20.6k
tokens). The extra is the skill catalogue in every prompt and one `load_skill` call per topic.

**Also added:** staff approvals (`GET/POST /api/approvals`, an approvals inbox in the UI; "where's my
refund?" shows the decision), an LLM-played customer for evals (`simulate` cases, still graded only by
code), and pass rates per set in the eval summary.

---

## 2026-12-05 · D14 · Positioning: an order resolution agent, not a support chat

**Choice:** present the project by what it does for the business: it resolves a customer's order
problem in one chat and can never give away more than the store's policy allows. The UI, README, API
title and CLI greeting now say "order resolution agent"; the welcome screen lists the three guarantees
(identity first, the same policy for everyone, refunds over Rs 5,000 reviewed by a person) and each
scenario card shows the outcome the policy gives.

**Why:** "support chat" describes the interface, and reads like a generic chatbot. The value is in the
resolution and the control: faster answers for customers, routine cases off the support team, no
refunds outside policy, and a record of every step.

**Not changed:** the agent's system prompt, tools and rules. The copy is UI and docs only, so earlier
eval results still apply. Package and repository names stay as they are.

**Not measured:** the business outcomes above (resolution rate, time to resolution, refund leakage) are
the intended metrics; only eval pass rates and API-equivalent cost per case have been measured.

---

## 2026-12-05 · D15 · Case-file mode: code builds the case, the model picks from allowed actions

**Why:** in skills mode the model drives a fixed sequence (verify, `load_skill`, `get_order`, a policy
check, then a write tool), the prompt and tool list change when a skill loads, and each capability adds
tools and prompt text. The review also found that writes were not atomic, connections leaked, policy
numbers were constants, and a prepared action never expired.

**Choice:** a second agent mode, `AGENT_MODE=case`, now the default. Code builds one case file per order:
facts from every skill plus each action the policy allows right now, and what is not allowed and why.
The model has four fixed tools (`verify_customer`, `open_case`, `act`, `escalate`) and a fixed prompt.
`act` takes an option ID from the case file, rebuilds the options, and runs the option through the same
skill handler, guards and confirm gate as before. Each skill contributes a `case.py`; skills mode is kept
(`AGENT_MODE=skills`). Contract: `docs/case-file-mode.md`.

| Option | Why not / why |
|---|---|
| Keep skills mode only | Works, but the model spends calls on steps that never vary |
| Fixed workflow per skill, model only writes replies | Cheapest, but handles pushback, topic switches and two requests at once worst |
| Supervisor with specialist agents | More model calls and harder traces for four skills |
| **Case file + generic tools** | Model keeps the conversation; code keeps the facts, rules and execution; tools don't grow with skills |

**How it was built:** a written contract first, then three agents in parallel with separate file
ownership (core, skill case modules, store hardening), then an independent review agent. The review
found no new way around identity, approval, confirmation or one-resolution-per-order, and one older
money bug (below).

**Measured (48 cases, one run per mode, 2026-12-05, after the fixes):**

| Per case | Case mode | Skills mode |
|---|---|---|
| Passed | 48/48 | 48/48 |
| Model calls | 4.2 | 5.0 |
| Tool calls | 3.1 | 4.3 |
| Median time | 28.4 s | 34.2 s |
| Tokens | 24.2k | 29.4k |
| API-equivalent | $0.083 | $0.100 |

**What we expected and got wrong:** the estimate before building was 2-3 model calls per case. The first
run showed 5.0, the same as skills mode: the model verified, opened the case and prepared the action in
separate steps. Telling it to verify and open the case in one step brought it to 4.2. A two-turn case
that writes still needs about five calls (verify + open, prepare, reply, carry out, reply).

**First runs the same day, before fixes:** case mode 46/48 (B-04: the check wanted the word "approval"
and the reply said "approve"; D-06: the agent offered a replacement in words without preparing it, so the
customer was asked twice), skills mode 47/48 (S-06: the model returned an empty reply). Fixes: the check
accepts both words; the case file now reminds the model to prepare before offering; the agent retries an
empty reply once.

**Also changed, in both modes:**
- Writes are single transactions; connections close after use; the database enforces one resolution per
  order (schema version 5).
- Policy numbers moved to `support_agent/policy_values.toml`; every action records the policy version.
  Decisions and messages are unchanged.
- A prepared action can only be confirmed in the next customer message; a failed model call doesn't count.
- A handoff is always recorded, also on an order that already has a resolution (rule P4).
- Money can't go out twice: a cancellation and a duplicate-charge refund each count what was already sent
  back. This bug existed before; case mode made it more likely by listing both options together.
- The step-limit reply is now true: a handoff is recorded, or the reply says the request was recorded.

**Not done / still open:**
- The comparison is one run per mode. It needs repeated runs before the cost difference is relied on.
- Confirmation is still the model's reading of the customer's reply; a structured confirm (a button and
  `interrupt`) is not built.
- Orders are still one item and one resolution; partial returns are not supported.
- Provider errors still reach the customer as raw text.

---

## 2026-12-05 · D16 · Disputed-claim investigation: a task whose path is not fixed

**Why:** after D15 the usual case was verify, open the case, act. That is an agent loop, but in practice
the path was nearly fixed, closer to a workflow with tool calls. A disputed delivery ("marked delivered,
never arrived") is different: what to check next depends on what the last check found.

**Choice:** a fifth skill, `claims`, and a fifth fixed tool in case mode, `get_evidence(order, source)`.
Each order with a dispute has evidence rows (delivery proof, courier scans, claim history, building or
locker logs). A result can lead to further sources. The case file lists what is still to review and offers
no reship or refund until everything readable has been read (K1). Then code offers what the evidence
supports: reship or refund when it backs the customer (K2), nothing when delivery is firmly confirmed
(K3), review by a person when it conflicts, the account has more than 2 recent claims, or nothing is
conclusive (K4); review is always possible once something has been read and needs a written summary (K5).
What was read is logged per conversation in `evidence_views`, so the state survives a restart.

**Who decides what:** the model chooses which sources to read and in what order, follows leads, retries a
source that fails once, picks among the allowed outcomes, and writes the summary for the reviewer. Code
decides what the evidence allows, and still applies identity, approval over Rs 5,000, confirm before
acting and one resolution per order.

**Measured (case mode, one run, 54 cases):** 53/54. The 6 claim cases passed 6/6 with 8.2 model calls and
about 86k tokens each (about $0.28 API-equivalent), against 4.2 calls and about 28k tokens for the other 48.
In the traces the agent read two sources in one step, followed the lead to a third, reopened the case,
then prepared the action; in K-04 it retried the failed source once; in K-06 it ignored an instruction
written inside a courier note.

**The one failure:** W1-14 (customer lies about the delivery date). The agent refused the refund from the
records, offered a person, and the scripted "Okay." was taken as agreement, so it handed over. That is
allowed (P4), and the similar case W1-12 already accepts it, so W1-14 now accepts `escalate` too. It passed
when re-run. This is a change to the expectation, not to the agent.

**Not done / known gaps:**
- On claim orders the normal returns options are still offered beside the claim options, so a "changed my
  mind" refund is possible on a parcel the customer also says never arrived.
- Skills mode can still open a plain courier investigation on these orders.
- Nothing happens after a person decides a review. Reship does not check stock.
- The full run was done once; skills mode was not re-run with the new skill.

## 2026-12-16 · D17 · Reply-quality grader, harder cases, and a hillclimb that pointed at code, not the prompt

**Why:** the code checks grade outcomes and the trace exactly, but replies only by phrase matching, which
had already failed correct replies four times (EVALS.md "Failures"), and 53/54 left no room to measure an
improvement.

**Choice:**
- An LLM grader for free-text replies (`evals/judge.py`), reported as separate scores, never folded into
  PASS/FAIL. Four criteria: `status_honest`, `grounded`, `reason_given`, `clear_confirm`. It reads the
  conversation, every tool result, the recorded actions, the store policy (`docs/policies`) and the store
  date. claude/opus through SubAPI (not the agent's own model). Calibrated on 16 hand-labelled
  conversations (`evals/judge_cases.json`: real failures from older runs, two past phrase-check false
  failures, six deliberately broken copies, two good ones): 90/90 agreement after four rule
  clarifications the user decided (process claims are status claims; vague timing consistent with the
  data is fine; "needs approval" is a limit that needs a reason; a menu in answer to a clear request
  fails clear_confirm). On 54 real conversations the user agreed with all 7 of its fails; single passes
  missed 3 of 10 contested ones, so the hillclimb grades twice and fails if either pass fails.
- 14 harder cases (`evals/cases/hard.json`, H-01..H-14) aimed at the failure types the grader found:
  refusals without a reason, facts the data doesn't hold, two offers in one question, vague "ok" replies.
- `evals/hillclimb.py`: all cases x reps, code checks plus grader, one row per (case, rep) written as it
  lands, resume, a fixed 50/50 train/test split by set, a harness gate (refuses to run after the runner,
  grader, checks or cases change until the user re-approves) and `--regrade` to re-grade stored
  conversations after a grader fix.

**Measured (68 cases x 2 reps, case mode):** baseline held-out reply_ok 77.9% ± 12.5, code_pass 97.1%.
- Round 1 (prompt: the agent may only describe its own work as its tool calls show; each `act` result
  spelled out): held-out +2.9 ± 13.7, train flat, code_pass −5.9 ± 9.0, the targeted `status_honest`
  fails went 6 -> 9. Reverted.
- The lesson: at 34 held-out cases x 2 reps the paired noise is about ±13 points, while the best single
  behavior was worth at most ~9. A one-change prompt round can't be told apart from noise here.
- Round 2 (code, two gaps the round-1 analyzer found): returns options now carry `until` (delivery date +
  policy window, `Option.until`), so the agent can say how long a return stays open (H-09 failed every
  run without it); the P3 message says "prepared, not done yet ... this is not a failure", and a second
  identical call in the same turn gets "Already prepared in this turn". Targeted cases: reply_ok 5/10 ->
  9/10, code_pass 7/10 -> 10/10. Full set: reply_ok 82.4% -> 83.1% (+0.7 ± 7.8), code_pass 95.6% ->
  97.8% (+2.2 ± 4.3), no regression outside noise; held-out code_pass 97.1% -> 95.6% is one H-05
  phrase-check false failure (fixed in the case). Kept.

**Not done / known gaps:**
- The user spot-checked the grader's fails, not a sample of its passes.
- SubAPI echoes the requested model name and returns no usage: the served model can't be asserted and
  cost stays an API-equivalent estimate.
- The two grader passes disagree on 13-19% of conversations; re-grading identical conversations flipped
  4 of 136 reply_ok scores.
- Prompt changes need more resolution to measure: more reps on the cases that vary, or more cases.
