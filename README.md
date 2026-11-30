# Nextday: know what your business needs tomorrow

*Rise Up 2027, Week 1 (Agentic frameworks)*

Most small and growing businesses (cafés, grocers, bakeries, pharmacies, restaurants, retail shops, distributors) decide what to stock, prepare or order by gut feel. Some days they run out, and other days stock is wasted or ties up cash.

**Nextday** is a set of AI agents that learn about the business, read its past sales file and tell the owner **how much of each product they need tomorrow**. Demand is forecast with **Google TimesFM 2.5**, a time-series foundation model. Every recommendation is explained in plain language, and the agents **remember** the business across conversations, with memory stored in MongoDB.

All data is **synthetic**; see `backend/scripts/generate_sample_data.py` (presets: café, grocery, pharmacy, bakery).

## User flow

```
Landing (/) ──▶ Login (/login): email + password
                   ├─ new email      → account created → Onboarding (/onboarding) → Dashboard
                   └─ existing email → password checked → Dashboard (/app), or Onboarding if unfinished
Dashboard (/app): upload CSV/XLSX → Data Cleaner (background) → stats, charts, tomorrow's plan, products
Chat (/app/chat): ChatGPT-style sessions with one assistant; attach any uploaded files as context
Plan history (/app/runs) · Business profile + memories (/app/profile)
```

Auth uses Argon2-hashed passwords and a JWT in an httpOnly cookie. All data (profile, chats, files, plans) is scoped to the signed-in user.

## Agents

![Nextday agent architecture](docs/agent-architecture.png)

| Agent | When | What it does | Tools |
|---|---|---|---|
| **Onboarding** | After sign-up, or "Edit with assistant" | A short chat that learns the owner's name, business name and type, city, main products (unit, perishable or not), hours and language | `save_profile` (saves facts as it learns them, validated by Pydantic), `complete_onboarding` (refuses until name, business name and type are saved), `remember` / `forget` |
| **Data Cleaner** | Every upload, in the background | Fixes messy files (bad dates, text in numbers, blanks, negatives, name variants, duplicates, wide layouts). Writes pandas, runs it in the sandbox, and retries until the result passes a strict validator | `inspect_data`, `column_values`, `run_cleaning` (sandbox + validation), `submit_cleaning` |
| **Procurement** (orchestrator + subagents) | "Buy my purchase list" in Chat, or the Procurement page | Gets quotes from every seller's agent in parallel, orders the cheapest mix, streams everything live | buyer subagent: `message_seller`, `drop_quote_lines`, `finish`; seller agent: `search_catalog`, `submit_quote` |
| **Demand Planner** | "Generate plan" (runs in the background) | Analyses the sales file, forecasts tomorrow with TimesFM, recommends how much to stock, prepare or order | `profile_data`, `recent_trends`, `forecast_tomorrow`, `waste_report` |
| **Chat assistant** (Data Analyst) | Chat page: many sessions, each with 0–5 attached files | Answers questions about the business and the attached files, and compares files | `dataset_overview`, `query_sales` (filter by product or date, group by day/week/month/weekday/item, sum/mean/min/max), `recent_trends`, `waste_report`, `latest_plan`, **`forecast`** (TimesFM, any products and dates up to 31 days), **`run_python`** (sandboxed pandas), `start_procurement` / `procurement_status` (hand a purchase list to the procurement swarm and report the result), `remember` / `forget` |

Forecast questions in chat ("how much milk will I need this weekend?", "forecast next week") call the `forecast` tool, which runs TimesFM for the products and dates asked. Dates are worked out from today's real date, never guessed by the model. It answers with the expected amount, an 80% range and a suggested amount to prepare (p70), and falls back to the same-weekday baseline if TimesFM is down.

The Data Analyst prefers fixed, parameterised pandas queries (the model only picks parameters). For anything they can't express, such as correlations, rolling averages, growth rates or products bought together, it writes pandas code and runs it with `run_python` in an isolated sandbox (see below). The code it ran is saved with the answer and shown under **Show code**. Every agent gets the business profile and long-term memories, so it addresses the owner by name, reasons about the business type, respects known patterns and preferences, and replies in their preferred language.

## Framework choice: LangGraph, not CrewAI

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

## Python sandbox (`run_python`)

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

## Procurement swarm (marketplace)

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

## Upload cleaning (nothing unvalidated reaches the UI or TimesFM)

```
upload ─▶ raw file stored (every cell as text) ─▶ status "cleaning"
           ├─ quality check (code, no AI): no problems ─▶ "validated" ─▶ ready
           └─ problems ─▶ Data Cleaner agent: inspect → pandas in sandbox → strict validation → fix → retry → submit ─▶ ready
                          (cannot fix) ─▶ "failed", with the reasons; "Try again" re-runs from the stored raw file
```

The validator (`utils/quality.validate_clean`) is plain code, and the agent can't bypass it: columns must be `date` (YYYY-MM-DD), `item`, `quantity` ≥ 0, optional `wasted` ≥ 0 and `unit`; no missing values, no duplicate date+item rows, at least 14 days. Charts, plans, TimesFM and chat only accept `ready` files. Each file keeps a cleaning report (problems found, fixes, row counts, the exact code) shown on the dashboard. `sample_data/cafe_sales_messy.csv` is a deliberately messy file for trying it.

## Agent memory (MongoDB)

| Layer | What | Where | Lifetime |
|---|---|---|---|
| **Conversation memory** | Each chat session is a LangGraph *thread*. The full agent state (messages, tool calls, tool results) is checkpointed after every step, so follow-ups like "and last month?" work, even after a server restart. Long threads are summarised automatically (`SummarizationMiddleware`, from 40 messages, keeping the last 16). | `agent_checkpoints`, `agent_checkpoint_writes` (via `langgraph-checkpoint-mongodb`) | Per thread: `onboarding:{session}`, `data_chat:{chat session}`, `plan:{job}`. Deleting a chat deletes its thread. |
| **Long-term memory** | Durable facts about the business that aren't profile fields: "Saturdays are busy because of the weekly market", "supplier delivers only Mon/Thu", "never run out of milk". Agents write them with `remember` and remove them with `forget`, and every agent sees the newest 40 in its system prompt. | `agent_memories` (Beanie, de-duplicated, capped at 200 per user) | Until the owner or an agent deletes it. Visible and deletable on the Business profile page (`GET`/`DELETE /api/memories`). |
| **Business profile** | Structured facts from onboarding: owner, business name and type, products, hours, language. | `business_profiles` | Edited through the onboarding assistant. |

## How it works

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

## Project layout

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

## Run it locally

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

## Accepted file formats

| Layout | Example columns |
|---|---|
| Long (one row per date and item) | `date, item, quantity_sold, quantity_wasted, unit` (`wasted` and `unit` are optional) |
| Wide (one row per date) | `date, Whole Milk, Bread Loaf, Eggs, ...` |

Columns are detected by name. Missing days are filled with 0, and at least 14 days of history are required.

## Next weeks

- **Week 2 (harness):** more agents under an explicit LangGraph supervisor, RAG over business documents in Qdrant, guardrails on recommendations, owner feedback (actual sales) fed back into memory.
- **Week 3 (evals):** hold out the last 14 days to score forecast error (MAE/MAPE vs the baseline), an LLM judge for report quality, and a model-swap test through SubAPI (`claude/sonnet` vs `claude/haiku`).
