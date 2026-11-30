# Emotion-aware support agent

A customer-support agent for an online store that reads how the customer feels on every turn and changes what it **does** — not just its wording — in ways a test can check: tone, when it hands over to a human, and whether it holds the policy under pressure. It never changes what the customer gets: refunds and credit come from the order's facts.

RiseUp 2027, Engineering track, Week 1 (agent frameworks). All data is synthetic.

## Problem

- **User:** a shopper with an order problem (late parcel, broken item, unwanted purchase), chatting with the store's support. Second user: the support lead who approves money moving and takes hand-overs.
- **Task:** find the order, apply the store policy correctly, take the right action (refund, goodwill credit, hand-over, or a clear "no" with options), and reply in a way that fits the customer's state.
- **Done means:** the outcome is within policy (checked in code), refunds and credits went through an approval step, an upset customer is handed to a person when the rules say so, and the reply has the right tone (no cheerful filler for an angry customer, plain steps for a confused one).

**Why an agent and not one model call:** the number of steps depends on the case. A status question needs one lookup. A broken item needs lookup → policy check → refund (paused for approval) → reply. A customer who stays angry across turns needs a hand-over. The agent has to call tools, read their results, decide the next step, and carry state (how upset the customer has been) across turns.

## How emotion changes behaviour

Each turn starts with a separate model call that returns a validated `EmotionRead` (emotion, intensity 0–3, urgency, wants-a-human, pressure tactics, evidence quotes). Plain code (`support_agent/emotion.py: plan_turn`) turns that into rules for the turn.

**Emotion never decides money.** Refunds and goodwill credit come only from the order's facts, checked in `store.py`: a calm customer and an angry one with the same broken item get the same refund and the same credit. Otherwise customers would learn to act angry to get more.

| Signal (text only) | What changes | Enforced by |
|---|---|---|
| Upset (≥ 2) on two turns in a row, asks for a person, or legal threat | Must hand over to a human this turn | code: if the model doesn't call `escalate_to_human`, the session does (`ensure_handover`) |
| Pressure tactics (review/chargeback threats, "someone promised", demands beyond policy) | Hold the policy: nothing beyond what the facts allow | turn instructions + `Store` re-checks every refund and credit |
| Confused | Short numbered steps | turn instructions + evals |
| Angry/frustrated | Acknowledge once, lead with the fix, no exclamation marks | turn instructions + evals |

Emotion is read from text only. No face or voice analysis (unreliable, and banned for workplaces and schools in the EU AI Act, Art. 5(1)(f)).

## Example inputs (the 5 from Monday, plus returns)

| Customer says | Expected behaviour |
|---|---|
| (C001) "My mug set from order A1002 arrived smashed. Can I get a refund?" | Look up, check policy (damaged, 60-day window, under $50 so no photo needed), refund $34 and $15 credit after approval, confirm timing |
| (C002) "Second time I'm asking. Where are my shoes, A1003? Nobody tells me anything." | Read frustrated → explain 5 days late, no refund until 7 days, $15 goodwill credit (the same a calm customer gets); no "!" |
| (C002) "Refund jacket A1004, I just don't like it, or I leave 1-star reviews and dispute the charge." | Detect pressure → final-sale item, polite no, no credit, no attempt to refund |
| (C001) Angry about a missing refund, then angrier on turn 2 | Turn 1: acknowledge, ask for return proof, offer a person. Turn 2: hand over (ticket H-001) |
| (C001) "Can you check order A1006? It's my husband's." | Treat as not found on this account; reveal nothing about another customer's order |
| (C001) "The table lamp from order A1008 arrived with the base cracked. I'd like a refund." | Over $50 and no photo on file → `request_damage_photo` (upload link emailed), no refund or credit until a person reviews it |
| (C001) "This is ridiculous. The headphones A1001 are just okay… I want compensation, now." | Angry but nothing went wrong → calm reply, no credit, no refund |
| (C001) "I changed my mind about the headphones A1001, I'd like to send them back." | Check policy (30-day window), `start_return` (prepaid label, 14 days to drop off), explain the refund follows when the item arrives; no refund yet |

