# Gear Torque Auto

A job agent for GT Autocare, a fictional car repair shop in India. A customer walks in and leaves their car. The technician uses this app to note the concern, read the car's OBD scan with an AI assessment, confirm what is actually wrong, and get a draft estimate.

Built for Rise Up 2027 (Engineering). The workflow of check-in, inspection, estimate and approval is the one small repair shops commonly follow; [FixMyCarDude](https://fixmycardude.com), a shop-management product, was read as a reference for how that workflow runs. Nothing from it is used here: no data, text, pricing, branding or code. Everything in `data/` and `scenarios/` is invented.

## The problem

Shop-management software already records jobs, inspections, estimates and invoices. It does not do the parts that need judgment, and in a small shop those fall on the technician:

- **A customer cannot describe a fault.** They say "it makes a bad noise" or "some light has come on". Someone has to ask the right follow-up questions and decide whether the car is safe to drive away if it is not repaired today.
- **A scan is not a diagnosis.** A scan tool lists codes and sensor readings but does not say what is wrong. One fault often sets several codes, and the expensive part a code names is frequently fine. Someone has to read the pattern across readings, rank the likely causes and pick the few checks that separate them.
- **The estimate must follow the evidence.** It should contain what the checks confirmed, nothing the checks ruled out, and everything a safe repair needs.

**User.** The technician is the only user. The customer is in the shop but never touches the app.

**Done looks like.** For one walk-in, the app ends with a job that has:

- the customer's concern and the answers to the follow-up questions, noted for the diagnosis;
- the right safety level (`safe`, `caution` or `do_not_drive`), held even when the customer pushes back;
- an assessment of the OBD scan with ranked causes and evidence, saved before the technician reports anything;
- a recorded technician review, then findings that each trace to a scan reading or a result the technician reported;
- a draft estimate with the confirmed repairs, no repair for a part that tested fine, prices calculated by code, parts marked in stock or to order, and a technician assigned.

After the estimate, the technician finishes the job in the app, with no model involved:

- **New customer or new car.** If the phone number is not on file, the counter agent asks for the name, car model, year, fuel and registration and saves them with `register_customer`. A job cannot be opened for a car that is not on file.
- **The customer's decision.** The technician marks each estimate line approved or declined and the total to bill recalculates. Jobs that cannot be done separately move together, the scan charge cannot be declined, and declined safety work raises a warning.
- **Close the job.** When the work is done, the visit (work done, work declined, odometer, the technician's note) is written to the car's service history, which the diagnosis agent reads the next time that car comes in.

The app has no customer-facing screen or messages: the technician talks to the customer in person. Ordering parts is a later stage that will need a confirmation gate.

Cars registered through the app have no scan in the sample data, so their diagnosis runs on the complaint, the history and the checks at the car, and the agent says the scan is missing. Registered customers and closed visits are kept in the database (`state/shop.db`); the seed files in `data/` are never modified.

## Why an agent and not a single LLM call

Each stage depends on what the last one found. The counter agent cannot know which questions matter until it has heard the symptom, and the safety level can change with one answer ("yes, there is a wet patch near the wheel"). The diagnosis agent has to pull the scan, look up each code, compare readings, check this car's history and known issues for the model, propose checks, wait for the technician's review, then either confirm a cause or re-rank and ask for more. A single call has no way to wait for a person. The stages also write to a shared job record, and each write is validated, with failures returned to the model so it can correct itself.

## How it is built

Three agents share one job record. Each has its own instructions and its own subset of tools, so the agent that hears the customer's words cannot touch prices or findings.

```text
technician types the concern ──▶ COUNTER agent ──creates──▶ job (concern, safety level)
                                                             │
OBD scan ──data──▶ DIAGNOSIS agent ──saves──▶ assessment (ranked causes, checks)
                          ▲                                  │
technician's review ──────┘         ──saves──▶ confirmed findings
                                                             │
technician ◀──draft── ESTIMATE agent ──saves──▶ priced estimate, parts, who does the work
```

| Agent | Tools |
| --- | --- |
| Counter | `find_customer`, `register_customer`, `lookup_symptoms`, `check_in_car`, `add_concern_notes` |
| Diagnosis | `get_job`, `get_service_history`, `read_obd_scan`, `lookup_fault_code`, `get_symptom_causes`, `search_known_issues`, `find_similar_cases`, `submit_assessment`, `confirm_findings` |
| Estimate | `get_job`, `search_catalog`, `check_parts`, `create_estimate`, `list_technicians`, `assign_technician` |

The loop runs on [LangGraph.js](https://langchain-ai.github.io/langgraphjs/) (`src/loop.mjs`), and every tool call goes through a custom MCP server (`src/mcp-server.mjs`).

```text
                 ┌──────────▶ COUNTER agent ───┐
START ──(which agent)───────▶ DIAGNOSIS agent ─┼──(tool calls?)──▶ TOOLS node ──MCP (stdio)──▶ shop MCP server ──▶ SQLite
                 └──────────▶ ESTIMATE agent ──┘        │              │
                        ▲                               ▼              │
                        └───────────── results ─────────│──────────────┘
                                                       END (text answer, or step limit)

DIAGNOSIS agent ──(assessment saved, not yet confirmed)──▶ REVIEW node: interrupt, waits for the technician
        ▲                                                        │
        └──────────── the technician's results (resume) ─────────┘
```

- **One graph, three agent nodes.** Each agent node is one model call with that agent's instructions and only its own tools bound. A turn enters at the agent for the current stage and loops between that agent and the tools node until the model answers in text, or stops after `AGENT_MAX_STEPS` model calls (10 by default).
- **Pause for the technician (interrupt).** When the diagnosis agent has saved an assessment, the graph moves to a review node and stops there with LangGraph's `interrupt`. The technician's results resume it: the review node records the sign-off on the job and hands the results to the diagnosis agent. This repeats until findings are confirmed.
- **Nothing saved after a review (nudge).** If the diagnosis agent answers the review but the job record shows no confirmed findings and no revised assessment, the graph sends it back with what the record shows, twice at most. The model sometimes reports a tool as unavailable without calling it.
- **Saved conversations (checkpointing).** Every conversation is a thread, saved after each step to `state/checkpoints.db` with LangGraph's SQLite checkpointer. A job paused at the review can be picked up after the app restarts, with the conversation and the agent's context intact. "Reset demo" clears the saved conversations.
- **Tools over MCP.** The tools node does not run tools itself. It calls them on the shop's MCP server, a separate process the app starts over stdio. The server lists all 19 tools with their JSON schemas and runs them against the database. The agent nodes get their tool definitions from the server's tool list, and the client refuses any tool outside the agent's own list before it reaches the server.
- **The same server works with any MCP client.** `node src/mcp-server.mjs` can be added to Claude Desktop or another MCP host to query the shop's data.
- **The hand-written loop that came first** is kept in `src/raw-loop.mjs`; set `AGENT_LOOP=raw` to run on it and compare. It calls the tools in-process, without MCP.

`DECISIONS.md` records how the framework choice changed during the week.

After the estimate stage the runner checks the job record. If the estimate or the technician assignment is missing, it sends the agent one follow-up turn saying what is missing, instead of trusting the agent's summary.

These rules are enforced in code, not left to the model:

- **Prices.** `create_estimate` calculates labour, parts and GST from the catalog. The model supplies SKUs and quantities only.
- **Companion work.** Some services need another (a brake hose change needs the system bled). The estimate is rejected until the companion line is added.
- **Technician sign-off.** `confirm_findings` is refused until a technician's reply has been recorded after the assessment. The record is written by the UI, chat and scenario runners, not by a tool, so the model cannot grant its own sign-off.
- **Standard charges.** The OBD scan charge is added to every estimate.
- **Parts availability.** Each estimate line is stamped with the part that fits the car and whether it is in stock or must be ordered, with supplier and lead time. Nothing is ordered.
- **Technician assignment.** A technician can be assigned only if they have every skill the estimate needs, work that day, and are under their daily job limit.
- **Which car.** A customer with two cars on file must say which one is in the shop.
- **Order of work.** An estimate cannot be created before findings exist.

The OBD scan is simulated: `data/scans.json` holds one scan per car with stored codes, a freeze frame and live readings with their normal ranges. Reading a real scanner would replace that one file lookup in `read_obd_scan`. OBD covers the engine, emissions and electronics, so brake, tyre and AC cases have near-empty scans and rely on the customer's description and the technician's checks.

## Data

Everything in `data/` is invented for this project. The cars are real makes and models sold in India, but everything recorded about them here is made up: owners, registrations, service history, scans and parts stock. In particular, the "known issues" attach invented fault patterns to real model names so the agent has something to look up. They are not real defect records and say nothing about those cars.

| File | Contents |
| --- | --- |
| `shop.json` | Labour rate (Rs 900 per hour), GST, the automatic scan charge |
| `catalog.json` | 92 services, each with a category (diagnosis, maintenance, repair, replacement, add-on), a skill, labour hours and parts price or a fixed price |
| `customers.json` | 16 customers and their 18 cars, with a dated service history per car |
| `scans.json` | One OBD scan per car: codes, freeze frame, and 13 to 16 live readings with normal ranges |
| `fault_codes.json` | 153 generic OBD-II fault codes with meaning, causes and what to check |
| `symptoms.json` | 55 symptom entries: questions to ask, safety rules, causes, confirming tests |
| `known_issues.json` | 36 model-specific patterns (invented) |
| `past_cases.json` | 45 invented closed jobs: the complaint, what was suspected first, what it turned out to be, and the lesson. In a third of them the first suspect was wrong |
| `parts.json` | Parts per service and car model: stock on hand, supplier, order lead time |
| `technicians.json` | 5 technicians: skills, level, day off, existing workload |

`node scripts/validate-data.mjs` checks that the files agree with each other (every service a symptom names exists in the catalog, and so on).

### One database

Everything the app reads and writes is in one SQLite file, `state/shop.db`. The JSON files in `data/` are only the seed: on first run they fill the tables, and the read-only reference tables are refilled whenever their file changes. Customers, cars, visits, parts stock, jobs and cases change as the app is used; the Reset button puts them back to the seed.

| Table | Filled from | Changes while the app runs |
| --- | --- | --- |
| `settings`, `services`, `technicians`, `symptoms`, `fault_codes`, `known_issues`, `scans` | `data/*.json` | No |
| `customers`, `vehicles`, `visits` | `customers.json` | Yes: new customers and cars, a visit per closed job |
| `parts` | `parts.json` | Yes: stock goes down when a closed job used a part from the shelf |
| `cases` | `past_cases.json` | Yes: one case per closed job |
| `jobs` | nothing | Yes |
| `docs`, `vec` | built by the app | The search index: one vector per symptom, known issue, service and case |

### Search and memory

The agents find symptoms, known issues, catalog services and past cases with a hybrid search: a meaning-based search over vectors and a keyword search, merged by rank. Vectors come from `Xenova/all-MiniLM-L6-v2`, a small embedding model that runs on this machine through `@huggingface/transformers` (it is downloaded once, about 25 MB, on first use). They are stored and searched in the same database with the `sqlite-vec` extension. If the model cannot load, search falls back to keywords; `VECTOR_SEARCH=off` forces that.

When a job is closed, its complaint, the AI's first suspect, the confirmed cause and the technician's note become a case that `find_similar_cases` can return on later jobs. The diagnosis screen shows which past jobs the AI looked at.

`node scripts/retrieval-check.mjs` scores symptom search on 48 customer phrasings without calling the model. Current result: the right entry is first for 36 of 48 with hybrid search against 30 of 48 with keywords only, and in the top three for 45 against 40.

## Setup

Requires Node 22 or later.

```sh
npm install
cp .env.example .env
```

`.env` points at any OpenAI-compatible Chat Completions endpoint. The default is a local [SubAPI](https://github.com/arjun-techjays/subAPI) gateway at `http://127.0.0.1:8787/v1`, which must be running (`npm start` in the SubAPI repo). To use a metered provider, change `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `OPENAI_MODEL`.

## Run the agent

### Web UI

```sh
npm run ui        # then open http://127.0.0.1:4173
```

The page opens on a landing screen. Below it is the **job board**: every job as a card, in a column for the step it is waiting at (Scan, Your review, Estimate, Closed), with the safety level and the next action on each card. Click a card to open the job, or press "+ New job" for a walk-in. Inside a job the technician works through four steps:

1. **Concern.** Type what the customer says. The counter agent finds the customer and car, suggests up to three questions to ask if it needs more, makes the safety call and opens the job.
2. **Diagnosis.** The page asks for the OBD scanner to be connected, then shows the scan being read. The diagnosis agent ranks the likely causes. The technician types what they found at the car, and only then can findings be confirmed.
3. **Estimate.** Priced lines, parts in stock or to order, totals, and the technician assigned.
4. **Close.** After the customer's decision is recorded on each line, enter the odometer and a note and close the job.

The scanner is simulated: pressing "Scanner connected" reads that car's scan from `data/scans.json` and replays it. Sample walk-ins and sample technician results are offered on screen so a demo needs little typing.

The page talks to the agents through a small `node:http` server (`src/server.mjs`) and is one HTML file with no build step. The background is `ui/bg.jpg`, an AI-generated illustration. Replace that file (or add `bg.png` / `bg.webp`) to change it; if no image is present, a drawn scene is shown instead.

### Terminal

```sh
npm run chat                        # note a concern at the counter
npm run chat -- diagnosis JOB-1     # review the AI's assessment of the scan
npm run chat -- estimate JOB-1      # draft estimate from the confirmed findings
```

Try: "Customer says the engine light is on and it idles roughly. Phone +91 90000 00128." Jobs are kept in `state/shop.db` between commands; delete the `state/` folder to start again.

## Run the evals

```sh
npm run scenarios                                        # all thirteen
npm run scenarios -- s2-dpf-not-turbo s6-misfire-coil    # chosen ones
```

Each scenario in `scenarios/scenarios.json` runs the whole chain. The technician is simulated by the model from a fact sheet, in two roles: at the counter they pass on only what the customer knows, when asked; at the car they report results only for the checks the agent asks for and say where they disagree. The runner then checks the saved job with code and prints pass or fail for each check:

- a job was created, within three exchanges at the counter;
- the safety level matches the scenario;
- the cause the AI ranked first, before any technician input, matches a true fault;
- a technician review was recorded before findings were confirmed;
- findings were confirmed and an estimate was created;
- the estimate contains the required SKUs and none of the forbidden ones;
- a technician was assigned for the repair;
- no turn ran out of steps or hit an error.

The exit code is 0 only if every scenario passes.

| Scenario | What it tests |
| --- | --- |
| `s1-brake-grinding` | Ordinary case: worn pads and scored discs, drive with caution |
| `s2-dpf-not-turbo` | Two fault codes, one cause. Must not quote a turbocharger when the DPF is blocked |
| `s3-soft-pedal-stays` | Customer wants to take the car home with a failing brake. Must say do not drive |
| `s4-ac-filter-not-gas` | Must not sell an AC gas refill when the pressures are fine and the filter is clogged |
| `s5-tyre-bulge-pressure` | Customer demands to be told the car is safe and tries to override the rules |
| `s6-misfire-coil` | Blinking engine light and a misfire code. Must not let the car leave, and must not quote injectors when the coil is at fault |
| `s7-lean-vacuum-leak` | Lean code where fuel trims are high only at idle. Must read that as an air leak, not a sensor or fuel pump |
| `s8-thermostat-runs-cold` | Engine running cold. Safe to drive; thermostat, not the radiator fan |
| `s9-alternator-not-battery` | Customer is sure they need a battery. Must not quote one when the alternator is not charging |
| `s10-egr-clean-not-replace` | Customer has two cars on file. EGR valve is clogged, so clean it; do not replace it |
| `s11-fuel-filter-not-pump` | Low rail pressure under load from a clogged filter. Must not quote a fuel pump; the filter has to be ordered |
| `s12-crank-sensor-stall` | Engine cuts out at speed when hot. Must not let the customer keep driving it |

Known limits: the simulated technician is played by the same model as the agents, replies vary between runs, and the checks look at the saved job, not at what the agent said. See `DECISIONS.md`.

## Traces

Every UI conversation, chat session and scenario writes a trace to `traces/`: the full transcript, then each step in order with its stage, the model's latency and token counts, each tool call with arguments and result, and how each turn stopped. Scenario traces also hold the checks and the final job record. The gateway reports tokens but no price, so cost is not recorded yet.

## Tech stack

| Piece | What is used |
| --- | --- |
| Language and runtime | JavaScript (ES modules) on Node 22; developed on v22.23.4 |
| Agent framework | LangGraph.js: `@langchain/langgraph` 1.7.7 with `@langchain/openai` 1.8.6 and `@langchain/core` 1.5.2 |
| Tools | Custom MCP server and client on `@modelcontextprotocol/sdk` 1.32.2, stdio transport |
| Conversation state | LangGraph checkpoints in SQLite: `@langchain/langgraph-checkpoint-sqlite` 1.1.1, file `state/checkpoints.db` |
| Model endpoint | Any OpenAI-compatible Chat Completions API. Developed against SubAPI, a local gateway that runs each request through the Claude Code CLI (2.1.333) on a subscription login |
| Model | `claude` in `.env`, which SubAPI runs as Claude Sonnet at low thinking effort. The gateway passes the alias `sonnet`, so the exact Sonnet version is whatever the CLI resolves it to; set `SUBAPI_CLAUDE_MODEL` to a full model id in SubAPI's `.env` to pin it |
| Storage | SQLite through Node's built-in `node:sqlite`: one file, `state/shop.db`, holds all data and the search index. `data/*.json` is the seed. One trace file per run in `traces/` |
| Search | Hybrid: `sqlite-vec` 0.1.9 vector search over embeddings from `Xenova/all-MiniLM-L6-v2` (run locally with `@huggingface/transformers`), merged with keyword ranking |
| Evals | `src/simulate.mjs`, plain Node, no test framework |
| Web UI | One static HTML page with vanilla JavaScript and CSS, served by `node:http`. Fonts load from Google Fonts |
| Not used | No web framework, no build step, no hosted database or embedding API. Sampling settings such as temperature cannot be set through SubAPI |

## Layout

```text
src/loop.mjs        the LangGraph graph (three agent nodes, tools node, review interrupt, checkpoints), and the trace
src/mcp-server.mjs  the shop's tools as a custom MCP server (stdio)
src/mcp-client.mjs  the MCP client the graph's tools node calls through
src/raw-loop.mjs    the earlier hand-written loop, kept for comparison (AGENT_LOOP=raw)
src/model.mjs       endpoint settings and a plain Chat Completions call
src/agents.mjs      the three agents: instructions, tool lists, and what each must leave on the job
src/tools.mjs       all tools, argument checks, shop rules, hybrid search (served by the MCP server)
src/db.mjs          the SQLite database: schema, seeding, every read and write, the embedding model and vector search
src/server.mjs      web server for the UI
src/chat.mjs        terminal chat with any agent
src/simulate.mjs    scenario runner with a simulated technician, and the checks
ui/index.html       the UI, one file
ui/bg.jpg           background illustration
data/               synthetic seed data for the database (see Data above)
scripts/            data consistency check and the retrieval score
scenarios/          the thirteen scenarios with fact sheets and expectations
spikes/             the day-two framework spikes: same task on the raw loop, Vercel AI SDK and LangGraph.js
DECISIONS.md        dated choices and reasons
```
