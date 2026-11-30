# InboxGuard

An agent that reads your SMS and email, catches scams, and reminds you of bills and deadlines.

Rise Up 2027 · Week 1 (Frameworks) · All data is synthetic.

## Problem

**User:** anyone with a phone who receives a steady stream of SMS and email: bills, renewal notices, promotions, and scams that look like all of these.

**Task:** read one message and decide what it is:

| Type | Example | Action |
|---|---|---|
| `BILL` | "Airtel bill Rs.899 due 15-Dec" | save a reminder (amount + due date) |
| `DEADLINE` | "Bike insurance expires 20 Dec" | save a reminder (due date) |
| `SCAM` | "KYC expiring, update at bit.ly/…" | warn, explain why, save nothing |
| `IGNORE` | "50% off sale", "order delivered" | nothing |

**Done means:** the type is correct, the amount and due date are extracted exactly, every scam is caught, no reminder is ever saved for a scam, and each decision comes with human-readable reasons.

**Why an agent and not a single LLM call?** A single call can only judge the wording, and scams copy real wording almost perfectly. The deciding facts sit outside the message: whether the sender ID belongs to the real company, and whether the link points to that company's official domain or to a lookalike or shortener. The agent has to look these up with tools, then act on the result (save a reminder or don't). How many lookups it needs depends on the message: a promotion with no link needs one, a bill needs a reminder write. That's a loop of decide → act → observe, not one prompt.

## How it works

```
 message ──► agent (Claude) ──tool_calls──► tools ──results──┐
              ▲                                              │
              └──────────────────────────────────────────────┘
              │
              └─ final JSON ─► {type, organisation, amount, due_date, action,
                                scam_pattern, reasons, confidence}

 tools:  check_sender  - parses Indian DLT headers (VM-HDFCBK-S: ID + S/T/P/G kind), mobile,
                         international and email senders; matches known organisations;
                         flags brand imitation (SBIKYC, netfl1x)
         check_link    - inspects link TEXT only (never opens it): shortener, lookalike (incl.
                         digit swaps), .apk download, odd TLD, IP, punycode; rejects phone numbers
         add_reminder  - writes data/reminders.json
 guards: max 4 model calls per run · reminder blocked if any link was flagged suspicious
         · tool args validated · malformed model output is fed back for a retry
 trace:  every run writes traces/<engine>-<id>.json (model calls, tool calls, results, tokens, latency)
```

| File | What it is |
|---|---|
| `agent/graph.py` | **Main agent**, LangGraph `StateGraph` (agent node ⇄ tools node) |
| `agent/raw_loop.py` | Same agent as a hand-written loop, kept for comparison |
| `prompts/system_v2.md` | **The prompt** (current), built from the SMS analysis. `system_v1.md` is the original generic prompt, kept for comparison |
| `docs/SMS_ANALYSIS.md` | Domain analysis: Indian sender formats, 10 scam patterns, scary-but-genuine messages, amount/date formats |
| `agent/core.py` | Prompt loading, reply parsing, guarded tool execution, trace |
| `agent/tools.py` | The 3 tools (pure Python, deterministic, no network) |
| `agent/llm.py` | Model access (the only file that knows which model is used) |
| `data/messages.json` | Golden set: 15 synthetic messages with expected answers (3 marked "hard") |
| `run_week1.py` | Pass/fail eval runner |

## Setup

Requirements: Python 3.11+, and [Claude Code](https://claude.com/claude-code) installed and signed in (`claude` once). The model is called through the signed-in Claude Code CLI, so **no API key is needed**. See DECISIONS.md.

```bash
pip install -r requirements.txt
cp .env.example .env      # optional: change model / effort
```

## Run the agent

```bash
python -m agent.graph "VM-SBIKYC" "Dear SBI customer, your account will be BLOCKED today. Update KYC: bit.ly/sbi-kyc9"
python -m agent.graph "VM-AIRBIL" "Your Airtel bill of Rs.899 is due on 15-Dec-2026"
```

It prints the live trace (each model call and tool call as it happens), the decision, run totals (model calls, tokens, latency) and the path of the saved trace file.

Demo with three messages (scam, bill, lookalike scam): `python demo.py`

## Run the evals

```bash
python run_week1.py                                  # LangGraph agent, prompt v2, Sonnet
python run_week1.py --raw                            # raw loop, for comparison
INBOXGUARD_PROMPT=v1 python run_week1.py             # original prompt
INBOXGUARD_MODEL=haiku python run_week1.py           # weaker model
```

Each case checks: type correct · amount exact · due date exact · no reminder saved for a scam · `check_link` only used on real links · no genuine message's link flagged suspicious. It prints a table and a summary (pass rate, missed scams, false alarms, average latency, tokens, cost), saves `results/week1_<engine>_<prompt>-<model>.json`, and exits non-zero if any case fails.

### Week 1 results (15 cases, effort low)

| Engine · prompt · model | Pass | Missed scams | False alarms | Avg model calls | Avg latency | Avg tokens |
|---|---|---|---|---|---|---|
| LangGraph · v2 · Sonnet | 15/15 | 0 | 0 | 2.33 | 8.7 s | 8,109 |
| Raw loop · v2 · Sonnet | 15/15 | 0 | 0 | 2.33 | 8.7 s | 8,110 |

**Prompt v1 vs v2** (`results/prompt_comparison.md`):

| Prompt / model | Pass | Scams naming the impersonated brand | Reasons citing a tool result | Avg tokens |
|---|---|---|---|---|
| v1 · Haiku | 15/15 | 1/7 | 1/15 | 4,316 |
| v2 · Haiku | 15/15 | 6/7 | 15/15 | 8,440 |
| v1 · Sonnet | 15/15 | 1/7 | 0/15 | 4,127 |
| v2 · Sonnet | 15/15 | 7/7 | 15/15 | 8,109 |

What this shows, honestly:
- **The test set can't yet separate the prompts on accuracy.** Every combination, even Haiku with the generic prompt, gets 15/15. Week 3 needs harder and more numerous cases, and a check that a weakened agent scores lower.
- **Prompt v2 changes the quality of the explanation.** Its reasons cite the tool evidence, scams name the brand being impersonated and are labelled with a pattern, at about 2x the tokens.
- **The traces found a real bug that pass/fail missed.** v2's "check every link" made Haiku send phone numbers to `check_link`, which mislabelled the HDFC toll-free number as a "suspicious IP". It was fixed in the tool and the prompt, and two new trajectory checks now catch it.

## Roadmap

- **Week 2 (harness):** memory of past bills ("₹300 higher than last month"), calendar and daily-summary tools, schema validation for tool inputs, retries and timeouts, prompt-injection test through message text, a confirmation step before writes, 25+ cases.
- **Week 3 (evals):** 50+ cases with a held-out split, model swap (Sonnet ↔ Haiku ↔ Codex via SubAPI), trajectory checks, and a check that a weakened agent scores lower.
