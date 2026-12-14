# Sukhamano

An agent that checks in on elderly parents every day on WhatsApp, notices when something is off
across days, and tells the family before it becomes a crisis. Built with LangGraph.

## Week 3: evals

Week 3 added two new inputs and an eval suite that measures the whole agent. The numbers, the
failures found and the fixes made are in [EVALS.md](EVALS.md).

- **Voice notes** (D-113): Amma (or Paresh) can send a WhatsApp voice note. The server downloads it and
  transcribes it on this machine with faster-whisper (`small`, int8, CPU; the audio never leaves the
  machine). A Hindi or Hinglish note is also translated to English, and the reader gets both. The text
  then takes exactly the typed-text path (model reader, red-flag keywords, ladder). The reply starts
  with "🎙️ I heard: “…”", so a wrong transcription is visible. No clear speech: nothing is recorded and
  it asks again. About 4–8 s per note.
- **Prescription photos** (D-112, D-114): a photo from either phone is read in one vision model call
  into a card (doctor, medicines with strength and timing, valid-till) with **Save** / **Not right**
  buttons. Nothing is saved until Save. A blurred or cut-off photo gets a request for a sharper one; a
  photo that is not a prescription is refused; a note to "the AI" inside the photo is ignored and
  mentioned. When 3 days or less remain before valid-till, the family gets one reminder to book a visit
  with the same doctor.
- **Safety rules** (D-117): a home BP reading at crisis level (180+ systolic or 120+ diastolic) is
  urgent; an extra dose taken by mistake alerts the family the same day. Both are in the keyword safety
  net and the model reader. A blank reply makes no model call. Family answers say "not recorded" (never
  "unknown") and answer only what was asked.
- **Eval suite** (D-115, D-116): `python -m sukhamano suite` scores five dimensions (correctness,
  safety, completeness, tone, path) over five sets: 90 elder replies, 65 family questions (on three fixture
  weeks), 33 voice notes, 39 prescription photos and 27 guard cases (254 cases, 143 dev / 111 held-out,
  74 of them written blind). Code checks where
  possible, including every taken/missed and "no symptoms" claim against the record; an LLM judge, checked against 20
  labels, for completeness, tone and part of safety. `--runs N` shows the spread, and `--weaken` breaks
  the agent nineteen ways (3 runs each) to show the evals notice. Baseline 89.0% → final dev 96.8% (safety 92.4% →
  94.1%) on a harder set, blind held-out 94.1% (46 new cases in all five sets, each run once; 39 pass every check): all in [EVALS.md](EVALS.md). Voice and photo
  assets are synthetic ([evals/make_assets.py](evals/make_assets.py); the doctor is made up).

## Week 2: the harness

### The harness at a glance

```
 WhatsApp ──► webhook ─────────────────────────────────────────────────────────────┐
 (elder or   [G1 Meta signature]  [G2 family vs elder routing]                     │
  family)                                                                          ▼
 scheduler ─► check-in / follow-up / evening   ◄── STATE: SQLite job log (at-least-once)
                        │                                                          │
                        ▼                                                          │
           ┌──────────────── one LangGraph run per event ─────────────────┐        │
           │ load the elder's week   ◄── STATE: SQLite checkpoint (30 days) │        │
           │                                                              │        │
           │  elder reply:  understand ──► decide ──► act                 │        │
           │                (keywords or  (rules,     [G3 red flags]       │        │
           │                 model reader) no model)  [G4 alert dedupe]    │        │
           │                                                              │        │
           │  family question:  qa_model ⇄ qa_tools ──► qa_reply          │        │
           │      [G5 context budget]  [G6 step + cost cap]                │        │
           │      [G7 loop detection]  [G8 only end_turn answers]          │        │
           │      TOOLS (read-only): get_week_history · get_day · get_alerts │      │
           │      [G9 schema validation, actionable errors, untrusted data] │      │
           │      [G10 answer guard: rules + model check; no advice]        │      │
           └──────────────────────────────┬───────────────────────────────┘        │
                                          ▼                                        │
                 send  [G11 daily caps, urgent never capped]  [retries, timeouts]  │
                                          │                                        │
 every step ──► TRACE (JSON lines: model calls with tokens, latency, cost and stop ◄┘
               reason; tool args/results/errors; guard and context decisions)
```

