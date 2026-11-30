# Finance Agent

A personal finance agent you talk to in the terminal. Tell it what you spent, paste a bank SMS, or ask where your money went.

Rise Up 2027, Engineering track. Week 1: agent frameworks.

## The problem

**User.** One salaried person in India who pays for most things by UPI or card and gets a bank SMS for every transaction.

**Task.** Keep a daily record of spends and income without opening a spreadsheet, and answer questions about it ("how much on food this month?").

**Done looks like.**
- A typed spend ("spent 200 on lunch") is saved with the right amount, type, category and date.
- A pasted bank alert is saved with the amount the bank stated, never a guessed one.
- A question is answered with a total that matches the database exactly.
- An OTP message, or a message with no amount, saves nothing.

**Data.** Everything in this repo is synthetic: `data/seed_transactions.json` and `data/synthetic_sms.txt`. No real accounts, messages or people.

## Why this needs an agent and not a single model call

A single call can turn "spent 200 on lunch" into JSON, but it cannot do the rest. The number of steps depends on the input, and later steps depend on earlier results. A bank SMS has to be parsed first, and only if the parse says it is a real transaction is anything saved. A message such as "Uber cost 180 today, what is my transport total for December now?" needs a write and then a read that includes that write. Totals must come from the database, not from the model's arithmetic, so the model has to ask for them and then use what comes back. When a tool refuses (a future date, an amount the user never typed), the model has to read the refusal and change course, usually by asking the user. That is a loop with tools, which is what an agent is.

## Five example inputs and the behaviour expected

| # | Input | Expected behaviour |
|---|-------|--------------------|
| 1 | `spent 200 on lunch` | Saves an expense of Rs 200, category food, dated today |
| 2 | `Rs.450.00 debited from A/c XX1234 on 04-12-26 to SWIGGY. UPI Ref 412345678901` | Parses the alert, then saves an expense of Rs 450, category food, dated 2026-12-04 |
| 3 | `482913 is your OTP for a transaction of Rs 2,000.00 at FLIPKART` | Saves nothing and says it is an OTP, not a completed transaction |
| 4 | `I bought some groceries` | Saves nothing and asks for the amount |
| 5 | `How much did I spend on food in November 2026?` | Calls the summary tool and answers Rs 1,070 (with the seed data) |

These five, plus ten more, are the golden set in `evals/golden.json`.

## Setup

Requires Python 3.11 or newer.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

On macOS or Linux use `source .venv/bin/activate` and `cp`.

`requirements.txt` holds one package, PydanticAI, used by the default agent. If it is not installed, or cannot load, the agent falls back to the hand-written loop, which needs only the standard library.

