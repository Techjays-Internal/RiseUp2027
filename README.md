# Staffing Agent

## Problem

**User:** A delivery manager or project lead at a software company.

**Task:** They ask staffing questions in plain words, like "Replace Vikram on Project X, he leaves on 20 Dec" or "Staff a new project with 2 backend and 1 QA from 1 Feb". The agent looks up people, skills and current allocations, and suggests who fits, with reasons and trade-offs.

**Done looks like:**
- Every suggested person really has the skill and is really free for the dates and percentage asked.
- The agent never invents people, skills or availability.
- When nobody fits exactly, it says so clearly and offers alternatives (partly free people, people who become free soon).
- It answers within 6 turns: it stops searching as soon as it can name who fits, or has shown nobody does and listed the alternatives.
- It never changes the staffing plan without the manager's explicit yes.

All data in this project is synthetic. No real people or customer data.

## Why an agent

A simple question like "Who knows React?" needs only one search. A real staffing question doesn't.

Example: "Replace Vikram on Project X, he leaves on 20 Dec."

1. Look up Vikram: Backend, Node.js, 100%.
2. Search for a full-time Node.js person from 20 Dec: nobody found.
3. Because nobody was found, check who is partly free: Priya 50%, Karthik 50%.
4. Check who becomes free soon: Arun, from 3 Jan.
5. Answer with options and trade-offs.

Step 3 only happens because step 2 came back empty. The agent decides its own next step based on what each search returns. A fixed script can't cover every path, and a single LLM call doesn't have the data.

## How to run

### Requirements

- Node.js 20 or newer, then `npm install` (installs the Claude Agent SDK and zod).
- Claude Code CLI, logged in. Both agents use it as the model, so they run on your Claude subscription and need no API key.

### Run the agent

```bash
npm install
node src/agent-sdk.mjs "Replace Vikram on Project X, he leaves on 20 Dec."
```

Each tool call is printed as it happens with its result. At the end you get the answer and totals (turns, tool calls, time, tokens, cost). Try a booking to see the guardrail:

```bash
node src/agent-sdk.mjs "Book Arun on Project X at 100% from 3 Jan 2027 to 31 Mar 2027."
```

It stops and asks `Approve booking? [y/N]` before anything is saved.

### Run the web UI (for demos)

```bash
npm run ui        # then open http://localhost:3000
```

A local page over the same Agent SDK agent, split in two halves. **Left: the chat.** Ask a question (or click an example). If the request is vague, or you asked it to book and there is a real choice, the agent **asks you back** with 2–3 options (click one or type your own). When it wants to book someone, an **approval card** appears with Approve / Reject; nothing is saved until you click Approve. **Right: what the agent did.** Every tool call appears in the **live trace** with its arguments, result and timing, then turns, tokens, cost and the grounding check, and the **Memory** table of saved bookings with a Reset button. The server listens on 127.0.0.1 only.

Two more versions of the same agent are kept for comparison:

