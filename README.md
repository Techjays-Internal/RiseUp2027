# Lakeview Hotel: complaint desk agent

RiseUp 2027 · Week 1 (Frameworks) · Problem brief #4, *Customer Complaint Resolution* · Built with **LangGraph**

## Problem statement

**Who the user is.** Anitha, the guest relations executive at Lakeview Hotel (fictional), a 120-room business hotel in Chennai. Every guest complaint (phone calls to reception, front desk notes, emails, the feedback form) reaches her desk, and she forwards each one by hand.

**What goes wrong today.** A leaking tap goes to Front Office instead of Engineering. A guest calling for the third time about hot water is treated like a new caller. A guest who is in the room right now waits as long as one who checked out last week. Compensation depends on who picks up the phone.

**The task.** Anitha types in a complaint and a guest ID or room number. The agent:
1. identifies the issue and the department,
2. checks the guest's stay and this stay's earlier tickets,
3. decides whether it is **new**, a **follow-up**, **overdue**, **reopened**, or a **3rd report**,
4. sets the severity (P1/P2/P3) and whether to escalate (Duty Manager or General Manager),
5. records the ticket in the complaint log with the standard fix, deadline and compensation from hotel policy, and
6. drafts the reply to the guest.

The agent does not fix anything, send messages, issue refunds or move rooms. People do that.

**What "done" looks like.** Every complaint ends up in the log with the right department, severity and escalation under the hotel's written rules, plus a ready-to-send reply, in seconds. Repeat calls are linked to the original ticket and escalated instead of being logged as new.

## Why an agent and not a single LLM call?

The right answer depends on facts the model does not have until it looks them up, and the next step depends on what it finds. "Still no hot water" is a simple follow-up at 10:15 but an overdue escalation to the Duty Manager at 12:15. The same complaint is P3 from a checked-out member but P2 from a Gold guest. A third report of the same problem has to go to a manager whatever the text says. The agent has to **fetch the guest and their ticket history, choose the issue, fetch that issue's policy, decide, and write**. When the policy check rejects its decision, it has to read the reason and try again. A single prompt can't do those lookups or recover from a rejected write.

## Five example inputs and expected behaviour

| Complaint (guest, time) | Expected |
|---|---|
| "No towels in the bathroom." (G110, in-house) | Housekeeping · new · P2 · no escalation · apology, delivered in 15 min |
| "Charged for minibar I never used." (G106, checked out) | Accounts · new · P3 · no escalation |
| "Any update on the hot water?" (room 304, 10:15, ticket due 10:30) | follow-up on LKV-0101 · P2 · no new ticket · share the ETA |
| "Still no hot water after two hours!" (room 304, 12:15) | overdue LKV-0101 · **P1 · Duty Manager** · room change + breakfast |
| "My father slipped on the wet bathroom floor." (room 406) | safety_incident · **P1 · General Manager** |

## Setup

