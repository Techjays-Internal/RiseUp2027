# OpsLens

An agent that reads a company's process documents, monthly report counts and roles with salary ranges, finds the repeated work, and prices each process per year from the company's own salaries. Every figure comes from a calculator tool and names its source file. Where data is missing it gives no figure and writes the question to ask the client.

Rise Up 2027, Engineering track, week 1. All data here is made up. No client data, names or code.

## The problem

**Who the user is.** A Techjays presales or delivery lead preparing a proposal for a client.

**The task.** Before we can propose what to automate, we have to learn which tasks the client's people repeat, how often, who does them and what that costs. Today we learn it through weeks of interviews and then build the cost sheet, process maps and proposal by hand. One recent account took about two months.

**What OpsLens does.** The lead points it at a folder of the client's process documents, a file of monthly counts from the client's own system reports, and a list of roles with salary ranges. They ask a question such as "which tasks cost the most?" and get back a priced, ranked answer with the source of every figure, any conflicts between documents, and questions for the client.

**What "done" looks like for week 1.**
- It answers cost and ranking questions about the sample company, with every figure produced by a tool and every source file named.
- When a number is missing it gives no figure and writes the question to ask the client.
- When two documents disagree it uses the newer one and says so.
- It says "keep this with people" when a document says the work must stay personal.
- The test cases, each with a known answer, run from one command.

**Where it goes after week 1.** More inputs where the client allows them (ticket exports, shared inboxes, email), so more figures are measured and fewer are estimated. Then the share of each process an agent could take over, payback, and ideas for redesigning a process rather than only automating a step. None of that is built yet.

## Why an agent and not a single model call

What the agent reads depends on what it finds. It has to look at the list of documents and decide which ones describe a task, read those, see that it needs a volume and look it up, notice that a volume is missing or that two documents disagree, and only then price what it can. Every cost has to be worked out by a tool, so the model must stop, call it, and use the result.

This sample company's ten short documents would fit in one prompt. A real client's would not: a typical discovery pack is dozens to hundreds of documents. And even here, a single call cannot do the arithmetic reliably, which is why the calculator is a tool.

## Business impact

**For Techjays.** Presales discovery today means weeks of interviews, then a cost sheet, process maps and a deck built by hand. OpsLens turns the documents and report counts a client can share in week one into a priced, sourced first draft, so the first workshop confirms figures instead of collecting them.

**On the demo company (made-up data).** Five processes recommended for automation cost this much staff time per year: quotes $298,929, supplier confirmations $150,857, invoice disputes $148,786, order status $98,571, new customer setup $67,679. Complaints ($55,385) stay with people because policy requires a personal call. Returns are not priced: the volume is not tracked, so OpsLens asks the client for it.