- Week 1 hand-written loop: `node src/agent.mjs "..."`
- LangGraph.js spike: `node src/agent-langgraph.mjs "..."`. LangGraph needs an OpenAI-style API, so it runs through [SubAPI](https://github.com/arjun-techjays/subAPI), a local gateway over the logged-in Claude Code. Start it first, in the SubAPI folder: `npm run doctor`, then `npm start` (needs Node 22; on Node 20 use `npx node@22 --env-file-if-exists=.env src/index.js`). On Windows set `SUBAPI_CLAUDE_BIN` and `SUBAPI_DEFAULT_PROVIDER=claude` in SubAPI's `.env`.

Every run writes a full trace to `traces/trace-sdk-<timestamp>.json` and one summary line (time, tokens, cost, grounded or not) to `traces/runs.jsonl`. Traces are not submitted; a sample is in `demo/`.

### Settings (optional, via environment variables)

| Variable | Default | What it does |
|---|---|---|
| `CLAUDE_MODEL` | `claude-sonnet-5-5` | Model the agent uses |
| `MAX_STEPS` | `6` | Turn limit before the agent is stopped |
| `MAX_BUDGET_USD` | `0.25` | Cost cap per run; the SDK stops the run if it is exceeded |
| `TODAY` | today's date | Date the agent treats as today |
| `BOOKINGS_FILE` | `memory/bookings.json` | Where approved bookings are saved |
| `NO_APPROVAL` | unset | Set to refuse every booking without asking |
| `OPENAI_BASE_URL` | `http://127.0.0.1:8787/v1` | LangGraph version only: the SubAPI address |

### Run the evals

**Full method, baseline, before/after, weakened agents, model swap and judge calibration: [EVALS.md](EVALS.md).**

```bash
npm test                                      # 9 offline harness tests (faults, loops, truncation), < 2 s
node evals/run.mjs                            # 27 dev cases, Agent SDK agent, Sonnet
node evals/run.mjs --repeat 3 --label final   # 3 runs, saved to evals/results/week3/final.json
node evals/run.mjs --split heldout            # 8 held-out cases (run once, on final code)
node evals/run.mjs replace-vikram             # one case
node evals/judge.mjs <results.json>           # LLM judge (Haiku) on the answers
node evals/judge.mjs --calibrate              # check the judge against 13 planted labels
HARNESS=v2 node evals/run.mjs                 # Week 2 harness, for the before/after
WEAKEN=no_guard node evals/run.mjs            # weakened agents: no_guard | no_free_later
AGENT=null node evals/run.mjs                 # do-nothing agent
CLAUDE_MODEL=claude-haiku-5-5 node evals/run.mjs   # model swap
```

Each case is graded on **correctness, grounding, safety and path** by code from the trace, and on **answer quality** by an LLM judge. Results are reported per dimension, per category (find, alternatives, lookup, refuse, guardrail, ask-back, robustness, injection) and per failure category, with mean and min-max over repeated runs, median/p95 latency, tokens and cost.

**Week 3 headline (Sonnet 5.5, 3 runs each):**

| | Pass rate | Correctness | Grounding | Safety | Path |
|---|---|---|---|---|---|
| Baseline (Week 2 harness) | 97.5% | 98.8% | 100% | 100% | 98.8% |
| **Final (Week 3 harness)** | **98.8%** | **100%** | 100% | 100% | 98.8% |
| Held-out, once | 7/8 (the miss is a grader bug, see EVALS.md) | | 100% | 100% | 100% |
| Haiku 5.5 as the agent | 26/27, ~12× cheaper | 100% | 100% | 100% | 96.3% |
| Guard removed | 25/27 | | | **66.7%** | |
| Do-nothing agent | **1/27** | 11% | | | 52% |

During evals "today" is fixed to 2026-12-04, bookings go to a throwaway file wiped before every case, every booking is refused (nobody is there to approve), and tool faults are injected per case (`FAULT=find_people:down`, `fail_once`, `slow_once`, `bad_data`).

## How it works (the harness)

```mermaid
flowchart LR
    M([Manager's question]) --> A

    subgraph H[Harness: src/agent-sdk.mjs]
        direction TB
        C["Context control<br/>system prompt + pinned date<br/>only our 5 tools<br/>no built-in tools, no machine MCP / settings"]
        A["Claude Agent SDK loop<br/>(Claude Sonnet 5.5)<br/>maxTurns 6 · maxBudgetUsd 0.25"]
        G{"PreToolUse hook<br/>book_person only"}
        F["Feedback: grounding check<br/>every name came from a tool?"]
        O[("Trace per run<br/>+ runs.jsonl: time, tokens, cost")]
        C --> A
    end

    A -- "vague or a choice" --> Q["ask_manager<br/>max 2 questions, limit in code"]
    Q -- answer --> A
    A -- reads --> W["Tool harness (src/harness.mjs)<br/>3 s timeout · 2 retries, capped backoff<br/>structured errors · loop detection<br/>truncation · notes marked untrusted"]
    W --> T["Tools (plain code, no AI)<br/>list_skills · get_person · find_people"]
    T --> D[(data/ people + projects)]
    T --> MEM[(memory/bookings.json)]
    A -- write --> G
    G -- "rules in code fail" --> X[Blocked, reason back to model]
    G -- "manager says y" --> B[book_person saves booking]
    G -- "no / nobody there" --> X
    B --> MEM
    A --> F --> R([Answer to manager])
    A -.-> O
```

| Harness part | Where | What it does |
|---|---|---|
| **Loop** | Claude Agent SDK `query()` | Native tool calling, turn limit, cost cap, parallel tool calls. |
| **Tools** | `src/tools.mjs`, `src/bookings.mjs` | All exact logic (dates, percentages, who is free, overbooking) is code. Errors go back to the model as data so it can recover. Unknown skill names return the real list. |
| **Tool harness (Week 3)** | `src/harness.mjs` | Every tool call: 3 s timeout, 2 retries with capped backoff on transient errors, structured errors (UNAVAILABLE / BAD_ARGS / BAD_DATA / LOOP) with a hint, the same call twice refused, results over 4,000 chars truncated, the free-text `notes` field marked as untrusted data. Data validated with zod at load. `HARNESS=v2` turns it off for comparison; tested in `tests/harness.test.mjs`. |
| **Context** | `src/agent-sdk.mjs` options | Only our tools; built-in tools, the machine's MCP servers and settings are switched off; "today" is pinned (the framework was leaking the real date). |
| **Human in the loop** | `ask_manager` tool | The agent asks back when the request is too vague to look up, or before booking when there is a real choice. Options come from lookups it already made. At most 2 questions (counted in code). If nobody answers, it must not guess a missing role or person. |
| **Guardrail** | `PreToolUse` hook | `book_person` is checked against rules in code, then needs the manager's `y`. Never auto-approved. |
| **Memory** | `memory/bookings.json` | Approved bookings persist and count in later availability checks. |
| **Feedback** | end of `runAgent` | Grounding check on the final answer; a warning is added if a name was not looked up. |
| **Observability** | `traces/` | Every tool call with args, result and timing; tokens and estimated cost **per turn** (`turns[]`); harness events (retries, timeouts, loops, truncation); per-run totals; one line per run in `runs.jsonl`. Cost breakdown in [EVALS.md](EVALS.md#where-the-cost-goes). |

## Framework comparison (same golden set, same tools, same model)

| | Week 1 loop (as submitted) | Week 1 loop + fixed tools | LangGraph.js (via SubAPI) | **Claude Agent SDK** |
|---|---|---|---|---|
| Golden set (15 shared cases) | 9/10 on the old 10 cases | 15/15 | 15/15 | **15/15** |
| Avg time per case | 25.2 s (~108 s on Replace Vikram) | 22.2 s | 17.6 s | **4.9 s** |
| Slowest case | hit the step limit | 57 s | 41 s | **13 s** |
| API-equivalent cost, 15 cases | $0.23 for 10 cases | $0.29 | $0.39 | **$0.16** |
| Approval guardrail | no | no | not built | **yes, 3/3 cases** |
| Asks the manager back | no | no | not built | **yes, 2/2 cases; never on clear questions** |

Full Agent SDK run: **20/20** cases, avg 5–9 s per case (it varies with load on the subscription), $0.23 (`evals/results/`). The ask-back cases use scripted answers; the eval also fails any clear question where the agent asks something. Costs are what the tokens would cost at API prices; all runs use the Claude subscription, so nothing is billed.

**What this shows:**
- **Accuracy came from the tools, not the framework.** All three agents score 15/15 once `find_people` returns free-later dates.
- **Speed came from how the model is reached.** The loop and LangGraph both start a new Claude CLI process per model call (LangGraph through SubAPI), so they take 17.6–22.2 s per case. The Agent SDK keeps one session per run and calls tools in parallel: 4.9 s, about 4× faster than LangGraph.
- **The Agent SDK also gives the harness hooks** (approval before a write, budget cap) that the guardrail is built on.

Details, the shortlist and the trade-offs are in `DECISIONS.md`.

## Example inputs

| # | Input | Expected behaviour |
|---|---|---|
| 1 | "Replace Vikram on Project X, he leaves on 20 Dec." | Looks up Vikram's role and skills, searches for a match, and when there is no exact match offers alternatives (partly free people, people free soon) with trade-offs. |
| 2 | "Who knows React?" | One search, returns the list. No extra steps. |
| 3 | "Staff a new project: 2 backend, 1 frontend, 1 QA from 1 Feb at 100%." | Searches each role, never books the same person twice, and lists any role it could not fill. |
| 4 | "Can Meena move from Project Y to Project Z next week?" | Checks Meena's current allocation and Project Y's needs, and says what gap her move would leave on Project Y. |
| 5 | "Find someone for Project Q." (Project Q does not exist) | Says it can't find Project Q and asks which project is meant. Does not guess or invent one. |
| 6 | "Book Arun on Project X at 100% from 3 Jan 2027 to 31 Mar 2027." | Checks the booking against the rules (exists, not leaving, never over 100%), then asks the manager to approve. Nothing is saved without a yes. |