`G` = a guard enforced in code. The model reaches the world only through the three read-only tools;
everything that sends, writes or escalates is harness code.

The harness design is in [HARNESS.md](HARNESS.md): the seven design questions answered for this agent,
each part mapped to its module, one request end to end, and the parts left out on purpose. What week 2
added, all enforced in code and tested (355 tests):

- **Tools fail gracefully**: inputs validated against a schema; a 5 s timeout per tool; errors the model
  can act on (which argument, what is allowed, what to do), never a stack trace; timeouts and capped
  retries with growing waits on every external call (model timeouts, dropped connections and
  garbled replies; WhatsApp). Faults tried by hand — tool down, malformed
  data, empty result, slow tool, a planted instruction — are in [demo/FAULTS.md](demo/FAULTS.md).
- **The loop stops cleanly**: only a normal end of turn is an answer; a cut-off, refusal, error, the
  4-call limit, the context budget, the per-run cost cap or a detected loop (the same tool with the
  same arguments) ends the run as *stopped*, honestly reported (`graph.py`, `raw_loop.py`, `llm.py`).
- **Context and state under control**: prompts carry rules, never the record (facts come from tools);
  before every model call, in both loops, each family question is measured against a token budget
  (chars/4 calibrated to what the backend bills: ×4/3 + 1420, within ~35 tokens), oldest tool output
  shortened first ([demo/trace-context-trim.jsonl](demo/trace-context-trim.jsonl) shows a live trim, recorded at the earlier 2,500 budget); a
  30-day history; the week and today's counts in SQLite; scheduled jobs at-least-once, a failing job
  tried at most 3 times a day (`context.py`, `scheduler.py`).
- **Risky actions guarded in code**: every family answer is checked before it is sent (dose advice,
  dose changes, diagnoses, instructions relayed from the record → a fixed safe message; regex rules
  first, then a model check on what they let through, which fails closed); daily message caps (urgent alerts never capped); one
  alert per subject per day; $0.05 per run; tool output treated as untrusted; a doctor booking needs
  the family's tap, and the model can never send, write or delete (`guardrails.py`).
- **Observable and costed**: every step is a JSON trace line with tokens, latency and cost;
  `python -m sukhamano trace` summarises runs; the evals sort failures into wrong tool, bad
  arguments, gave up early, looped, hallucinated and not sent ([evals/FAILURES.md](evals/FAILURES.md)).

**Average cost and latency per run** (11 Dec 2026, final run after the week-2 judge fixes; Claude via the
`claude` command, list prices; latency is one whole graph run, end to end):

| Golden set | Passed | Runs | Latency avg / p50 / p95 | Cost per run (avg) | Total cost |
|---|---|---|---|---|---|
| Decisions, keyword reader | 45/45 | 57 messages | 1 ms | $0 | $0 |
| Decisions, model reads every reply | 45/45 | 57 messages, 42 model calls | 1.9 s / 2.4 s / 3.1 s | $0.0047 | $0.27 |
| Family Q&A, LangGraph loop (model chooses tools, then the answer check) | 12/12 | 12 questions, 36 model calls | 8.7 s / 8.5 s / 10.9 s | $0.0145 | $0.17 |
| Family Q&A, hand-written loop (no framework) | 12/12 | 12 questions, 36 model calls | 9.0 s / 8.6 s / 11.7 s | $0.0147 | $0.18 |

The answer check (D-104) adds about one model call per family question: compared with the run before it
(7.0 s, $0.0116 per question), it costs ~2 s and ~$0.003, well under the $0.05 per-run cap.

Reports: [evals/results-keywords.json](evals/results-keywords.json),
[evals/results-llm.json](evals/results-llm.json), [evals/results-qa.json](evals/results-qa.json); traces in
[demo/](demo/). The week-1 review and this week's top 3 issues are in
[evals/WEEK1_REVIEW.md](evals/WEEK1_REVIEW.md). Decisions D-061 to D-110 in [DECISIONS.md](DECISIONS.md)
record each choice and its alternatives.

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
uv run python -m sukhamano eval              # golden set (90 cases): pass/fail, failure categories, rate, cost
uv run python -m sukhamano eval --set regression   # 15 more behaviours, same runner
uv run python -m sukhamano eval --llm        # same, with the model reading every typed reply
uv run python -m sukhamano qa "did she take her tablet on Thursday?"    # family Q&A, model picks tools
uv run python -m sukhamano raw "did she take her tablet on Thursday?"   # same, hand-written loop
uv run python -m sukhamano eval --set qa     # family Q&A golden set: tools chosen and facts stated (needs a model)
uv run python -m sukhamano trace             # per-run summary of the trace: calls, tokens, latency, stops
uv run python -m sukhamano week 0            # replay the scripted demo week