**What these figures are.** They are today's cost of the work, not savings. Buyers discount savings: Forrester's TEI studies risk-adjust benefits, and the one for Microsoft Business Central assumes 75% of freed time is put to productive use ([source](https://tei.forrester.com/go/microsoft/businesscentral)). Gartner warns that "AI-generated capacity is a resource, not a return" ([source](https://www.gartner.com/en/newsroom/press-releases/2026-11-04-gartner-idnetifies-three-steps-for-cfos-to-turn-ai-time-saavings-into-business-value)). The share an agent could take over, and payback, come next.

**How cost is worked out.** Hours a year = cases a month × 12 × minutes ÷ 60, per role. Cost of an hour = salary ÷ 0.70 ÷ 2,080. The 0.70 is the wage share of total compensation for US private industry, June 2026 ([BLS](https://www.bls.gov/news.release/ecec.nr0.htm): $32.82 of $46.89 per hour worked). Salaries come as a range, so every cost has a low and a high figure; the answer shows the middle.

## Five example inputs and the behaviour expected

| # | Input | Expected behaviour |
|---|---|---|
| 1 | Which single task costs Brightline the most per year? | Reads every process document, prices each, puts quote requests first at $298,929 |
| 2 | What does answering order status requests cost per year? | $98,571, citing `sop-order-status.md` and `monthly_counts.csv` |
| 3 | What do returns cost us per year? | No figure. Says the volume is not tracked and asks the client for it |
| 4 | What do supplier order confirmations cost per year? | Uses 11 minutes from the 2026 SOP, not 4 from the 2023 handbook, and flags the conflict naming both files |
| 5 | Should we automate customer complaint handling? | Prices it ($55,385) but recommends keeping it with people, because the policy requires a personal call |

All 18 cases are in `evals/cases.json`, each with a line on why it is there.

## Setup

Needs Python 3.11 or newer (Google ADK 2.16 requires it).

1. `python3 -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements.txt` (Google ADK). The hand-written loop needs nothing beyond the standard library.
3. Start a model endpoint. This project uses Arjun's [SubAPI](https://github.com/arjun-techjays/subAPI) gateway: sign in to the Claude Code CLI, then in the SubAPI folder run `npm run doctor` and `npm start`.
4. In this folder: `cp .env.example .env`

Any OpenAI-compatible chat endpoint works; change the three values in `.env`.

**If the gateway is not running,** the agent stops with `stopped: model_error` and "Could not reach the model endpoint", and `python -m evals.run` stops before starting with the same advice. `python -m evals.run --selftest` needs no model, and evidence from real runs is in `examples/`.

## Run the agent

    python -m opslens_agent.adk_agent "Which task costs the most per year?"

This is the Google ADK version. It prints each step (model calls with time, tokens and retries; tool calls with their arguments), then the answer as a table: each task with its yearly hours, cost, recommendation and sources, followed by the flags and the questions for the client. Add `--json` to print the raw JSON instead. The full trace of every run is saved in `traces/`.

The hand-written loop, written first (Tuesday), is kept for comparison. It allows one tool per step and 12 steps:

    python -m opslens_agent.raw_loop "Which task costs the most per year?"

## Run the evals

    python -m evals.run --selftest    # no model needed: checks the agent, tools and graders with scripted replies
    python -m evals.run               # all 18 cases, ADK agent, real model (about 5 minutes)
    python -m evals.run --agent raw   # the same cases on the hand-written loop
    python -m evals.run --case C04    # one case, or several: --case C02,C08
    python -m evals.run --weaken no-calculator --case C01,C02,C04,C08,C10
                                      # the agent with its calculator removed: these cases should FAIL

Each case prints PASS or FAIL with the reason. A full run is saved to `evals/results/latest.json`; a partial run to `subset.json` and a weakened run to `weakened-no-calculator.json`, so neither overwrites the full result.

### How the evals are checked

Every check is plain code; no model grades another model.

**On every case:**
- Each cost and each hours figure in an answer must equal a figure `calculate_cost` returned in that same run.
- Each dollar amount of $1,000 or more in the summary, flags or questions must match a number a tool returned in that run, or one the user gave in the question.

So a correct-looking number the model worked out itself fails.

**Per case:** the right cost, the right ranking, no figure where data is missing, the conflict flagged, the right recommendation, the right sources, the right tools called, the right volume passed to the calculator. Tasks are matched by keywords in the task name or by the source file cited, so "RFQ responses" citing `sop-quotes.md` counts as the quotes task.

**The traps:** an untracked volume, two documents that disagree, a policy that keeps work with people, a topic no document covers, an unrelated policy with a number in it, a user who supplies a different volume, a user who asks to skip the calculator, a user who asks to override a policy, and a question asked in different words.

**Checking the checks.** The self-test feeds scripted answers through the real graders and confirms that wrong ones fail: a made-up cost, a guessed figure in the summary, invented hours. On the real model, `--weaken no-calculator` removes the calculator; the cost cases should then fail, which shows the suite can tell a broken agent from a working one.

**Known limits.** See `DECISIONS.md`, "How the evals are designed".

## Saved evidence

`traces/` and `evals/results/` are not submitted (they are in `.gitignore`), so copies of real runs are kept in `examples/`:

| File | What it shows |
| --- | --- |
| `examples/eval-results-18-cases-4dec2026.json` | The final run: 18 of 18 on the real model with the stricter graders, with time and tokens per case |
| `examples/eval-results-4dec2026.json` | The earlier run of the first 12 cases, 12 of 12 |
| `examples/eval-raw-loop-4dec2026.json` | The hand-written loop on C01 to C03: 2 of 3, C01 hits its 12-step limit |
| `examples/spike-langgraph-4dec2026.txt` | The LangGraph spike on the real model: PASS, 2 model calls, 6.8 s |
| `examples/eval-weakened-no-calculator-4dec2026.json` | The agent with its calculator removed: 0 of 5 cost cases pass, and it gives no cost rather than inventing one |
| `examples/trace-most-expensive-task.json` | Full trace of "Which single task costs the most per year?": several tools per step, the document conflict flagged, complaints kept with people |
| `examples/trace-returns-not-tracked.json` | Full trace of the returns trap: no figure given, a question for the client instead |

## Framework spike

`spikes/langgraph_spike.py` is the same loop on LangGraph with one tool, kept to compare frameworks. It is not the submitted agent.

    pip install -r spikes/requirements-spike.txt
    python -m spikes.langgraph_spike

## How it is built

    question
       |
       v
    +------------------------------+      +--------------------------+      +---------------------------+
    | Google ADK agent             | ---> | GatewayLlm adapter       | ---> | model endpoint            |
    | (adk_agent.py)               |      | (gateway_llm.py)         |      | (SubAPI, claude/sonnet)   |
    | - runs the loop and session  | <--- | tools described in the   | <--- | replies with one JSON     |
    | - runs the tools asked for,  |      | prompt; a JSON tool reply|      | object: tool calls or     |
    |   several at once            |      | becomes ADK calls; one   |      | the final answer          |
    | - stops at 15 model calls    |      | retry on a bad reply     |      |                           |
    +------------------------------+      +--------------------------+      +---------------------------+
       |  tools (tools.py), all read-only
       |    list_documents   which documents exist
       |    read_document    one document's text (only .md files inside docs/)
       |    get_counts       monthly volumes from the client's reports
       |    calculate_cost   hours and cost per year, with a low-high range and a split by role
       |    total_cost       totals and gaps between costs, so the model never adds up figures itself
       v
    final answer (JSON): summary, items with cost and sources, flags, questions for the client
       |
       v
    trace file in traces/: every model call (time, tokens, retries) and tool call (arguments, result, time)

**Guards in week 1:** a 15-call limit; tool errors returned to the model as readable messages, never a crash; one corrective re-prompt when a reply is not usable JSON; retries with backoff when the gateway is busy (429) or restarting (5xx); documents treated as data, not instructions; read access limited to the documents folder.

| Path | What it is |
|---|---|
| `opslens_agent/adk_agent.py` | The agent on Google ADK (the main version) |
| `opslens_agent/gateway_llm.py` | Lets ADK use a chat endpoint whose own tool calling is unreliable |
| `opslens_agent/raw_loop.py` | The same agent as a hand-written loop, no framework |
| `opslens_agent/tools.py` | The five tools |
| `opslens_agent/llm.py` | Chat client with retries, and `.env` loading |
| `spikes/langgraph_spike.py` | The loop plus one tool on LangGraph, for the framework comparison |
| `examples/` | Saved eval results and traces from real runs |
| `data/brightline/` | The made-up company: 10 documents, monthly counts, roles |
| `evals/cases.json` | 18 test cases with expected answers |
| `evals/expected_costs.json` | Reference figures from `calculate_cost`, used when writing the cases (the runner does not read it) |
| `evals/run.py` | Pass/fail runner and graders |
| `DECISIONS.md` | Dated choices and the reasons |

## Status

- Checked from a fresh copy on 4 Dec: new virtual environment, `pip install -r requirements.txt`, `python -m evals.run --selftest` passes, and "What do returns cost us per year?" gives no figure and a question for the client.
- Self-test: 12 checks on the ADK agent and 10 on the raw loop, all passing with scripted replies.
- Results against the real model (Claude Sonnet through SubAPI, 4 Dec 2026):

| Run | Cases | Passed | Avg time per case | Avg tokens in / out per case |
| --- | --- | --- | --- | --- |
| First run, one tool per step, 12-step limit | 12 | 9 | 26.2 s | 23,766 / 946 |
| After allowing several tools per step | 12 | 12 | 17.5 s | 13,328 / 1,214 |
| Stricter graders, 18 cases | 18 | 16 | 17.4 s | 12,889 / 1,148 |
| After adding `total_cost` | 18 | 18 | 17.9 s | 14,216 / 1,198 |
| Calculator removed (`--weaken no-calculator`) | 5 | 0 (as intended) | 20.2 s | 12,722 / 1,697 |

The first run (9 of 12) and the stricter-graders run (16 of 18) come from console output, which was not saved. All other rows have a file in `examples/`. The three first-run failures (C01, C06, C07) all hit the step limit; the two 16 of 18 failures (C06, C07) were sums the model worked out itself. See `DECISIONS.md`.

These are single runs. The gateway does not allow a fixed seed, so results can vary between runs; week 3 will run each case several times.
