# Sukhamano

An agent that checks in on elderly parents every day on WhatsApp, notices when something is off
across days, and tells the family before it becomes a crisis. Built with LangGraph.

## The problem

**User:** an elderly parent who takes daily medicine, and the adult child who looks after them from
another city. **Task:** every day, find out whether the medicine was taken and whether a symptom is
building up, and tell the family early, with a reason they can act on. **Checkable outcome:** for a
given run of replies, the agent's decision (all good, follow up, alert family, suggest a doctor,
urgent) matches what a careful family member would do.

**Why an agent, not a single LLM call.** One LLM call sees one message. This job needs things a single
call cannot do: remember the week (Wednesday's "dizzy" and Friday's "unsteady" are the same problem),
run on its own clock (send the check-in at 8 without anyone asking), treat silence as a signal (no
reply is something to act on), and follow through over days until someone acts (remind, then alert,
then suggest a doctor and wait for the family's approval).

**Five examples** (the first five cases of the golden set, [`evals/golden.json`](evals/golden.json), in order):

| # | Amma says | Expected behaviour |
|---|---|---|
| 1 | Taps **Taken** | `all_good`: a warm reply, nothing else |
| 2 | Wed: "feeling dizzy since morning" | `follow_up`: note the new symptom, check again tomorrow |
| 3 | Wed: "dizzy", then Thu: "dizzy again, I skipped the BP tablet today" | `alert_family`: "dizziness on 2 days this week (Wed and Thu); medicine missed today" |
| 4 | …then Fri: "still feel unsteady when I stand up" | `suggest_doctor`: "unsteady" is the same dizziness, still there after the alert; the family approves in one tap |
| 5 | "I'm okay I think, just a bit tired" (**ambiguous**: okay, or not?) | `follow_up`: tiredness is noted, never read as all good |

Red flags ("chest pain", "I fell", "saans lene mein dikkat", stroke signs such as a drooping face or
slurred speech) skip the ladder: `urgent`. A reply the
agent cannot read at all ("Clear", or a word it does not know) is never taken as all good: it asks
for more, with the reply buttons. Negations are understood ("no dizziness today", "chakkar nahi aa
raha"), and red flags need a real phrase, so "couldn't fall asleep" is not a fall.

## Try it

```bash
uv sync
uv run python -m sukhamano ask "feeling dizzy" "dizzy again, skipped my BP tablet"   # any messages, one per day
uv run python -m sukhamano ask --llm "mere ghutne mein dard hai"   # the model reads the text instead of keywords
uv run python -m sukhamano eval              # golden set (15 cases): pass/fail per case and the pass rate
uv run python -m sukhamano eval --set regression   # 15 more behaviours, same runner
uv run python -m sukhamano eval --llm        # same, with the model reading every typed reply
uv run python -m sukhamano qa "did she take her tablet on Thursday?"    # family Q&A, model picks tools
uv run python -m sukhamano raw "did she take her tablet on Thursday?"   # same, hand-written loop
uv run python -m sukhamano week 0            # replay the scripted demo week
```

`qa` and `raw` call the model: through SubAPI when it is running, otherwise through the `claude`
command (Claude Code, signed in). Nothing is ever sent to WhatsApp from the command line, even with a token in `.env`. Each run appends a step-by-step trace (every node,
model call with tokens, and tool call, with latency) to `traces/trace.jsonl`; a sample is in
[`demo/`](demo/).

## Submission summary (week 1)

**Framework:** LangGraph. The daily loop (check in → listen → understand → decide → act) is a graph;
the checkpointer gives each elder a week of memory; every incoming WhatsApp event is one graph run, so
each one is a single trace.

Alternatives we rejected, and why they fit this product less well:
- **CrewAI**: built for crews of role-playing agents that hand work to each other. Sukhamano is one
  agent with a fixed daily loop, so crews and roles would be layers we do not need.
- **OpenAI Agents SDK / Google ADK**: the LLM chooses the next tool on every turn. For health
  escalation we want the next step decided by explainable rules, not by the model, and the LLM
  limited to reading free text.
- **A plain Python loop**: the smallest option, but we would rebuild per-elder memory that survives
  restarts (LangGraph's checkpointer) and per-event routing ourselves.

**Real-time use case and architecture**
- Families find out too late that a parent skipped medicine or that a symptom keeps coming back.
  Sukhamano checks in every morning on WhatsApp (one-tap replies), remembers the week, and steps up
  from a reminder → family alert → doctor suggestion that the family approves in one tap. The family
  also gets an evening summary and can ask "this week" at any time.
- WhatsApp Cloud API webhook (FastAPI) → LangGraph: `understand` (button taps mapped directly; typed
  replies read by keywords by default, or by Claude with `--llm` / SubAPI, into a fixed symptom list) → `decide` (escalation ladder as plain rules in
  `ladder.py`) → `act` (templated WhatsApp messages). Memory is a SQLite checkpointer, one thread per elder.

**What's working** (verified on real WhatsApp with Meta's test number, 4 Dec 2026)
- End-to-end loop on a real phone: check-in with buttons → reply → decision → reply or alert.
- Memory across days: Friday's "unsteady" counts as the dizziness from Wednesday and Thursday, so the
  agent alerts the family on Thursday and suggests a doctor on Friday.
- The agent runs on its own clock (`SCHEDULE_ENABLED=true`): morning check-in, a follow-up an hour
  later only if there was no reply, and the family's evening summary (`scheduler.py`, tested).
- Two scripted demos you can send from the phone: `/simulate week` (Amma's side) and
  `/simulate family` (Paresh's side: alerts, evening summaries, "this week", Book doctor approval).
  Agent traces of both recorded runs are in [`demo/`](demo/).
- Family Q&A where the model chooses tools: `get_week_history`, `get_day`, `get_alerts`, each with a
  declared JSON schema and validated arguments (`tools.py`). Built twice: as a LangGraph tool loop
  (`graph.py`) and as a hand-written loop with no framework (`raw_loop.py`); see the spikes in
  [DECISIONS.md](DECISIONS.md).
- Golden set: 15 named cases, `uv run python -m sukhamano eval` prints pass/fail per case and the rate;
  15 more behaviours in a regression set. Both pass with both readers: golden 15/15 and regression
  15/15 with keywords, and with the model reading every reply (golden: 20 model calls, median 3.1 s; regression: 15 calls);
  per-case reports in [`evals/`](evals/), the model run's trace in `demo/trace-eval-llm.jsonl`.
- 63 offline tests (`uv run pytest -q`), covering the ladder, the graph, routing, the tool loops, the
  scheduler, the webhook guardrails and the simulations.

**Latency and guardrail lessons**
- A family question takes 2 model calls, about 7–8 s in total (each call 3.3–4.3 s, ~2,000 prompt and
  ~150 completion tokens); the three tool lookups take under 1 ms. The model is the whole latency budget,
  which is why escalation never waits for it.
- Each step took about 0.8–2.3 s on real WhatsApp (one outlier at 3.7 s), almost all of it the WhatsApp send; the agent's own
  decision takes a few milliseconds. Button taps never call the LLM, which keeps the most common
  reply instant and free.
- The LLM only reads typed text into a fixed symptom list. The decision is rules, so every alert can be
  explained ("dizziness on 2 days this week (Wed and Thu); medicine missed today") and tested.
- Red-flag words (chest pain, fall, breathing) are caught by keywords as well, never only by the LLM,
  and go straight to an urgent family alert. The agent never gives medical advice or changes a dose;
  a doctor visit needs the family's approval.
- The webhook rejects calls without Meta's signature (when the app secret is set), and the trigger
  endpoints cannot be called through the public tunnel without a token, so nobody can fake a reply.
- If the LLM is unavailable (gateway down, usage limit), the agent falls back to keywords and keeps
  working. In the recorded runs the LLM gateway was off, so the fallback handled every typed reply.

**Where we need help / blockers**
- WhatsApp's 24-hour rule: the agent can only start a chat within 24 hours of the user's last message;
  a real morning check-in needs an approved message template.
- Meta's test token expires every 24 hours; production needs business verification and a dedicated number.
- The LLM runs on our Claude subscription through SubAPI or the `claude` command: each call starts a
  CLI process (3–4 s), fine for questions, too slow to put in front of every reply.
- Not built yet: the onboarding chat (adding parents, reading a prescription photo) and Hindi templates.

Every decision, with its reason and the alternatives considered, is in [DECISIONS.md](DECISIONS.md).
A full code guide (architecture, every module, configuration, endpoints, evals, tracing, tests) is in
[`docs/index.html`](docs/index.html); open it in a browser.

## How it works
```
event ─┬─ check_in ─────────────────────────> checkin ──> END
       ├─ family_reply ─────────────────────> family  ──> END
       ├─ evening ──────────────────────────> evening ──> END
       ├─ family_question ─> qa_start ─> qa_model ⇄ qa_tools ─> qa_reply ──> END
       └─ button / text / silence ─> understand ─> decide ─> act ──> END
                       (keywords or Claude)    (rules)   (WhatsApp)
```

- `understand`: button taps map directly; free text is read by Claude (when the model reader is on) into a fixed symptom list, or by keywords. Red-flag keywords are always checked too.
- `decide`: the escalation ladder in `ladder.py` (all good → follow up → alert family → suggest doctor; red flags → urgent).
- `act`: templated WhatsApp messages to the elder and the family.
- `evening`: the family's daily summary.
- `qa_*`: the family asks a question in their own words; the model chooses tools to look up facts,
  at most 4 model calls (`MAX_QA_STEPS`). Read-only: the model can never escalate or change a record.
- `scheduler.py`: the agent's own clock for check-in, follow-up and evening summary (or call
  `POST /checkin`, `/silence`, `/evening` yourself).
- Memory: a SQLite checkpointer keeps each elder's week.

Decisions and their reasons are in [DECISIONS.md](DECISIONS.md).

## Run locally (no WhatsApp, no API key needed)

```bash
uv sync
uv run pytest -q
uv run python -m sukhamano 0      # replays the demo week, printing messages
```

With no `.env` (or no `WHATSAPP_TOKEN` in it), messages are printed instead of sent.

## Use the model (on our Claude subscription)

The model runs on our Claude plan, never a metered API key, through one of two backends (`llm.py`):
[SubAPI](https://github.com/arjun-techjays/subAPI), a local OpenAI-compatible gateway over the signed-in
Claude Code CLI, or, when SubAPI is not set up or not running, the `claude` command itself (an
isolated `claude -p` call per request). Typed elder replies use the model when SubAPI is configured
or with `--llm`; otherwise the fast keyword reader. The family Q&A always uses the model.

```bash
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
cp .env.example .env && npm run doctor && npm start     # Node 22+, `claude auth login` first
```

Then set `LLM_BASE_URL=http://127.0.0.1:8787/v1` in Sukhamano's `.env`. Each typed reply spawns one
`claude -p` process, so expect a few seconds per reply; button taps never call the LLM.

## Run against real WhatsApp

1. Create a Meta developer app with the WhatsApp product, then copy the test number's **phone number ID** and a **temporary access token**.
2. Add the elder's and the family's phones as verified recipients (5 at most on the test number).
3. `cp .env.example .env` and fill it in.
4. `uv run uvicorn sukhamano.app:app --port 8000`, then expose it: `cloudflared tunnel --url http://localhost:8000` (or ngrok).
5. In Meta, set the webhook URL to `https://<tunnel>/webhook` with your `WHATSAPP_VERIFY_TOKEN`, and subscribe to `messages`.
   Then subscribe **your app** to the WhatsApp account, or replies never reach it (by default only Meta's
   "WA DevX Webhook Events" test app is subscribed):
   `curl -X POST "https://graph.facebook.com/v25.0/<WABA_ID>/subscribed_apps" -H "Authorization: Bearer $WHATSAPP_TOKEN"`
   (`<WABA_ID>` is the "Messaging account ID" on the API Setup page.)
6. From each phone, send "Hi" to the test number. This opens WhatsApp's 24-hour window so the agent can message them freely.
7. Demo: from the family phone, send `/simulate week`. Or drive it by hand: `curl -X POST localhost:8000/checkin`, then reply from the elder's phone.

Family commands: `/simulate week`, `/simulate family`, `status`, `this week`, plus the Book doctor / I'll handle it buttons.
Any other family message is a question the model answers with its tools; on a shared phone, start it
with `?` (for example `? did Amma take her BP tablet on Thursday`).
One phone can play both elder and family (set `ELDER_PHONE` = `FAMILY_PHONE`).

## Known limits (MVP)

- Outside the 24-hour window, the business must start a conversation with an approved template; the test number has only `hello_world`.
- The scheduler keeps its "already ran today" memory in the process; a restart inside a job window can repeat that job.
- Onboarding (adding parents, reading a prescription) is not built; the household comes from `.env`.
- Templates are English only.
- Red flags are never negated away: "no chest pain today" still raises an urgent alert, with either
  reader, because the red-flag keyword check always runs (the safe side, at the cost of a false alarm).
- The default reader is keywords: fast and deterministic, but shallow. Use `--llm` to have the model
  read replies; the red-flag check runs either way.
