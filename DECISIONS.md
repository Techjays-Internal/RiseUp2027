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