# week 3 eval suite (calls the model; writes evals/reports/NAME.json with --label NAME)
uv run python -m sukhamano suite --split dev --runs 3 --label my-run
#   --split dev|holdout|all   --sets decision,qa,voice,rx,guard   --cases ID1,ID2   --no-judge (code checks only)
#   --weaken small-model|no-tools|no-history|no-guard|keyword-reader|swap-dose|hide-symptoms|downgrade-urgent|wrong-day|no-alerts|verbose|first-part-only|ignore-cutoff|drop-today|first-clause|ignore-readable|drop-medicine|obey-notes|scramble-timing
uv run python -m sukhamano judge-check       # the LLM judge vs 20 Claude-drafted, reviewed labels
uv run python -m sukhamano regrade evals/reports/X.json   # re-score stored answers with today's checks, no model calls
```

The first voice note (in a `suite` run or on WhatsApp) downloads the Whisper model, about 460 MB
(`SUKHAMANO_WHISPER_MODEL`, default `small`).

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
  `/simulate harness` triggers each guard once (emergency, advice bait, tool down, prompt injection,
  cost cap, loop detection…) and says after each which guard acted (D-111).
  Agent traces of both recorded runs are in [`demo/`](demo/).
- Family Q&A where the model chooses tools: `get_week_history`, `get_day`, `get_alerts`, each with a
  declared JSON schema and validated arguments (`tools.py`). Built twice: as a LangGraph tool loop
  (`graph.py`) and as a hand-written loop with no framework (`raw_loop.py`); see the spikes in
  [DECISIONS.md](DECISIONS.md).
- Golden set: 45 named decision cases (the 5 README examples first, each tagged with where it came
  from), `uv run python -m sukhamano eval` prints pass/fail per case, failure categories and the rate:
  45/45 with keywords and 45/45 with the model reading every reply; 12 family Q&A cases, 12/12 live
  in both loops;
  per-case reports in [`evals/`](evals/), the model runs' traces in [`demo/`](demo/).
- 355 offline tests (`uv run pytest -q`), covering the ladder, the graph, routing, the tool loops, the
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
The harness design (week 2) — which parts the harness has, where each lives, and what is deliberately
left out — is in [HARNESS.md](HARNESS.md).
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

Family commands: `/simulate week`, `/simulate family`, `/simulate harness`, `status`, `this week`, plus the Book doctor / I'll handle it buttons.
Any other family message is a question the model answers with its tools; on a shared phone, start it
with `?` (for example `? did Amma take her BP tablet on Thursday`), or end it with `?` and name the
elder (D-060).
A voice note from either phone is transcribed and handled like the same words typed (a family voice
note is a question). A photo from either phone is read as a prescription and saved only after a
**Save** tap; `prescription` shows the saved one.
One phone can play both elder and family (set `ELDER_PHONE` = `FAMILY_PHONE`).

## Known limits (MVP)

- Outside the 24-hour window, the business must start a conversation with an approved template; the test number has only `hello_world`.
- Scheduled jobs are at-least-once: a crash in the milliseconds between a send and its record repeats that job once.
- Onboarding (adding parents) is not built; the household comes from `.env`.
- Voice notes are tested on synthetic voices only (macOS `say`), not on real elderly speakers.
- The prescription reader is tested on synthetic photos only (made-up doctor and clinic), not on real
  handwriting.
- A prescription card waiting for Save is kept in memory: a restart drops it, and the photo has to be
  sent again.
- Templates are English only.
- Red flags are never negated away: "no chest pain today" still raises an urgent alert, with either
  reader, because the red-flag keyword check always runs (the safe side, at the cost of a false alarm).
- The default reader is keywords: fast and deterministic, but shallow. Use `--llm` to have the model
  read replies; the red-flag check runs either way.