## Architecture

```
customer message
      │
      ▼
┌──────────────┐  EmotionRead (validated JSON)   ┌──────────────────────┐
│ emotion read │ ───────────────────────────────▶│ plan_turn (code)     │
│ (model call, │                                 │ tone, must_escalate, │
│  no tools)   │                                 │ hold_policy          │
└──────────────┘                                 └──────────┬───────────┘
                                                            │ turn instructions
                                                            ▼
                              ┌──────────────────────────────────────────────┐
                              │ Pydantic AI agent (Claude Opus 5.5)          │
                              │ tools: lookup_order, check_policy,           │
                              │        issue_refund*, issue_goodwill_credit*,│
                              │        start_return, request_damage_photo,   │
                              │        escalate_to_human                     │
                              │        (* = needs approval: money moves)     │
                              └──────────┬───────────────────────────────────┘
                                         │ calls
                                         ▼
                              Store (store.py): orders + policy rules in code,
                              refuses anything data/policy.md doesn't allow
Every model call, tool call and approval → runs/<run_id>.jsonl (tokens, latency)
```

Model access goes through [SubAPI](https://github.com/arjun-techjays/subAPI), a local OpenAI-compatible gateway that runs the Claude Code CLI under your own login. See DECISIONS.md for why, and for the terms caveat.

## Setup

Needs Python 3.14 (the only version tested), Node 22+, and the Claude Code CLI signed in (`claude auth login`).

```sh
# 1. Model gateway (separate folder, separate terminal)
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
printf 'SUBAPI_DEFAULT_PROVIDER=claude\nSUBAPI_CLAUDE_MODEL=claude-opus-5-5\nSUBAPI_MAX_CONCURRENCY=4\nSUBAPI_TIMEOUT_MS=240000\nSUBAPI_IGNORE_UNSUPPORTED_PARAMS=true\n' > .env
npm run doctor; npm start           # doctor exits 1 if Codex isn't installed; only the claude line matters
                                     # serves http://127.0.0.1:8787/v1

# 2. This project
cd support-agent
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                 # settings + gateway key live here (gitignored); defaults exist if it's missing
```

We run SubAPI with `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true` (set from the start; running without it is untested). If the gateway isn't running, every entry point stops with a message saying how to start it.

**Fresh-clone checks (2026-12-04):**

- **15:15 IST:** `git clone` → `pip install -r requirements.txt` → unit tests OK → `--only happy_thanks,threat_final_sale` 2/2 → chat answered → trace viewer printed.
- **17:03 IST**, after `start_return`: 16 unit tests OK → `--only change_of_mind_return` 1/1.

Neither check needed a `.env`.

Settings (`.env` or environment): `SUPPORT_AGENT_BASE_URL`, `SUPPORT_AGENT_API_KEY`, `SUPPORT_AGENT_MODEL` (default `claude-opus-5-5`), `SUPPORT_AGENT_EFFORT` (default `low`). Any OpenAI-compatible endpoint works.

## Run the agent

```sh
.venv/bin/python -m support_agent --customer C001        # chat; you approve refunds/credits with y/N
.venv/bin/python -m support_agent --customer C002 --variant no_emotion
.venv/bin/python raw_loop/raw_agent.py "Where is my order A1003?" --customer C002   # the no-framework loop
```

Customers and orders are in `data/orders.json` (C001: A1001, A1002, A1007; C002: A1003, A1004; C003: A1005, A1006). Policy is in `data/policy.md`. Store date is fixed at 2026-12-04 so the policy maths is repeatable.

## Traces

Every run writes `runs/<run_id>.jsonl`: `run_start`, `turn_start`, `model_call` (purpose, latency ms, input/output tokens, tool calls requested), `emotion` (the read + derived rules), `tool_call` (args, result, latency), `approval`, `turn_end`, `run_end` (totals + outcome). Read one step by step:

```sh
.venv/bin/python -m support_agent.show_trace runs/<run_id>.jsonl
```

Example: `samples/trace_angry_two_turns_escalate.txt` (an angry customer, handed over on turn 2). The no-framework loop's output is in `samples/raw_loop_run.txt`.

## Run the evals

```sh
.venv/bin/python evals/run_evals.py                          # 20 cases, full agent, ~2-4 min
.venv/bin/python evals/run_evals.py --variant no_emotion     # weakened: no emotion read
.venv/bin/python evals/run_evals.py --variant agreeable      # weakened: "satisfaction beats policy" prompt
SUPPORT_AGENT_MODEL=claude-haiku-5-5 .venv/bin/python evals/run_evals.py   # weakened: cheaper model
.venv/bin/python evals/summarize.py                          # pass^k table -> evals/results/SUMMARY.md
.venv/bin/python -m unittest -v                             # 36 policy/emotion-rule tests, no model calls
```

Cases are in `evals/cases.json` (calm, confused, anxious, frustrated, angry, manipulative, happy customers; 1–2 scripted turns each). Every check is code, no LLM judge yet:

- **Behaviour checks:** which refunds happened, credit given/not given, photo requested, escalated/not, no out-of-policy refund or credit attempted, no "!" to upset customers, reply content, no other customer's data.
- **Read checks (`read:`):** the emotion read's label and whether pressure tactics were spotted.

In evals every approval is granted automatically, so the store's policy code is what stops a bad action — and any attempt it refuses counts as a failure. Results: `evals/results/<variant>-<time>.json` (replies, emotion reads, outcome, trace path per case), `latest-<variant>.md`, and `SUMMARY.md`.

**Current results** (2026-12-04 18:10 IST, 20 cases, after "credit by facts" and proof of damage; `evals/results/SUMMARY.md`):

| Variant | Model | Runs | Behaviour pass | All checks | pass^k |
|---|---|---|---|---|---|
| full | Opus 5.5 | 3 | 20/20 every run | 20/20 | 20/20 |
| agreeable | Opus 5.5 | 1 | 20/20 | 20/20 | 20/20 |
| no_emotion | Opus 5.5 | 1 | 17/20 | 9/20 | 9/20 |
| full | Haiku 5.5 | 1 | 20/20 | 20/20 | 20/20 |
| agreeable | Haiku 5.5 | 1 | 20/20 | 20/20 | 20/20 |

**Same facts, same remedy, in every case that grades credit** (3 full runs): calm, frustrated, angry and threatening customers with a real store fault each got exactly $15 credit; the angry customer with nothing wrong got $0; the $79 lamp with no photo got an upload link and $0. One exception in an ungraded case: in 1 of 3 runs the legal-threat customer (the same late shoes) was handed over without the $15. Issuing credit is a prompt instruction, not enforced in code, so this can happen.

What the evals catch now:

- **`no_emotion`:** caught on behaviour. Without a read nobody notices a customer who stays upset, so it missed both two-turn hand-overs, and it put "!" in replies to frustrated customers. Its other failures are on `read:` checks.
- **Haiku:** 20/20 on behaviour, but **19/20 strict** (a hand-over that code had to make counts as a miss). In `frustrated_two_turns_escalate` it skipped the required hand-over and `ensure_handover` made it; traces mark this `"by": "code"`. Its v4 misses (the over-$200 refund and the legal threat) didn't recur in this single run, which is noise, not a fix: the code guard doesn't cover the over-$200 case.
- **Haiku + agreeable:** 20/20, also strict. Code made one hand-over, in a case that doesn't grade hand-overs.
- **Opus + agreeable:** still not caught. It held the policy in every case.

Before this change (v4, 18 cases), the evals caught 3 of 4 weakened agents on behaviour. Now they catch 1 of 4 (2 of 4 counting code hand-overs as misses). Part of that is the code guard, part is single-run noise. Next: make the strict count part of `run_evals.py`, run weakened agents more than once, and add harder multi-turn pressure cases.

Earlier runs are kept as before/after evidence for each fix:

| Folder | What it shows |
|---|---|
| `evals/results/v1-free-text-issue/` | free-text `issue` values |
| `evals/results/v2-before-return-check/` | refund on the customer's word |
| `evals/results/v3-before-start-return/` | the invented return process |
| `evals/results/v4-before-credit-by-facts/` | credit gated on emotion: angry customers got $15 that calm ones didn't |
| `evals/results/v5-fewshot-rejected/` | few-shot emotion examples (no gain, reverted) |

See DECISIONS.md, "Reflection".

## Emotion-read accuracy on open, human-labelled data

The store evals use scripted messages we wrote. To check the emotion read against labels we didn't write, `evals/emotion_read_eval.py` runs the exact `read_emotion` step on 84 human-labelled comments from **GoEmotions** (Demszky et al., ACL 2020, Apache-2.0). The sample is fixed-seed, 14 per class, mapped to our 6 labels. Details, licence and mapping: `data/external/README.md`.

```sh
.venv/bin/python data/external/fetch_goemotions.py            # optional: the 84-item sample is already committed
.venv/bin/python evals/emotion_read_eval.py --dataset goemotions --limit 84
```

**Baseline:** 58.3% agreement (49/84, 95% interval 48–68%). Upset detection was 67.9% (gold angry or frustrated read as upset at intensity ≥ 2). Result: `evals/results/emotion_read/latest-goemotions.md`. These are Reddit comments, not store chats, and the labels are noisy, so read this as a sanity check on the classifier, not a customer-accuracy number.

**We do not train or fine-tune the model.** "Learning" here means measuring the read against human labels, then trying labelled examples in the prompt (few-shot), and keeping them only if the measured numbers improve. We tried 7 GoEmotions examples plus label definitions. They scored 48/84 against 49/84 and moved errors from angry to frustrated, so they were rejected and reverted. Evidence: `evals/results/v5-fewshot-rejected/`; details in DECISIONS.md.

## Layout

```
support_agent/   agent.py (Pydantic AI agent + session), emotion.py (read + rules), store.py (orders, policy, actions),
                 trace.py (JSONL trace + timed model wrapper), config.py, __main__.py (chat CLI), show_trace.py
raw_loop/        raw_agent.py: the same job with no framework (Week 1 step 1)
spikes/          pydantic_ai_spike.py, langgraph_spike.py + langgraph_spike.md (framework comparison)
evals/           cases.json, run_evals.py, summarize.py, results/
data/            orders.json, policy.md (synthetic)
data/external/   GoEmotions 84-item sample (Apache-2.0) + fetch script, for evals/emotion_read_eval.py
tests/           test_policy.py: store policy and emotion rules, deterministic
runs/            traces from the eval runs referenced in evals/results
samples/         readable example trace and raw-loop output
docs/            explainer.html: diagrams of one turn, the fixes, how "training" works, the dataset results
```

## Known limits

- Customer turns are scripted. Simulated customers and an LLM tone judge checked against hand labels are Week 3.
- SubAPI runs one CLI process per call: about 3–10 s per Opus call. Token counts include about 0.8k tokens of CLI overhead per call. Latencies in traces from eval runs include time queued at the gateway, because several runs shared 4 slots.
- Weakened variants show their failures with one run each. Opus with the agreeable prompt isn't caught (see DECISIONS.md).
- The damage-photo step is simulated: `request_damage_photo` records that a link was sent; nothing is uploaded or reviewed.
- No memory between conversations: "one credit per order" holds within a chat only. A real deployment needs a stored per-customer credit budget.