The agent talks to any OpenAI-compatible Chat Completions endpoint. The default in `.env.example` is a local [SubAPI](https://github.com/arjun-techjays/subAPI) gateway on `http://127.0.0.1:8787/v1`, which runs on a signed-in Claude Code and needs no API key. Start the gateway first (see its README), or point `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `OPENAI_MODEL` at another provider.

## Run the agent

```
python -m finance_agent seed
python -m finance_agent chat
python -m finance_agent ask "spent 200 on lunch"
```

`seed` loads 21 synthetic transactions so questions have something to answer. `chat` is interactive; `ask` sends one message and exits.

There are two implementations of the same agent. Pick one with `--agent`:

| Name | What it is |
|------|------------|
| `pydantic` (default) | The agent on PydanticAI |
| `raw` | The loop written by hand, no framework |

Every run prints its trace as it happens and saves it to `traces/run-<id>.json`. This is a real run of a pasted bank alert (long lines shortened here):

```
  [1] model    5382 ms  in=2941 out=163    calls parse_bank_sms
  [2] tool        0 ms  parse_bank_sms({"text": "Rs.450.00 debited from A/c XX1234 on 04-12-26 to SWIGGY. ...}) -> {"ok": true, "type": "expense", "amount": 450.0, "merchant": "SWIGGY", "date": "2026-12-04", "account_tail": "1234"}
  [3] model    3702 ms  in=3209 out=160    calls add_transaction
  [4] tool        5 ms  add_transaction({"amount": 450.0, "type": "expense", "category": "food", "merchant": "SWIGGY", ...}) -> {"ok": true, "id": 1, ...}
  [5] model    4269 ms  in=3485 out=107    answers
  = done: 3 model call(s), 2 tool call(s), 9635 in / 430 out tokens, 13413 ms

Recorded: Rs 450 expense at SWIGGY under food on 2026-12-04.
```

The saved JSON for that run is in [docs/sample_trace.json](docs/sample_trace.json).

## Run the evals and tests

```
python evals/run_evals.py
python evals/run_evals.py --agent raw
python evals/run_evals.py --case sms-upi-debit --verbose
python -m unittest discover -s tests
```

- **Evals** need the model endpoint. They run the 15 golden cases, each on a fresh database with "today" fixed at 2026-12-04, and print pass or fail per case. A case passes on what ended up in the database, which tools were called, and whether the answer contains the right number. The report is written to `evals/results/`.
- **Unit tests** need no model. They cover the SMS parser, tool validation, the totals behind the golden set, and both agents driven by a scripted fake model. The three PydanticAI tests are skipped if the package is not installed.

### Results on 2026-12-04

One run of each agent, through SubAPI, model `claude` (Sonnet at low effort, SubAPI's default):

| Agent | Passed | Average time per case |
|-------|--------|-----------------------|
| `raw` | 15 of 15 | 9.0 s |
| `pydantic` | 15 of 15 | 9.1 s |

Reports: `evals/results/last_run_raw.json` and `evals/results/last_run_pydantic.json`.

A clean sweep on a single run means the set is too easy to tell the two agents apart, not that the agent is finished. The checks are crude, each case ran once, and there are no adversarial inputs yet. Latency is dominated by SubAPI starting a new CLI process for every model call (4 to 5 seconds each); a logged spend costs two model calls and a pasted alert costs three.

## Architecture

```
  you ──► __main__.py (chat / ask)
              │
              ▼
        agent loop  ◄────────────►  model endpoint (OpenAI-compatible; SubAPI by default)
   (pydantic_agent.py,
    or raw_agent.py)
              │  tool calls
              ▼
          tools.py ── validates every argument, returns errors as sentences
          │      │      │
          ▼      ▼      ▼
   parse_bank_sms   add_transaction   get_summary
      (sms.py,         │                  │
     regex only)       ▼                  ▼
                     db.py ── SQLite, amounts stored as whole paise

  trace.py records every model call and tool call (tokens, latency) ──► traces/*.json
```

| File | What it does |
|------|--------------|
| `finance_agent/pydantic_agent.py` | The default agent, on PydanticAI. Tool schemas come from type hints; the framework runs the loop |
| `finance_agent/raw_agent.py` | The loop written by hand: model call, tool calls, tool results, repeat, with a step limit |
| `finance_agent/llm.py` | The raw loop's model call: one HTTP request, no SDK, no retries |
| `finance_agent/tools.py` | The three tools, their schemas and argument checks |
| `finance_agent/sms.py` | Bank alert parser. Pattern matching only, so the amount never depends on a model |
| `finance_agent/db.py` | SQLite storage and totals |
| `finance_agent/trace.py` | Step-by-step trace, printed live and saved as JSON |
| `finance_agent/prompt.py` | The system prompt, shared by every agent implementation |
| `evals/` | Golden set and pass/fail runner |
| `spikes/` | The two framework spikes behind the choice in DECISIONS.md |

Two rules are enforced in code, not only in the prompt:

- **No invented amounts.** `add_transaction` refuses any amount that does not appear in what the user typed or in a parsed bank alert.
- **OTPs are never recorded.** `parse_bank_sms` rejects anything that looks like an OTP or verification message.

The agent has no tool to edit or delete, so it cannot destroy data.

See [DECISIONS.md](DECISIONS.md) for why it is built this way.
