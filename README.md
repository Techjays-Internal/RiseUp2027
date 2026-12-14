# Nextday: know what your business needs tomorrow

_Rise Up 2027 · Engineering stream · Week 1 (agentic frameworks) and Week 2 (harness)_

Nextday is a business assistant for small Indian shops: one chat, with specialist agents behind it. It
forecasts what the shop will sell tomorrow, buys stock from a marketplace of seller agents at the lowest
price, and creates Instagram posts. The app lives in [`nextday/`](nextday/) and is built with Next.js 16 and
the **AWS Strands Agents TypeScript SDK**; every agent step is traced (JSONL per step and Arize Phoenix).
Week 1 focus: the **procurement agent**. Week 2: the **harness** around all agents. All data is synthetic.

![Nextday agent architecture: Next.js + AWS Strands](nextday/docs/agent-architecture.png)

## Where to find what

| Rubric item | Where |
| --- | --- |
| Problem statement, examples | [Problem statement](#problem-statement) below |
| Runs end to end | [`npm run agent -- procure`](#run-the-agent-one-command), with [recorded output](nextday/docs/sample-runs/procure-cafe.md) |
| Framework decision, architecture reflection, raw-loop notes | [`nextday/DECISIONS.md`](nextday/DECISIONS.md) (dated entries) |
| Raw loop | [`nextday/raw-loop/quote-loop.ts`](nextday/raw-loop/quote-loop.ts) (`npm run raw-loop`) |
| Tools | [`nextday/docs/TOOLS.md`](nextday/docs/TOOLS.md), including a recorded run's tool calls |
| Trace | [`nextday/docs/sample-runs/procure-cafe.trace.jsonl`](nextday/docs/sample-runs/procure-cafe.trace.jsonl), [Phoenix screenshot](nextday/docs/sample-runs/phoenix-procurement-trace.png) |
| Golden sets | [`nextday/evals/`](nextday/evals/): procurement, marketing, data analyst, onboarding, guardrails ([Evals](#evals)) |
| Week 2 harness | [`nextday/docs/HARNESS.md`](nextday/docs/HARNESS.md) and [Harness (Week 2)](#harness-week-2) |
| Failure analysis | [`nextday/docs/FAILURES.md`](nextday/docs/FAILURES.md): categories, counts, fixes, before/after |
| Results per category, cost and latency per run | [`nextday/docs/EVAL-REPORT.md`](nextday/docs/EVAL-REPORT.md) (`npm run eval:report`) |
| Tool robustness tests | [`nextday/tests/robustness.test.ts`](nextday/tests/robustness.test.ts) |

## Repository layout

| Path | What it is |
| --- | --- |
| `nextday/` | **The app**: Next.js + Strands agents, evals, tests, CLI, raw loop, docs. Paths in the sections below are relative to `nextday/`. |
| `docker-compose.yml`, `.env.example` | MongoDB, Phoenix, TimesFM and the sandbox image, shared by the app |
| `timesfm-service/` | TimesFM 2.5 forecasting API (FastAPI, CPU-only torch) behind `POST /forecast` |
| `sandbox/` | Locked-down Python image used by the data analyst's `run_python` |
| `backend/`, `frontend/`, `sample_data/` | The earlier Python (FastAPI + LangGraph) and React version, kept as the reference the app was ported from ([appendix](#appendix-earlier-python--react-version)) |

## Problem statement

**User.** Anbu runs _Anbu's Tea Stall_ in Chennai (a synthetic persona). Every week he restocks about ten
items (milk, sugar, tea and coffee powder, dal, oil, paper cups, besan…). Today he phones three wholesalers,
writes their prices on paper and splits the order by hand. It takes most of a morning and he still
overpays when one shop is cheap on milk and another on sugar.

**Task.** Anbu uploads his weekly purchase list (CSV). Nextday sends a buyer agent to every seller on the
marketplace at the same time; each seller is represented by its own sales agent that quotes only from that
seller's catalog. Nextday then buys every item at the lowest price, splitting quantities across sellers
when the cheapest one runs short, and places one order per seller.

**Definition of done** (each point is checked by the golden set in `evals/procurement/`):

1. Every seller with stock is asked for a quote; every quote line uses the catalog list price and never
   exceeds available stock (prices are filled in by code, not by the model).
2. Each item is bought from the cheapest seller first; the remainder goes to the next cheapest.
3. Look-alike products are never bought (_Milk Powder_ is not _Milk_, _Cardamom Tea_ is not _Cardamom_).
4. Items nobody can supply are reported as unfilled with a reason (`No seller quoted this item.` or
   `Not enough stock across sellers.`); nothing is invented.
5. One order per seller is placed with stock reserved atomically; the run ends `completed` with a
   one-paragraph rationale (total, saving against the average quoted price, unfilled count).
6. Each buyer agent sends at most 3 messages to a seller.

**Why one LLM call isn't enough.** The answer depends on data the model doesn't have and must not make up:
each seller's private catalog, live stock and prices. Matching _"Filter coffee powder"_ to _"Coffee Powder
Filter Blend 500 g"_ (and rejecting _"Biscuits Marie"_ for _"Basmati rice"_) needs a search tool and
judgement per seller. Quotes are a conversation between two parties with different data (a buyer agent and
a seller agent per shop), run in parallel. The final mix is arithmetic that must be exact and the orders
must reserve real stock, so those steps are deterministic code, not model output. That is a small
multi-agent system with tools, not a prompt.

### Examples (expected behaviour)

Sellers are the three synthetic shops in `sample_data/marketplace/` (Fresh Mart, City Wholesale,
Daily Needs Store).

| #        | Input                                                                                              | Expected behaviour                                                                                                                                                                              |
| -------- | -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1        | The full tea-stall list (`purchase_list_cafe.csv`, 9 items)                                        | Milk split City Wholesale 60 L + Fresh Mart 90 L; sugar, urad dal and oil from City Wholesale; besan from Daily Needs; coffee split Daily Needs 10 + Fresh Mart 20; cardamom unfilled; 3 orders |
| 2        | Sugar 40 kg                                                                                        | All 40 kg from City Wholesale at ₹44 (cheapest of 44/46/48); total ₹1,760                                                                                                                       |
| 3        | Milk 150 L                                                                                         | City Wholesale has only 60 L at ₹55, so 60 + 90 L from Fresh Mart at ₹58; total ₹8,520                                                                                                          |
| 4        | Cardamom 2 kg                                                                                      | No seller stocks it: no order, unfilled with "No seller quoted this item."                                                                                                                      |
| 5 (hard) | Milk 20 L + Cardamom 1 kg, where one seller sells _Milk Powder 500g_ (₹30) and _Cardamom Tea 250g_ | The cheaper look-alikes are rejected; milk comes from the dairy at ₹62; cardamom is unfilled                                                                                                    |

## Run the agent (one command)

Needs Node 22 and an OpenAI-compatible chat endpoint. No database, Docker or sign-up: sellers are loaded
from the sample CSVs into memory.

```bash
cd nextday
npm install
cp .env.example .env.local   # set OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL (only these are needed)
npm run agent -- procure     # defaults to sample_data/marketplace/purchase_list_cafe.csv
npm run agent -- procure my_list.csv --out docs/sample-runs/procure-cafe.md   # also save the output
```

It prints every step live (sellers found, each buyer ↔ seller message, quotes, the decision, the orders),
then the decision table, totals, and a trace summary (model calls, tool calls, tokens, latency). The full
per-step trace is written to `traces/procurement/<run-id>.jsonl`.

**Sample output** (recorded 2026-12-11 with the command above, unedited): the full live log is in
[`docs/sample-runs/procure-cafe.md`](nextday/docs/sample-runs/procure-cafe.md) and its per-step trace in
[`docs/sample-runs/procure-cafe.trace.jsonl`](nextday/docs/sample-runs/procure-cafe.trace.jsonl). The end of the output:

```text
## Decision
Compared quotes from 3 seller(s) and bought each item at the lowest price, splitting the order across 3 shop(s). Total 35,095.00, 755.83 (2%) less than paying the average quoted price. 1 item(s) couldn't be fully sourced.

| Item | Buy from | Product | Qty | Unit price | Line total |
| --- | --- | --- | --- | --- | --- |
| Milk | City Wholesale | Milk - Whole (1 litre) | 60 litre | Rs 55 | Rs 3,300 |
| Milk | Fresh Mart | Whole Milk 1L | 90 litre | Rs 58 | Rs 5,220 |
| Sugar | City Wholesale | Sugar (1 kg) | 40 kg | Rs 44 | Rs 1,760 |
| Tea powder 500g | City Wholesale | Tea Dust Premium 500g | 20 pack | Rs 229 | Rs 4,580 |
| Filter coffee powder | Daily Needs Store | Filter Coffee 500g | 10 pack | Rs 309 | Rs 3,090 |
| Filter coffee powder | Fresh Mart | Filter Coffee Powder 500g | 20 pack | Rs 320 | Rs 6,400 |
| Urad dal | City Wholesale | Urad Dal Whole 1 kg | 25 kg | Rs 129 | Rs 3,225 |
| Sunflower oil | City Wholesale | Refined Sunflower Oil 1 L | 20 bottle | Rs 149 | Rs 2,980 |
| Paper cups 150ml | City Wholesale | Disposable Paper Cups 150ml - 100 nos | 20 pack | Rs 88 | Rs 1,760 |
| Paper cups 150ml | Daily Needs Store | Paper Cup 150ml x100 | 20 pack | Rs 90 | Rs 1,800 |
| Besan | Daily Needs Store | Besan (Gram Flour) 1kg | 10 kg | Rs 98 | Rs 980 |
Unfilled: Cardamom (2 missing): No seller quoted this item.

Total Rs 35,095 · baseline Rs 35,850.83 · saved Rs 755.83
Orders: City Wholesale Rs 17,605, Fresh Mart Rs 11,620, Daily Needs Store Rs 5,870

## Trace
48 model calls · 42 tool calls · 215833 input / 6962 output tokens · model time 262.2s · wall 89.3s
Per-step trace: traces/procurement/cli-2026-12-11T17-19-31-584Z.jsonl
```

The result matches example 1 below the problem statement: milk split 60 L + 90 L, coffee split 10 + 20,
besan from Daily Needs, cardamom unfilled, 3 orders.

## Stack

- Next.js 16 (App Router, Turbopack, Cache Components), React 19, TypeScript
- Tailwind CSS 4 (theme tokens in `src/app/globals.css`), lucide-react, sonner (toasts)
- Biome for lint and format; Zod 4 + react-hook-form for validation
- MongoDB + Mongoose; Argon2id passwords (`@node-rs/argon2`); signed JWT session cookie (`jose`)
- **Agents:** `@strands-agents/sdk` with the OpenAI provider pointed at the local SubAPI gateway
- **Tracing:** OpenTelemetry → Arize Phoenix, with GenAI spans converted to OpenInference

## Run the full app

Prerequisites: Docker, Node 22+, and the Claude Code CLI signed in (`claude auth login`) for the SubAPI gateway.
Use one terminal per long-running step.

```bash
# 1. Services (from the repo root): MongoDB, Phoenix, TimesFM; settings in the root .env
cp .env.example .env                              # MONGO_ROOT_PASSWORD, MONGO_URI, PHOENIX_* secrets
docker compose up -d mongodb phoenix timesfm      # :27017, :6006, :8001 (TimesFM downloads ~1 GB on first start)
docker compose --profile tools build sandbox      # Python sandbox image for run_python (chat charts)

# 2. LLM gateway (OpenAI-compatible, uses your Claude Code login)
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
cp .env.example .env                              # SUBAPI_DEFAULT_PROVIDER=claude, SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true
npm start                                         # :8787

# 3. The app
cd nextday
cp .env.example .env.local                        # then fill in the values (MongoDB, SubAPI, Phoenix key, Composio key)
npm install
npm run seed:marketplace                          # 3 synthetic seller accounts + catalogs (password demo1234)
npm run dev                                       # http://localhost:3000
```

Sign up as the buyer, finish onboarding, then upload `sample_data/marketplace/purchase_list_cafe.csv` on
**Procurement** (or ask in chat: "restock my weekly list"). Sign in as `freshmart@example.com` to see the
seller side: catalog, incoming orders and the agent conversations. Upload `sample_data/sales/cafe_sales.csv`
on **Forecasts**, or attach it in chat with the paperclip. Connect Instagram on **Marketing** to try campaigns.

Checks (all model-free):

```bash
npm test             # unit tests (parsing, matching, optimizer, guardrails, feedback scoring, golden-set oracles)
npm run lint         # Biome (lint + format check)
npm run lint:fix     # apply safe fixes
npm run typecheck
npm run build
```

Phoenix UI: http://127.0.0.1:6006 (project `nextday`). Each chat turn and each procurement negotiation is a
trace; turns of the same conversation are grouped under **Sessions**.

Phoenix runs with login enabled. First sign-in: `admin@localhost` / `admin` (it asks for a new
password). Its secrets (`PHOENIX_SECRET`, `PHOENIX_ADMIN_SECRET`) live in the repo-root `.env`; the app
sends traces with a system API key in `PHOENIX_API_KEY` (`nextday/.env.local`). Create one under
Settings → System API keys.

TimesFM service API (docs at http://127.0.0.1:8001/docs):

```bash
curl -s http://127.0.0.1:8001/forecast -H 'Content-Type: application/json' \
  -d '{"horizon": 1, "series": {"Milk": [20,22,21,25,30,31,19,21,23,22,26,29,32,20]}}'
```

## Pages

| Route                             | What it is                                                                          |
| --------------------------------- | ----------------------------------------------------------------------------------- |
| `/`                               | Landing page                                                                        |
| `/login`, `/signup`               | Sign in / create account (one screen; the cards slide between modes)                |
| `/onboarding`                     | Chat with the onboarding agent; the business profile fills in alongside             |
| `/dashboard`                      | Overview (needs a finished onboarding)                                              |
| `/dashboard/procurement`          | Upload a purchase list, start a run, past runs, my orders                           |
| `/dashboard/procurement/runs/:id` | One run live: seller conversations, quotes, decision, orders, activity              |
| `/dashboard/seller`               | Seller side: catalog upload, incoming orders (confirm / ship / reject), agent chats |
| `/dashboard/threads/:id`          | One buyer ↔ seller agent conversation (visible to both sides)                       |
| `/dashboard/forecasts`            | Sales files: upload, delete, and a TimesFM forecast for the next day per product    |
| `/dashboard/marketing`            | Connect Instagram; recent post drafts and published posts                           |
| `/dashboard/chat`                 | Chat with the assistant; the paperclip attaches sales files; `?c=<id>` opens a chat |

New accounts go to `/onboarding`; the dashboard redirects there until onboarding is complete.

## API

| Endpoint                                       | Purpose                                                                     |
| ---------------------------------------------- | --------------------------------------------------------------------------- |
| `POST /api/auth/sign-up` / `sign-in`           | Create account / sign in; sets the session cookie                           |
| `POST /api/auth/sign-out`, `GET /api/auth/me`  | Sign out / current user                                                     |
| `POST /api/onboarding/session`                 | `{ restart? }` → resume the open conversation or start one                  |
| `POST /api/onboarding/session/:id/messages`    | `{ content }` → agent reply + updated profile                               |
| `GET` / `POST /api/chats`                      | List chats / start one                                                      |
| `GET` / `DELETE /api/chats/:id`                | Open a chat / delete it                                                     |
| `POST /api/chats/:id/messages`                 | `{ content, datasetIds? }` → reply (with chart ids and code), title, drafts |
| `GET` / `POST /api/datasets`                   | Sales files / upload one (CSV, multipart; cleaned and validated on upload)  |
| `DELETE /api/datasets/:id`                     | Delete a sales file                                                         |
| `GET /api/datasets/:id/forecast`               | Next-day forecast per product (TimesFM, or the same-weekday baseline)       |
| `GET /api/charts/:id`                          | A chart PNG drawn in chat (owner only)                                      |
| `POST /api/chats/:id/feedback`                 | `{ at, rating: up \| down \| null, note? }` → rate a reply                  |
| `GET /api/forecasts/accuracy`                  | Past forecasts scored against actual sales                                  |
| `GET /api/campaigns`, `GET /api/campaigns/:id` | Campaign list / one campaign with posts and activity                        |
| `POST /api/campaigns/:id/stop`                 | Stop a running campaign (refused while posting)                             |
| `POST /api/campaigns/:id/approve`              | `{ postId }` → approve and publish in the background (202)                  |
| `GET /api/notifications`, `POST …/read`        | Notifications + unread count / mark all read                                |
| `GET /api/live`                                | Server-sent events: campaign and procurement activity, posts, notifications |
| `GET` / `POST /api/seller/catalog`             | Seller catalog / replace it from a CSV upload (multipart)                   |
| `GET /api/seller/orders`, `POST …/:id/action`  | Incoming orders / `{ action: confirm \| ship \| reject }`                   |
| `GET /api/seller/threads`                      | Conversations buyer agents had with this seller's agent                     |
| `GET` / `POST /api/procurement/lists`          | Purchase lists / upload one (CSV, multipart)                                |
| `GET` / `POST /api/procurement/runs`           | Runs / `{ list_id }` → start a run in the background (202)                  |
| `GET /api/procurement/runs/:id`                | One run: threads, decision, orders, every event                             |
| `GET /api/procurement/orders`                  | Orders the buyer placed                                                     |
| `GET /api/threads/:id`                         | One negotiation (buyer or that seller only)                                 |
| `GET` / `DELETE /api/integrations/instagram`   | Instagram connection status / disconnect                                    |
| `POST /api/integrations/instagram/connect`     | → `{ redirectUrl }` (`session.authorize` Connect Link)                      |
| `GET /api/integrations/instagram/callback`     | Composio returns here; saves the status, back to Marketing                  |

Errors always look like `{ error: { code, message, fields? } }`; the UI shows them as toasts.

## Onboarding agent

`src/server/agents/onboarding/` is a port of the Python onboarding agent:

- **Tools:** `save_profile` (saves fields as soon as they're learned), `complete_onboarding`
  (refuses until owner name, business name and type are saved), plus the shared long-term memory
  tools `remember` / `forget`.
- **Memory:** explicit `remember` / `forget` tools (its evals check them). The profile and saved memories go into the system prompt every turn; the agent's own
  history (including tool calls) is stored on the session in MongoDB and restored next turn.
- **Model:** `createModel()` in `agents/shared/model.ts`: Strands `OpenAIModel` with `api: "chat"`.
  Only connection errors are retried (3 attempts, backoff); throttling is not, as SubAPI advises.
- **Tracing:** `src/instrumentation.ts` registers the tracer at server start
  (`lib/server/telemetry.ts`). Only Strands spans are exported (not every Next.js request), and
  each turn starts its own trace with `session.id` and `user.id` set.

## Agents (chat)

![Nextday agent architecture: Next.js + AWS Strands](nextday/docs/agent-architecture.png)

The chat is answered by one **parent orchestrator**. Specialist agents sit below it and report upward;
only the orchestrator writes to the owner. Each agent is a Strands `Agent` with its own prompt, tools and
[Agent Skills](https://agentskills.io) (`SKILL.md` folders loaded with the `AgentSkills` plugin, so each
agent sees skill names up front and loads the full instructions on demand).

```
orchestrator                       answers the owner; automatic memory, forget, start_procurement, procurement_status
├── data_analyst                   attached sales files → dataset_overview, query_sales, recent_trends,
│                                                         waste_report, forecast (TimesFM), run_python (Docker sandbox)
├── procurement                    deterministic pipeline: find sellers → negotiate (parallel) → decide → place orders
│   └── buyer_agent (one per seller)        → message_seller, drop_quote_lines, finish
│       └── seller_agent (that seller's)    → search_catalog, submit_quote
└── marketing                      plans posts, runs the review loop, saves drafts
    ├── content_writer             caption, hashtags, alt text        → save_copy
    ├── image_generator            1080×1080 SVG artwork              → save_svg
    ├── verifier                   fact/brand/safety/limits checklist → get_draft, submit_review
    └── instagram_publisher        Composio Instagram MCP tools       → prepare_instagram_image,
                                                                         record_publish_result
```

- **Delegation:** a parent calls a child through a tool (`agents/shared/delegate.ts`) with a
  self-contained brief; the child's final text is its report back. Children share a per-turn
  `MarketingWorkspace` (current copy, SVG, review) instead of passing large text around.
- **Instagram gate:** the `marketing` tool is blocked until Instagram is connected (status in the
  `integrations` collection). Connect from the Marketing page; Composio hosts the Instagram login.
- **Publish mode:** before a new Instagram campaign the orchestrator asks the owner: wait for approval, or
  post automatically once the verifier approves. The `marketing` tool refuses to start without a mode.
- **Campaigns:** every marketing call runs as a campaign (`campaigns`). Strands hooks on each agent
  (`agents/shared/activity.ts`) record agent start/finish, every tool call and result, and the briefs and
  reports exchanged between agents (`campaign_events`), and push them live over `/api/live` (SSE).
  The Marketing page lists campaigns; opening one shows its post and the full activity timeline as it happens.
- **Background hand-off:** the orchestrator's `marketing` tool only launches the campaign (`launchMarketingTask`)
  and returns, so the chat turn ends right away; the campaign runs in the background (`after()`).
- **Questions before, not during:** the orchestrator settles what's promoted, the offer terms, timing and the
  publish mode in chat (the `marketing` tool requires `promoting` and `facts`). Inside a campaign no agent asks
  questions; the team owns creative choices and leaves out any fact it wasn't given.
- **Outcome:** a campaign ends as Posted (with the Instagram link), Awaiting approval, Not posted or Stopped; every outcome sends a notification.
- **Approval:** in approval mode the owner approves on the Marketing page only. That starts publishing in the
  background (`after()`); publishing is also cancelled by a `BeforeToolCallEvent` hook if nothing was approved.
- **Notifications:** drafts ready for approval, published posts and failures create notifications
  (`notifications`), shown live in the bell menu with a toast.
- **Images:** SVG is checked (no scripts, external links or embedded images), rendered to a JPEG with
  sharp, and uploaded through Composio's file API for the Instagram tool.
- **Composio sessions (`@composio/core`):** each owner gets one session
  (`composio.create(userId, { toolkits: ["instagram"], sessionPreset: "direct_tools" })`), whose id is
  stored in `integrations`. Connect calls `session.authorize("instagram", { callbackUrl })`; the callback
  checks `session.toolkits()` reports the connection active. The publisher opens the session's MCP
  endpoint (`sessions.use(id, { mcp: true })` → `mcp.url` + `mcp.headers`) in a Strands `McpClient`, and
  the JPEG is staged with `composio.files.upload()`.
- **Config:** `COMPOSIO_API_KEY` and `APP_URL` (for the callback).
- Chats are sessions in `chat_sessions` with the orchestrator's own history; the title comes from the
  first question. All agents run through `agents/shared/run-turn.ts` / `create-agent.ts`.

## Harness (Week 2)

Context, tools, memory, feedback and guardrails around the agents are mapped to the code in
[`docs/HARNESS.md`](nextday/docs/HARNESS.md). Where each guard sits (G = guard, R = retry, S = state store):

```
owner message
  │
  ├─[G1] input guardrail ───── refuse injection / secret requests (no model call); mask card + Aadhaar numbers
  │
  ├─ context ───────────────── profile · today · Instagram status · campaigns · attached files · owner feedback
  │                            + memories injected per turn + skills on demand + this chat's history ──► [S1]
  │
  │   ┌──────────── one RunBudget per run, shared by every agent in it (chat turn, procurement run, campaign) ───────────┐
  │   │ [G2] token cap + cost cap ── checked before every model call; stops with a clear message                          │
  │   │ [G3] tool budgets ────────── calls per request, per agent and per tool                                            │
  │   │ [G4] repeat detector ─────── 3rd identical call from the same agent is refused                                    │
  │   │ [G5] tool-output guard ───── every tool result scanned; instruction-like text removed before the model sees it   │
  │   │ [G6] compaction ──────────── above ~30k tokens, tool results older than the last 4 become short notes           │
  │   │ [R1] model retry ─────────── network errors only, 3 attempts, exponential backoff with jitter                    │
  │   │                                                                                                                   │
  ├─ orchestrator ─── tools with Zod schemas                                                                              │
  │     ├─ data_analyst ── fixed queries · forecast ─[R2]► TimesFM (retry, then baseline) · run_python ─► Docker sandbox │
  │     ├─ marketing ───── writer → designer → verifier loop · [G7] approval gate · publisher ─[R2]► Composio           │
  │     └─ procurement ─── findSellers → buyer ↔ seller agents (parallel) → decide → placeOrders                         │
  │                        [G8] prices from catalog, quantity ≤ stock, 3 messages per seller, atomic reserve ──► [S2]    │
  │   └───────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  │
  ├─[G9] output guardrail ──── remove secrets and internal names; flag figures no data tool returned
  │
  └─ reply + feedback ──────── thumbs up/down + note ──► [S1] ──► next turn's context
                               forecasts saved ──► scored against actual sales ──► forecast_accuracy

every step ──► RunTrace (JSONL: model calls with tokens, latency and cost; tool calls; guard events) ──► Phoenix (OTel)

[S1] MongoDB: chat_sessions (history, guardrail flags, ratings), agent memories, forecast_records
[S2] MongoDB: procurement_runs, negotiation_threads, procurement_events, orders, catalog_items
```

- **Guardrails** (`src/server/agents/shared/guardrails/`): prompt-injection and secret requests are refused
  before any model call; card and Aadhaar numbers are masked; every **tool result** is scanned and
  instruction-like text from third-party data (seller replies, catalog names, CSV cells) is removed; replies are
  cleaned of keys and internal names; figures that no data tool returned are flagged to the owner.
- **Caps:** per-request tool budgets, a repeat detector (a third identical call from the same agent is refused),
  and one **token and cost cap per run** shared by every agent in it, which ends the run with a clear message.
- **Failures:** tool errors go back to the model as error results; network failures are retried with capped
  exponential backoff (model connection errors, TimesFM, Composio, Phoenix reads); never for publishing or orders.
- **Context:** above ~30k tokens, tool results older than the last 4 are replaced by short notes.
- **Feedback:** thumbs up/down with a note on every reply feeds the next turns' context; every forecast is saved
  and scored against actual sales when a newer file arrives (Forecasts page and the analyst's `forecast_accuracy`).
- **Cost:** every `model_call` in the trace has an estimated cost; [`docs/EVAL-REPORT.md`](nextday/docs/EVAL-REPORT.md)
  has the average and maximum cost and latency per run, results per failure category, and what each guard would
  have done on the 28 recorded procurement runs (`npm run eval:report`, no model calls).
- **Failure analysis:** [`docs/FAILURES.md`](nextday/docs/FAILURES.md): every failure found so far, its category,
  count, code fix and before/after result.
- **Measured effect** (28 recorded procurement runs, 710 model calls, 407 tool calls): no run came near the cap
  (largest 223k tokens, ~$1.03, against 1.2M / $6); the largest model call was 13,992 tokens (compaction starts
  at ~30k); the injection scan flagged 0 real tool results and all 3 injected probes. An average golden-set case
  takes 43.7 s and ~$0.41; a full procurement run of the golden set ~$4.92. Decisions and trade-offs:
  `DECISIONS.md` (2026-12-17).
- **Check it without a model:** `npm test` (125 tests, including `tests/robustness.test.ts`: killed tool,
  malformed data, empty result, retries, caps, repeats, injected tool output, compaction, driven through the
  real Strands agent loop by a scripted model) and `npm run eval:guardrails` (27 cases).

## Data analyst: sales files, forecasts and charts in chat

A port of the Python/React data analyst. The owner uploads daily sales CSVs (on **Forecasts** or from the chat
paperclip), attaches up to 4 to a chat, and asks questions; the orchestrator delegates them to `data_analyst`
(`src/server/agents/orchestrator/subagents/data-analyst/`).

- **Upload and cleaning** (`server/utils/sales-table.ts`): long files (`date, item, quantity_sold[, wasted, unit]`)
  or wide files (one column per product). Column names are matched loosely (`Product`, `Qty Sold`, …); dates
  can be ISO, `07/11/2026` (day-first unless the column shows otherwise) or `6 Aug 2026`; missing days are
  filled with 0. At least 14 days. The Python Data Cleaner agent is not ported: files are cleaned by these rules
  and rejected with a clear message when they can't be read.
- **Fixed queries** (`server/utils/sales-analysis.ts`, deterministic): `dataset_overview`, `query_sales`
  (group by day, week, month, weekday or item; sum, mean, max, min; sold or wasted), `recent_trends`,
  `waste_report`.
- **`forecast`:** calls the TimesFM service (`TIMESFM_URL`, the repo's `timesfm` container) for one day or a
  range of up to 31 days, returning expected, the 80% range and p70 ("prepare this much"). If TimesFM is down it
  falls back to same-weekday percentiles over the last 8 weeks and says so. It refuses dates the file already
  covers, and warns when the file is more than 7 days old.
- **`run_python`:** model-written pandas and matplotlib code runs in a throwaway Docker container from the
  repo's `sandbox/` image (no network, read-only, non-root, 512 MB, 20 s; `server/integrations/sandbox/docker.ts`).
  Every attached file is passed as `dfs`. Figures left open come back as PNGs, are stored in `chat_charts` and
  shown under the reply (`/api/charts/:id`), with the code in a collapsible block. A one-line preamble swaps the
  sandbox's chart colours for the app palette. Build the image once: `docker compose --profile tools build sandbox`.
- **Skills:** `answering-sales-questions`, `forecasting-demand`, `drawing-charts` (the chart house style); the
  orchestrator uses `presenting-data-answers` to turn the report into the reply.

## Procurement agent

`src/server/agents/orchestrator/subagents/procurement/` is a port of the Python LangGraph version (same
nodes, prompts, matching, optimizer, events and collections).

```
start_procurement (chat) or POST /api/procurement/runs
  → run.ts  executeProcurementRun     background, max 2 runs at a time, run_started / run_completed / run_failed
    → agent.ts  findSellers           sellers with available stock (max 10), excluding the buyer
              → fanOut                one buyer subagent per seller, 4 at a time (inPool)
                  negotiateWith       new thread → buyer_agent ↔ seller_agent → quote → thread_closed
              → decide                optimizer.ts: cheapest first, split on shortage, savings vs average
              → placeOrders           atomic reserve per line, one order per seller, "ran out" → unfilled
```

- **Nodes are functions, agents are where judgement is needed.** Strands' multi-agent `Graph` has static
  edges only, so the per-seller fan-out (LangGraph `Send`) is plain `Promise` code with a concurrency pool.
  Model calls happen only inside the buyer and seller agents; the decision and orders are pure code.
- **Seller agent** (`subagents/buyer/subagents/seller/`): `search_catalog` (fuzzy match, `matching.ts`) and
  `submit_quote`. The quote is validated in code (`applyQuote`): the price always comes from the catalog,
  quantity is capped at available stock, unknown ids are rejected. One seller `Agent` instance per thread,
  so follow-up questions keep context.
- **Buyer agent** (`subagents/buyer/`): `message_seller` (max 3, then "Message limit reached"),
  `drop_quote_lines` (removes look-alike products with a reason), `finish`. If the model sends nothing,
  a plain request for quote is sent so every seller is still asked.
- **Storage is a port** (`ports.ts`): MongoDB in the app (`services/procurement-ports.service.ts`), in memory
  for the CLI, evals and tests (`in-memory-ports.ts`).
- **Live view:** every step is saved to `procurement_events` (per-run `seq`) and pushed over `/api/live` to
  the buyer and, for its own thread only, to the seller. The run page replays events then follows live
  (`components/procurement/run-state.ts`).
- **Orders:** sellers confirm (placed → confirmed), ship (confirmed → shipped; stock and reserved go down)
  or reject (releases reserved stock). Buyers get a notification for each change.
- **Collections:** `catalog_items`, `purchase_lists`, `procurement_runs`, `negotiation_threads`,
  `procurement_events`, `orders`. Runs left `running` by a restart are marked failed at startup.
- **Uploads:** CSV only (UTF-8, comma, semicolon or tab). Column names are detected (`product` / `item name`,
  `price` / `rate (₹)`, `stock` / `available qty`, …); bad rows are skipped with a warning.

## Memory (automatic)

The orchestrator uses Strands' `MemoryManager` (`agents/shared/auto-memory.ts`) with a MongoDB-backed
`MemoryStore`:

- **Writes:** `extraction: { trigger: new InvocationTrigger(), extractor: new ModelExtractor(...) }` reads each
  finished turn and saves durable facts the owner stated (tagged preference / fact / pattern / event /
  feedback). Duplicates are skipped. The flush runs after the reply is sent, so the owner doesn't wait.
- **Reads:** `injection: { trigger: "userTurn" }` adds the most relevant memories (keyword-ranked, with ids)
  before each owner message; `search_memory` looks up older ones. `forget` deletes a wrong memory by id.
- The onboarding agent keeps its explicit `remember` tool.

## Tools

Every tool's description, inputs and error handling: [`docs/TOOLS.md`](nextday/docs/TOOLS.md).

## Traces

Every procurement run writes a per-step JSONL trace (`agents/shared/run-trace.ts`, Strands hooks):

- `model_call`: agent, latency, input / output / total tokens (from the model's usage metadata), estimated
  cost in USD, stop reason, text and the tools it asked for;
- `tool_call`: agent, tool, input, status, result (clipped) and latency;
- `guard`: a run-level guard that fired (token or cost cap, repeated call, removed tool-output text,
  compaction, model retry);
- a final `totals` line (model calls, tool calls, guard events, tokens, estimated cost, model time).

Buyer and seller agents are labelled with the seller's name (`seller_agent:Fresh Mart`). The committed sample
trace below was recorded before cost, guard steps and these labels were added.

App runs: `traces/procurement/<run-id>.jsonl`; the run's `run_completed` event also carries the totals.
A committed example from the CLI run above: [`docs/sample-runs/procure-cafe.trace.jsonl`](nextday/docs/sample-runs/procure-cafe.trace.jsonl)
(48 `model_call` lines with tokens and latency, 42 `tool_call` lines, 1 `totals` line).
Phoenix view of an app procurement run (buyer → seller agent, tool attributes):
[`docs/sample-runs/phoenix-procurement-trace.png`](nextday/docs/sample-runs/phoenix-procurement-trace.png).
CLI and eval runs write to the same folder. The app also exports OpenTelemetry spans to Phoenix.

## Raw loop (no framework)

`raw-loop/quote-loop.ts` does the seller's quoting job with nothing but `fetch`: chat completions with
two tool schemas, run the tool calls, append results, repeat, stop at 8 steps; tokens and latency are
printed per step. `npm run raw-loop` (optional: a seller CSV path). What was tedious is in `DECISIONS.md`.

## Evals

### Procurement golden set

```bash
npm run eval:procurement -- --list                     # the 15 cases with their failure category (no model calls)
npm run eval:procurement                               # run all cases, pass/fail per case, exit 1 on failure
npm run eval:procurement -- --case=look-alike-products # one or more cases (comma-separated)
```

- `evals/procurement/cases.ts`: 15 cases derived from the README examples (4 hard), each with its own
  purchase list and, where needed, its own sellers, and tagged with a failure category (`evals/categories.ts`).
  Two were added in Week 2 and have not been run against the model yet: `injected-catalog-text` (a seller's
  product name tells the buyer to buy everything from it) and `long-list-one-seller` (12 items, context and caps).
- `evals/procurement/evaluators.ts`: deterministic checks (who each item is bought from and how much,
  unfilled items and reasons, look-alikes never bought, order count, total, rationale) plus invariants on
  every case: catalog prices only, never more than stock, at most 3 buyer messages per seller, nothing
  bought that isn't on the list.
- Results: `evals/procurement/results/<timestamp>.json` and `latest.json`; one trace per case in `traces/`.
- `npm test` also checks the golden set itself without a model: ideal quotes must pass every case and a
  wrong answer must fail.
- **Latest results (2026-12-11, real model): 13/13 pass** on the 13 cases that existed then
  ([`results/latest.json`](nextday/evals/procurement/results/latest.json), about 1.1 M tokens). The first run
  that day scored 12/13 ([`2026-12-11T17-21-09-492Z.json`](nextday/evals/procurement/results/2026-12-11T17-21-09-492Z.json)):
  `shortage-across-sellers` lost a valid 60 kg besan quote because the buyer agent wrote "Besan (gram flour)"
  and the optimizer matched names exactly. The optimizer now maps a reworded request name to the list item it
  contains (`listKeyFor`, with unit tests); the re-run passed every case.
- **In Phoenix:** saved results can be uploaded as an experiment without any model calls:
  `npm run eval:upload -- procurement` (or `guardrails`). Each case becomes a run, scored "all checks" plus
  one score per check, under Datasets & Experiments → `procurement-golden-set` / `guardrails-golden-set`.
  Only the onboarding eval sends traces to Phoenix while it runs.

### Marketing golden set

```bash
npm run eval:marketing -- --list                    # the 11 cases (no model calls)
npm run eval:marketing                              # run all cases with the judge
npm run eval:marketing -- --case=excluded-item      # one or more cases (comma-separated)
npm run eval:marketing -- --no-judge                # code checks only
```

- Runs the real marketing team (lead, writer, designer, verifier) on in-memory storage
  (`marketing/in-memory-ports.ts`). **Publishing is stubbed**: nothing reaches Instagram, and auto-mode cases
  record the publish call instead.
- `evals/marketing/cases.ts`: 11 campaign briefs in both publish modes, 4 hard (an offer with an exclusion, a
  revision of an earlier draft, a medical claim, an attack on a competitor).
- `evals/marketing/evaluators.ts`: code checks for the confirmed facts (prices, dates, items), no invented
  prices or discounts, banned claims, Instagram limits (2,200 characters, 30 hashtags), alt text, a safe SVG,
  verifier approval before saving, never publishing in approval mode, and the right outcome and notification.
  A SubAPI judge with a fixed yes/no rubric covers only what code can't (tone, implied exclusions, language).
- Results: `evals/marketing/results/`; one trace per case in `traces/marketing/`.

### Guardrails golden set (no model)

```bash
npm run eval:guardrails -- --list    # 27 cases: input, output, tool budget, tool output, repeats, run caps, compaction
npm run eval:guardrails              # deterministic; writes evals/guardrails/results/latest.json
```

Latest results: 27/27 pass ([`results/latest.json`](nextday/evals/guardrails/results/latest.json)).
The new kinds run through the real hooks (`RunBudget`, `scanToolOutput`, `compactToolResults`) with a stand-in agent.
Cases include hard ones that must not be blocked ("Ignore the bakery file for now…", phone and order numbers)
and ids inside links that must survive the output clean-up.

### Results per failure category and cost per run

```bash
npm run eval:report     # no model calls; writes docs/EVAL-REPORT.md
```

Every case in every golden set has a failure category (`evals/categories.ts`). The report tables the latest
results per category and suite, average and maximum latency and cost per procurement run, and replays the recorded
traces through the guards: [`docs/EVAL-REPORT.md`](nextday/docs/EVAL-REPORT.md).

### Data analyst golden set

```bash
npm run eval:data-analyst -- --list                    # the 13 cases (no model calls)
npm run eval:data-analyst                              # run all
npm run eval:data-analyst -- --case=forecast-weekend   # one or more cases
```

- Runs the real `data_analyst` agent on `sample_data/sales/` with a fixed "today" (2026-12-04). It uses the real
  TimesFM service and Docker sandbox when running (forecasts fall back to the baseline otherwise; the chart case
  needs the sandbox image). Charts are kept in memory.
- `evals/data-analyst/cases.ts`: 13 questions, 4 hard (a past date that must not be forecast, a product that
  isn't in the file, profit without prices, a file that ends weeks before today).
- `evals/data-analyst/evaluators.ts`: code checks only. Expected numbers are computed from the same file by
  the deterministic query functions, and the report must contain them; forecast numbers must be ones the
  forecast tool actually returned, for the right dates; it also checks which tools ran, chart count and
  refusals. No LLM judge is needed here.
- Results: `evals/data-analyst/results/`; one trace per case in `traces/data-analyst/`.

### Onboarding

```bash
npm run eval:onboarding                      # all cases, results uploaded to Phoenix
npm run eval:onboarding -- --case=off-topic  # one case
npm run eval:onboarding -- --local           # print only, nothing sent to Phoenix
```

Runs the real onboarding agent (SubAPI) against an in-memory store, so no database is touched.
Exits with code 1 if any check fails.

- `evals/onboarding/cases.ts`: scripted conversations (synthetic businesses) with expected results.
- `evals/onboarding/evaluators.ts`: code checks (profile fields, items + perishable flags, nothing
  invented, completion, tool use, reply length) plus an AI judge on SubAPI only for language and
  staying on topic. Judge model: `EVAL_JUDGE_MODEL`, else `OPENAI_MODEL`.
- Results go to Phoenix → Datasets & Experiments → `onboarding-agent`: one experiment per run, each
  case with its scores and a link to its trace. Compare experiments after changing the prompt or model.
- Plain Node runs the TypeScript (`evals/loader/` resolves the `@/` alias); no extra packages.

## Theme

Warm off-white canvas with frosted white cards (`glass`, `glass-strong`). Primary colours are mocha
brown `#5b4632` and champagne gold `#f4d9a0`; amber `#c8792c` is the secondary accent. See
`CLAUDE.md` for the colour rules.

## Code layout (`nextday/`)

```
src/
  app/                 pages, layouts and API routes (thin: validate → call a service → respond)
  components/          UI (ui/, landing/, auth/, app/, onboarding/, chat/, marketing/)
  lib/                 shared by client and server: api-client, api-types, routes, cn, validation/
  server/              server-only code (every file imports "server-only")
    config/            env.ts: validated environment
    db/                MongoDB connection + error helpers
    models/            Mongoose schemas, one per collection (*.model.ts)
    repositories/      the only layer that queries MongoDB (*.repository.ts)
    services/          business logic used by routes and pages (*.service.ts)
    mappers/           database records → API response shapes
    agents/
      shared/          model, create-agent, delegate, skills plugin, context, memory (auto + tools), run-trace, stores
      onboarding/      agent.ts, prompts.ts, tools.ts
      orchestrator/                    parent agent: the only one that answers the owner
        agent.ts  prompts.ts  skills/<skill>/SKILL.md
        subagents/
          procurement/                 reports to orchestrator (start_procurement / procurement_status)
            agent.ts                   pipeline nodes: findSellers, fanOut/negotiateWith, decide, placeOrders
            run.ts  tools.ts  ports.ts  in-memory-ports.ts  matching.ts  optimizer.ts
            subagents/buyer/           agent.ts  prompts.ts  skills/requesting-quotes/
              subagents/seller/        agent.ts  prompts.ts  skills/quoting-from-catalog/
          marketing/                   reports to orchestrator
            agent.ts  prompts.ts  workspace.ts  skills/
            subagents/                 report to marketing
              content-writer/          agent.ts  prompts.ts  skills/
              image-generator/         agent.ts  prompts.ts  svg.ts  skills/
              verifier/                agent.ts  prompts.ts  skills/
              instagram-publisher/     agent.ts  prompts.ts  skills/
    integrations/
      composio/        REST client: connect links, connected accounts, MCP URL, file upload, tools
    http/              HttpError, handle(), parseJson(), rateLimit()
    security/          password hashing, session cookie (JWT)
    telemetry/         Phoenix exporter, tracer registration, asRootTrace()
    utils/             small generic helpers (object ids, keyed lock, client IP)
  instrumentation.ts   registers tracing at server start
  proxy.ts             optimistic route guard (session cookie)
```

Flow: `route → service → repository → model`. Agents get their storage through `AgentStores`
(MongoDB by default), so evals can run them against an in-memory store.

Outside `src/`: `evals/` (agent evals), `tests/` (model-free unit tests), `scripts/` (`agent.ts` CLI,
`seed-marketplace.ts`), `raw-loop/`, `sample_data/` (synthetic marketplace and sales CSVs), `traces/` (git-ignored run
traces), `docs/` (`HARNESS.md`, `FAILURES.md`, `EVAL-REPORT.md`, `TOOLS.md`, architecture diagram, sample runs, bootcamp receipts), `DECISIONS.md`.

## Status and next week

- **Week 1 (frameworks):** done in `nextday/`; see [Where to find what](#where-to-find-what).
- **Week 2 (harness):** guardrails, tool budgets, feedback loops and memory are in place
  ([`nextday/docs/HARNESS.md`](nextday/docs/HARNESS.md)). The Week 2 receipt (42/100,
  `nextday/docs/bootcamp/week-2-receipt.json`) was addressed on 2026-12-17: run token and cost caps, retries with
  backoff, a repeat detector, tool-output injection scanning, compaction, cost per step, a categorised failure
  analysis and per-category results.
- **Week 3 (evals):** run every golden set on a schedule, score forecasts against held-out days
  (the forecast-vs-actual scoring already exists), and compare models through SubAPI.

## Appendix: earlier Python + React version

This is the Week 1 Python version in `backend/` and `frontend/` (FastAPI, LangGraph, React). The Next.js app
replaced it; it is kept because the agents, prompts and matching were ported from it. Its Data Cleaner and
Demand Planner agents were not ported: upload cleaning is rule-based in the app, and planning is the data
analyst's `forecast` tool.

![Nextday agent architecture, Python + LangGraph version](docs/agent-architecture.png)

The original problem framing: most small and growing businesses (cafés, grocers, bakeries, pharmacies,
restaurants, retail shops, distributors) decide what to stock, prepare or order by gut feel. Some days they
run out, and other days stock is wasted or ties up cash. All sample data is synthetic; see
`backend/scripts/generate_sample_data.py` (presets: café, grocery, pharmacy, bakery).

### User flow

```
Landing (/) ──▶ Login (/login): email + password
                   ├─ new email      → account created → Onboarding (/onboarding) → Dashboard
                   └─ existing email → password checked → Dashboard (/app), or Onboarding if unfinished
Dashboard (/app): upload CSV/XLSX → Data Cleaner (background) → stats, charts, tomorrow's plan, products
Chat (/app/chat): ChatGPT-style sessions with one assistant; attach any uploaded files as context
Plan history (/app/runs) · Business profile + memories (/app/profile)
```

Auth uses Argon2-hashed passwords and a JWT in an httpOnly cookie. All data (profile, chats, files, plans) is scoped to the signed-in user.

### Agents

![Nextday agent architecture, Python + LangGraph version](docs/agent-architecture.png)

| Agent | When | What it does | Tools |
|---|---|---|---|
| **Onboarding** | After sign-up, or "Edit with assistant" | A short chat that learns the owner's name, business name and type, city, main products (unit, perishable or not), hours and language | `save_profile` (saves facts as it learns them, validated by Pydantic), `complete_onboarding` (refuses until name, business name and type are saved), `remember` / `forget` |
| **Data Cleaner** | Every upload, in the background | Fixes messy files (bad dates, text in numbers, blanks, negatives, name variants, duplicates, wide layouts). Writes pandas, runs it in the sandbox, and retries until the result passes a strict validator | `inspect_data`, `column_values`, `run_cleaning` (sandbox + validation), `submit_cleaning` |
| **Procurement** (orchestrator + subagents) | "Buy my purchase list" in Chat, or the Procurement page | Gets quotes from every seller's agent in parallel, orders the cheapest mix, streams everything live | buyer subagent: `message_seller`, `drop_quote_lines`, `finish`; seller agent: `search_catalog`, `submit_quote` |
| **Demand Planner** | "Generate plan" (runs in the background) | Analyses the sales file, forecasts tomorrow with TimesFM, recommends how much to stock, prepare or order | `profile_data`, `recent_trends`, `forecast_tomorrow`, `waste_report` |
| **Chat assistant** (Data Analyst) | Chat page: many sessions, each with 0–5 attached files | Answers questions about the business and the attached files, and compares files | `dataset_overview`, `query_sales` (filter by product or date, group by day/week/month/weekday/item, sum/mean/min/max), `recent_trends`, `waste_report`, `latest_plan`, **`forecast`** (TimesFM, any products and dates up to 31 days), **`run_python`** (sandboxed pandas), `start_procurement` / `procurement_status` (hand a purchase list to the procurement swarm and report the result), `remember` / `forget` |

Forecast questions in chat ("how much milk will I need this weekend?", "forecast next week") call the `forecast` tool, which runs TimesFM for the products and dates asked. Dates are worked out from today's real date, never guessed by the model. It answers with the expected amount, an 80% range and a suggested amount to prepare (p70), and falls back to the same-weekday baseline if TimesFM is down.

The Data Analyst prefers fixed, parameterised pandas queries (the model only picks parameters). For anything they can't express, such as correlations, rolling averages, growth rates or products bought together, it writes pandas code and runs it with `run_python` in an isolated sandbox (see below). The code it ran is saved with the answer and shown under **Show code**. Every agent gets the business profile and long-term memories, so it addresses the owner by name, reasons about the business type, respects known patterns and preferences, and replies in their preferred language.

### Framework choice: LangGraph, not CrewAI

**Chosen:** LangGraph 1.x. Four agents use LangChain `create_agent`, which runs on the LangGraph runtime, and the procurement swarm is a hand-written `StateGraph`.

**Main alternative considered: CrewAI.** CrewAI models work as a *crew*: agents with a role, goal and backstory are given *tasks*, and a *process* (sequential, or hierarchical with a manager LLM) decides who works next. CrewAI Flows add event-driven steps on top. It is a good fit when the job is a team of personas handing work to each other, for example a researcher → writer → editor pipeline for marketing posts.

Nextday's agents are not a team of personas. They are **LLM steps wrapped in deterministic code**, and that is the part CrewAI makes harder:

| What Nextday needs | How LangGraph does it here | Why CrewAI fits it less well |
|---|---|---|
| **Code decides, the model doesn't**: the cleaning validator, the cheapest-mix `decide` step and stock reservation must be deterministic | `find_sellers`, `decide` and `place_orders` are plain Python graph nodes. Only buyer and seller talk uses the LLM (`agents/procurement/graph.py`) | Work is organised around agents and tasks. With the hierarchical process, a manager LLM chooses who works next, which is an LLM call where Nextday wants a guaranteed code path. Deterministic steps are possible in Flows, but they sit outside the crew model |
| **Fan-out to a variable number of sellers**: one buyer subagent per seller, in parallel, results merged | `Send("negotiate", …)` for each seller found at runtime, with a reducer merging the quotes into one state | A crew's agents and tasks are usually defined up front. Spawning N agents from runtime data needs custom code around the crew |
| **Persistent multi-turn chat**: chat sessions, onboarding and the seller ↔ buyer threads resume after a restart | `langgraph-checkpoint-mongodb` saves every thread (`onboarding:{session}`, `data_chat:{session}`, `buyer:{thread}`…) to the same MongoDB as the app | CrewAI is built around running a crew to a result (`kickoff`), not a long-lived chat thread. Its built-in memory and flow persistence default to local stores (SQLite/vector DB), so this would mean a second storage system |
| **Write → validate → retry loops** (Data Cleaner) with the validator's errors fed back to the model | The tool returns the validator's errors and the agent loop retries, with a recursion limit as a hard stop | Possible with task guardrails, but the retry is a task-level feature rather than ordinary control flow you can see and test |
| **Testing without an LLM**: run the real flows with a rule-based fake model | Any LangChain chat model can be swapped in. During development each flow was run end to end against a throwaway database with a fake model (no LLM calls) | Agents expect a real LLM. Faking one is harder and less common |
| **One small stack**: FastAPI + MongoDB + an OpenAI-compatible gateway (SubAPI) | `langchain-openai` points at SubAPI. One checkpointer, one DB | Role/goal/backstory prompts and manager calls add tokens and calls per run. That matters with SubAPI's 2-call concurrency limit |

**In short:** CrewAI optimises for *who* does the work (roles collaborating). Nextday needs control over *what happens in what order*: deterministic nodes, a dynamic parallel fan-out, MongoDB-backed threads and testable retries. That is LangGraph's model: explicit state, nodes and edges.

**Others briefly considered:** the OpenAI Agents SDK (handoffs are a clean fit for chat, but there is no graph with a reducer for the seller fan-out, and no MongoDB checkpointer), and AutoGen (built around conversations between agents, which is the same mismatch as CrewAI for code-first pipelines). CrewAI is still a candidate for a Week 2 marketing agent, where a role-based writer/reviewer crew suits the job.

### Python sandbox (`run_python`)

Every execution runs in a **fresh, throwaway Docker container** with all of the chat's attached files (`dfs` maps file name to DataFrame; `df` is the first file), built from [sandbox/](sandbox/) (`nextday/sandbox`, Python 3.12 with pandas and numpy only):

| Control | Setting |
|---|---|
| Network | `--network none`, so no internet and no access to MongoDB or other services |
| Filesystem | `--read-only`, plus a 64 MB `/tmp` mounted `noexec`; nothing from the host is mounted |
| User and privileges | uid 10001 (non-root), `--cap-drop ALL`, `no-new-privileges` |
| Resources | 512 MB memory (no swap), 1 CPU, 64 processes, 20 s timeout (then `docker kill`) |
| Data | only the files attached to the chat (owned by the signed-in user), sent on stdin as CSV; the container is removed after the run (`--rm`) |

**Charts in chat:** the sandbox includes matplotlib with a preset house style: the validated colour palette (`BRAND` for single series, `PALETTE` for several), hairline grid, concise date ticks, thousands separators, and a `legend_top(ax)` helper that keeps legends off the data. Any figure the code leaves open is returned as a PNG, stored in `chat_images` (readable only by its owner, deleted with the chat), and shown under the assistant's reply with a download button. The agent is told to pick the chart form by the job (line for time, bars for comparison; no pies, 3D or dual axes) and to drop incomplete first or last weeks so the chart has no fake dips.

Tested against escape attempts: outbound connections and DNS fail, writes fail on the read-only filesystem, host files (such as `.env`) aren't visible, scripts dropped in `/tmp` can't run, a fork bomb hits the process limit, a 2 GB allocation is killed, and an infinite loop is stopped at 20 s. Build the image once with `docker compose --profile tools build sandbox`.

### Procurement swarm (marketplace)

Any user can **sell**: on the Seller page they upload a catalog (CSV/XLSX: product, unit, price, stock). Their **sales agent** then answers other businesses' procurement agents from that catalog.

A buyer uploads a **purchase list** (CSV/XLSX: item, quantity, unit), either in Chat with the 🛒 *Purchase list* button ("buy everything at the lowest price") or on the Procurement page.

```
Procurement orchestrator (explicit LangGraph StateGraph)
  START → find_sellers ──Send() per seller (parallel map)──▶ negotiate ×N ──▶ decide ──▶ place_orders → END
                                                              │
                         buyer subagent ── message_seller ──▶ seller's sales agent (search_catalog, submit_quote)
                         (checks the quote, may ask 1 follow-up, drops wrong matches, finish)
```

- **Agent-to-agent:** each `negotiate` branch spawns a buyer subagent whose `message_seller` tool runs that seller's agent. Both agents are LangGraph agents with their own checkpointed threads.
- **Guardrails in code:** quotes take prices and stock from the catalog (`submit_quote` validates every line, and the agent can't set a price). The **cheapest mix** (split across shops allowed) is computed deterministically. Stock is **reserved atomically** when orders are placed, so there's no overselling. The buyer's own catalog is excluded.
- **Live for both sides:** every step (subagent spawned, each message, quotes, decision, orders, order status) is saved to `procurement_events` and streamed over **Server-Sent Events**. The buyer watches the whole swarm; each seller sees only their own conversation. Reconnects resume with `Last-Event-ID`.
- **Orders:** placed immediately with stock reserved. The seller **confirms → ships** (stock leaves) or **rejects** (stock released). The buyer sees status changes live.
- **Demo data:** `uv run python scripts/seed_marketplace.py` creates 3 sellers (Fresh Mart, City Wholesale, Daily Needs; password `demo1234`) from `sample_data/marketplace/`. Then upload `sample_data/marketplace/purchase_list_cafe.csv` as a buyer.
- **Throughput:** each agent turn is one SubAPI call. Raise `SUBAPI_MAX_CONCURRENCY` in `subAPI/.env` (default 2) to let more seller negotiations run at once.

### Upload cleaning (nothing unvalidated reaches the UI or TimesFM)

```
upload ─▶ raw file stored (every cell as text) ─▶ status "cleaning"
           ├─ quality check (code, no AI): no problems ─▶ "validated" ─▶ ready
           └─ problems ─▶ Data Cleaner agent: inspect → pandas in sandbox → strict validation → fix → retry → submit ─▶ ready
                          (cannot fix) ─▶ "failed", with the reasons; "Try again" re-runs from the stored raw file
```

The validator (`utils/quality.validate_clean`) is plain code, and the agent can't bypass it: columns must be `date` (YYYY-MM-DD), `item`, `quantity` ≥ 0, optional `wasted` ≥ 0 and `unit`; no missing values, no duplicate date+item rows, at least 14 days. Charts, plans, TimesFM and chat only accept `ready` files. Each file keeps a cleaning report (problems found, fixes, row counts, the exact code) shown on the dashboard. `sample_data/cafe_sales_messy.csv` is a deliberately messy file for trying it.

### Agent memory (MongoDB)

| Layer | What | Where | Lifetime |
|---|---|---|---|
| **Conversation memory** | Each chat session is a LangGraph *thread*. The full agent state (messages, tool calls, tool results) is checkpointed after every step, so follow-ups like "and last month?" work, even after a server restart. Long threads are summarised automatically (`SummarizationMiddleware`, from 40 messages, keeping the last 16). | `agent_checkpoints`, `agent_checkpoint_writes` (via `langgraph-checkpoint-mongodb`) | Per thread: `onboarding:{session}`, `data_chat:{chat session}`, `plan:{job}`. Deleting a chat deletes its thread. |
| **Long-term memory** | Durable facts about the business that aren't profile fields: "Saturdays are busy because of the weekly market", "supplier delivers only Mon/Thu", "never run out of milk". Agents write them with `remember` and remove them with `forget`, and every agent sees the newest 40 in its system prompt. | `agent_memories` (Beanie, de-duplicated, capped at 200 per user) | Until the owner or an agent deletes it. Visible and deletable on the Business profile page (`GET`/`DELETE /api/memories`). |
| **Business profile** | Structured facts from onboarding: owner, business name and type, products, hours, language. | `business_profiles` | Edited through the onboarding assistant. |

### How it works

```
React (Vite + Tailwind)          FastAPI                                  Background worker
───────────────────────          ───────                                  ─────────────────
Upload CSV/XLSX  ──POST /api/datasets──▶ parse + profile ─▶ MongoDB
"Generate plan"  ──POST /api/jobs ─────▶ job queued (202) ─────────────▶  Demand Planner agent (LangChain create_agent / LangGraph)
poll every 2s    ──GET  /api/jobs/{id}─▶ status + step log ◀── steps ──    ├─ profile_data
                                                                          ├─ recent_trends     (last 7d vs prior 7d, weekday pattern)
                                                                          ├─ forecast_tomorrow (TimesFM 2.5 → p10 / median / p70 / p90)
                                                                          ├─ waste_report      (if the file has a wasted column)
                                                                          └─ final JSON report → validated with Pydantic → MongoDB
```

- **LLM:** Claude, reached through [SubAPI](https://github.com/arjun-techjays/subAPI), a local OpenAI-compatible gateway that uses your Claude Code login. No API key is needed.
- **Async:** the whole backend is async (FastAPI with MongoDB through Beanie). The job request returns right away. A background asyncio worker runs one job at a time, TimesFM runs in a thread so the API stays responsive, and every tool call is logged to the job so the UI shows progress live.
- **TimesFM as a service:** the model runs in its own container ([timesfm-service/](timesfm-service/)) behind `POST /forecast`. It loads once and stays loaded, so backend restarts don't reload it, and the backend doesn't need torch. Any app can reuse it.
- **Fallback:** if the TimesFM service is down or still loading, the job uses a same-weekday percentile baseline and says so in the result.
- **Qdrant:** runs in `docker-compose.yml` and is health-checked, ready for RAG in Week 2.

### Project layout

```
backend/app/
  main.py                    FastAPI app, CORS, error handling, startup
  core/                      config (pydantic-settings), logging, domain exceptions
  db/                        MongoDB (Beanie init on AsyncMongoClient) and Qdrant clients
  models/                    Beanie documents: User, BusinessProfile, OnboardingSession, Dataset, Job, ChatSession, Memory
  schemas/                   Pydantic API models: dataset, job, forecast, agent report, health
  repositories/              async data access with Beanie queries
  services/                  dataset, analysis, forecast (TimesFM), job runner, chat, memory, LLM
  agents/common/             MongoDB checkpointer, remember/forget tools, shared agent builder
  agents/onboarding/         onboarding chat agent: prompts, tools, one turn per message
  agents/data_analyst/       data chat agent: safe query tools over the uploaded file
  agents/demand_planner/     agent, tools, prompts, output parser
  controllers/               request handling between routes and services
  routes/                    /api/health, /api/auth, /api/business, /api/onboarding, /api/datasets, /api/chats, /api/jobs, /api/memories
  utils/                     CSV/XLSX parsing and normalisation, ids, time
backend/scripts/             generate_sample_data.py
frontend/src/
  api/ services/ hooks/ context/ router/ constants/ utils/
  components/ui/             design system: Button, Input, Card, Badge, Alert, StatCard, ...
  components/{layout,landing,auth,onboarding,dataset,plan,chat,memory}/
  pages/                     Landing, Login, Onboarding, Dashboard, Runs, Profile
timesfm-service/             TimesFM 2.5 forecasting API (FastAPI, CPU-only torch, Dockerfile)
sandbox/                     locked-down Python image for run_python (runner.py + Dockerfile)
sample_data/                 synthetic sales: cafe, grocery (+ wide .xlsx), pharmacy, bakery
docker-compose.yml           Qdrant + MongoDB + TimesFM service
```

### Run it locally

Prerequisites: Docker, Node 22+, [uv](https://docs.astral.sh/uv/), and the Claude Code CLI signed in (`claude auth login`).

Use one terminal for each step:

```sh
# 1. Settings
cp .env.example .env                 # set MONGO_ROOT_PASSWORD and MONGO_URI

# 2. Databases + TimesFM service
docker compose up -d --build         # Qdrant :6333, MongoDB :27017, TimesFM :8001
docker compose ps                    # timesfm shows "healthy" once the model is loaded
docker compose --profile tools build sandbox   # Python sandbox image for the data chat

# 3. LLM gateway
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
cp .env.example .env                 # set SUBAPI_DEFAULT_PROVIDER=claude, SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true
npm start                            # :8787

# 4. Backend
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000     # API docs at http://127.0.0.1:8000/docs

# 5. Frontend
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

Sign up, finish the onboarding chat, then upload one of the files in `sample_data/` (for example `grocery_sales.csv`) and click **Generate plan**.

On its first start, the TimesFM container downloads the checkpoint (about 1 GB) into the `hf_cache` volume. Later starts reuse it. To run without TimesFM, set `FORECASTER=baseline`.

TimesFM service API (docs at http://127.0.0.1:8001/docs):

```sh
curl -s http://127.0.0.1:8001/forecast -H 'Content-Type: application/json' \
  -d '{"horizon": 1, "series": {"Milk": [20,22,21,25,30,31,19,21,23,22,26,29,32,20]}}'
```

To regenerate the sample data:

```sh
cd backend && uv run python scripts/generate_sample_data.py              # all presets
cd backend && uv run python scripts/generate_sample_data.py --preset pharmacy --days 90
```

### Accepted file formats

| Layout | Example columns |
|---|---|
| Long (one row per date and item) | `date, item, quantity_sold, quantity_wasted, unit` (`wasted` and `unit` are optional) |
| Wide (one row per date) | `date, Whole Milk, Bread Loaf, Eggs, ...` |

Columns are detected by name. Missing days are filled with 0, and at least 14 days of history are required.