Requirements: [uv](https://docs.astral.sh/uv/) (Python 3.12 is installed automatically), and a model endpoint that speaks OpenAI Chat Completions.

```sh
uv sync                     # creates .venv from uv.lock
cp .env.example .env        # model settings; no keys in code
```

**Model endpoint (development): subAPI.** The agent talks to any OpenAI-compatible endpoint set in `.env`. In development it uses the local [subAPI](https://github.com/arjun-techjays/subAPI) gateway, which runs requests through the signed-in Claude Code CLI:

```sh
# in the subAPI checkout
cp .env.example .env
echo "SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true" >> .env
npm run doctor && npm start          # serves http://127.0.0.1:8787/v1
```

**The gateway must be running** before you run the agent or the evals. Otherwise each run ends with `status: error` and a "connection" message. To use a real provider instead, change `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `OPENAI_MODEL` in `.env`.

## Run the agent

**Quickest:** `./run_local.sh` starts the subAPI gateway if it isn't running (from `../subAPI`, or set `SUBAPI_DIR`), waits for it, and then asks for complaints one at a time. It also takes `run.py` options, `evals` or `test`:

```sh
./run_local.sh                                         # interactive
./run_local.sh --guest 304 --text "No hot water"       # one complaint
./run_local.sh evals                                   # live evals
./run_local.sh test                                    # offline tests
```

Or call the scripts directly:

```sh
uv run python run.py --guest 304 --text "No hot water in my room since morning." --now 2026-12-07T10:15
uv run python run.py --guest G101 --text "Still no hot water after two hours!"   --now 2026-12-07T12:15
uv run python run.py --guest G106 --file complaint.txt      # .txt / .eml / .md
uv run python run.py --list                                  # show the complaint log
uv run python run.py --resolve LKV-0105 --now 2026-12-07T11:00   # department marks a ticket fixed
uv run python run.py --reset                                 # back to the seed log
```

The mock data is set on **7 Dec 2026**, so `--now` sets the clock (default `2026-12-07T10:15`). `run.py` keeps the log in `state/tickets.json`, so repeat calls in a demo build on earlier ones.

The hand-written loop with no framework (Week 1, Tuesday) is in `raw_loop.py`:

```sh
uv run python raw_loop.py --guest 304 --text "No hot water since morning"
```

## Run the evals

```sh
uv run python evals/run_evals.py                 # 18 golden cases, about 5 min through subAPI
uv run python evals/run_evals.py --only c11,c12  # selected cases
uv run pytest                                    # 32 offline tests, no model calls
```

- `evals/cases.json`: golden set. Every case starts from a fresh copy of `data/tickets.json`.
- Pass/fail per case is an exact match on `ticket_logged`, `issue_code`, `ticket_type`, `linked_ticket_id`, `department`, `severity` and `escalate_to`, plus trajectory checks (`get_guest` called first, run finished within the step limit, reply drafted).
- Also reported: **first-try policy rate**, the share of cases where `log_ticket` was accepted without a REJECTED round-trip. Per-field accuracy, average latency, model calls and tokens are reported too.
- Results are saved to `evals/results/<timestamp>.json`, with a trace per case in `traces/eval-<case>.jsonl`.
- `tests/test_policy.py` re-derives every expected answer from the written rules, so the golden set can't silently drift from the policy. `tests/test_graph_offline.py` runs the graph with a scripted fake model: the rejection-retry path, bad tool arguments, and the step cap.

## Architecture

```
            run.py / evals ── complaint + guest ref + "now"
                     │
                     ▼
   ┌─────────────────────────────── LangGraph ────────────────────────────────┐
   │                                                                          │
   │  START ─▶ agent (LLM via ChatOpenAI → subAPI) ──tool calls?──▶ tools ─┐  │
   │             ▲             │ no                      (ToolNode)        │  │
   │             │             ▼                                          │  │
   │             │            END                                         │  │
   │             └────────────────────────────────────────────────────────┘  │
   │                     cap: AGENT_MAX_STEPS model calls (recursion_limit)    │
   └──────────────────────────────────────────────────────────────────────────┘
                     │ tools (Pydantic-validated args)
        ┌────────────┼──────────────────────┬────────────────────────────┐
        ▼            ▼                      ▼                            
   get_guest   lookup_issue_policy      log_ticket ──▶ policy.py check ──▶ REJECTED (reason) back to model
   guests.json   issues.json                │            or
   + tickets                                └──────────▶ write to complaint log (tickets)

   TraceRecorder (LangChain callbacks) ──▶ traces/<run_id>.jsonl
```

| File | Role |
|---|---|
| `hotel_agent/graph.py` | LangGraph graph, tool wrappers, `run_complaint()` |
| `hotel_agent/desk.py` | The three tools as plain Python (shared with `raw_loop.py`) |
| `hotel_agent/policy.py` | Hotel rules in code: ticket type, severity, escalation, compensation, deadline |
| `hotel_agent/prompts.py` | System prompt (rules, issue list, reply style, untrusted-input note) |
| `hotel_agent/schemas.py` | Pydantic schemas for tool arguments |
| `hotel_agent/tracing.py` | Per-step trace: model calls, tool calls, results, tokens, latency |
| `data/` | Mock hotel: 10 guests, 12 issue policies, 4 seed tickets |

## Trace format

Every run writes `traces/<run_id>.jsonl`:
- one `run_start` line (complaint, guest, time, model),
- one line per step: `model_call` (latency, input/output tokens, tool calls requested, text) or `tool_call` (name, args, result, latency),
- one `run_end` line (status, ticket, policy rejections, total tokens, total latency).

## Policy summary

| Rule | |
|---|---|
| **Severity** | P1 safety · P2 guest in-house/arriving or Gold · P3 otherwise · overdue/reopened/3rd report: +1 level · follow-up keeps the linked ticket's level |
| **Escalation** | General Manager: safety · Duty Manager: overdue, reopened, 3rd report, no standard fix (`other`), or the guest asks for a manager |
| **Compensation** | From `data/issues.json` only: `compensation` for new, `escalated_offer` for overdue/reopened, "Duty Manager to decide" for a 3rd report |

## Known gaps (Week 1)

- Mock data only (no real PMS). The clock is set per run.
- No cost in currency yet (subscription usage). Tokens are traced.
- Text-only complaints (`.txt/.eml/.md`). No PDFs or images.
- Week 2: tool timeouts and retries, prompt-injection test through a tool result, cost caps, confirmation before writes.
