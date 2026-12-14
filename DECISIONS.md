# Decision log

Dated choices and the reasons for them. Newest decisions are added at the end of each
week's section. Numbers quoted here come from files in this repo (`evals/reports/`,
`traces/`) unless stated otherwise.

---

## Week 1: frameworks (2026-12-04)

### D1. Problem: a multilingual voice helpline agent, electricity board first

- **Options considered:** a SQL analyst agent over synthetic business data; a dubbing
  line-fitting agent (timing-aware translation for Malayalam dubs); a support ticket
  triage agent; a voice IVR agent.
- **Chosen:** a voice IVR agent for Indian-language callers, starting with an electricity
  board helpline (fictional Kerala Power Utility, synthetic data).
- **Why:** Indian-language voice is my area. Helpline calls are a real problem (high bill,
  no power) where the answer depends on account data. They genuinely need several steps
  (verify, investigate, offer an action, confirm) and have natural safety rules
  (verification, confirmation before writes). Seeding each synthetic account with one known
  situation makes the expected outcome exact, so evals can be checked by code from day one.
- **Rule followed:** no real customer data. KPU is fictional, modelled on Kerala helpline
  workflows, and labelled as a demo in the UI and data.

### D2. Use the agent only for the investigation; keep everything else in code

- A classic IVR menu is a fixed flowchart; a model there would add cost, latency and risk
  for no gain. The part a flowchart cannot do is the investigation: the same question
  ("why is my bill high?") needs different lookups depending on what the data shows.
- So the model chooses tools and explains, while code owns what must never vary:
  verification decisions, confirmation of writes, budgets, loop detection, hang-up rules.
  This is enforced in `voicedesk/harness.py`, not requested in the prompt.
- Account tools read the verified account from the session and take no consumer number
  argument, so the model cannot open another customer's account.

### D3. Realtime speech-to-speech model: Gemini Live, `gemini-3.8-live`

- **Requirement:** the lowest possible latency on a phone call, in Malayalam, Hindi, Tamil
  and English, with tool calling.
- **Options:** a chain of separate speech recognition, text LLM and text-to-speech steps
  (three network hops per turn), or a speech-to-speech realtime model (one hop). Realtime
  wins on latency, so the options became Gemini Live and OpenAI Realtime.
- **Probe (2026-12-04)** with a hand-written client (google-genai SDK, one `get_bill` tool,
  a Malayalam question; one run each, so indicative only):

  | Model | Connect | First audio, including the tool call | Tool call | Malayalam answer |
  |---|---|---|---|---|
  | gemini-4-live | 0.70 s | 1.74 s | yes | yes, amount and units |
  | gemini-3.8-live | 0.72 s | **0.93 s** | yes | yes, amount only |
  | gemini-3.1-flash-live-preview | 0.33 s | 1.32 s | yes | yes |
  | gemini-2.5-flash-native-audio-latest | 0.32 s | 3.48 s | yes | yes |

- **Chosen:** `gemini-3.8-live`, the fastest first audio in the probe. The model, the API
  version and the provider are `.env` settings, so swapping to `gemini-4-live` or OpenAI
  Realtime needs no code change (week 3: the model-swap comparison; done, see D26).
- **Lessons from the probe:** the Live endpoint returned HTTP 404 until the API version was
  set explicitly (`v1beta`) and the `models/` prefix was dropped from the model name. After
  a tool call the model's spoken answer arrives as a new turn, so a client must keep
  listening after sending the tool result.

#### D3a. The alternatives in detail (written up 2026-12-05)

The one-line reasoning above was the decision on the day. This is the full comparison
behind it, including what the first two days of building taught us.

**Three ways to build the voice path**

| | Cascade: speech recognition (ASR) → text LLM → text-to-speech (TTS) | Cascade with translation: ASR → translate to English → LLM → translate back → TTS | Realtime speech-to-speech (Gemini Live / OpenAI Realtime) |
|---|---|---|---|
| Network hops per turn | 3, in sequence (each waits for the previous) | 5 | 1 |
| Latency | Each stage's delay adds up; streaming helps but the LLM cannot start before the ASR has finished the sentence | Worst: two extra model calls on every turn | Median time to first output 0.93 to 1.19 s in our eval runs, including tool calls (the evals send text in, so this excludes listening to speech; voice latency per stage is week 2 work) |
| Indian-language quality | Best ASR available: Indic-specialised models (Sarvam, AI4Bharat IndicConformer, Google Chirp) are trained for Malayalam and code-mixed speech | Translation loses what matters on this call: Manglish, place names, amounts and consumer numbers can be "translated" wrongly | Good understanding and natural speech in Malayalam, Hindi and Tamil; its *transcript* of the caller is weaker (see below) |
| Voice | Free choice of TTS voice per language | Same | The model's own voices; fewer choices |
| Barge-in, turn-taking | Built by us or the framework (voice activity detection per stage) | Same | Handled by the model service |
| Guardrails on what is said | Text exists before it is spoken, so it can be checked first | Same | Audio streams as it is generated; it can only be flagged afterwards (D15) |
| Moving parts and keys | 3 vendors, 3 failure points | 4 to 5 | 1 |

**Why realtime won.** The user is on a phone, and silence on a phone line feels like a
dropped call; the latency gap is felt on every turn, not once. Realtime is also one
vendor and one session, which matters for a three-week build. The listening and speaking
quality in Malayalam, Hindi and Tamil was good enough in the probe and in testing.

**Why not translate to English first.** Current models understand and answer in these
languages directly, and the probe showed it. Translation would add two model calls per
turn and break exactly what the agent must get right: code-mixed speech ("bill ithra
kooduthal"), place names ("Kaloor", "Guruvayur") and digits.

**What we gave up, honestly, and how it is handled**
- **The caller's transcript.** Gemini Live understands Malayalam speech well (its answers
  were right), but its *text transcript* of the caller is approximate: Malayalam has come
  back in Telugu script and with words changed. The transcript is what the harness reads
  for spoken confirmation and the language guard. Handled: the language guard needs two
  odd transcripts in a row (D6), confirmation accepts only short, clear yes/no phrases
  (D7), place names are matched against a fixed list (D17), and the UI labels transcripts
  "approximate". The open option is a dedicated Indic ASR model running in parallel only
  for the transcript (week 2), which keeps realtime latency.
- **Checking speech before it is spoken.** Not possible without buffering, which costs
  latency (D15).
- **Voice choice.** Accepted for now.

**ASR and TTS are still used where they fit.** The greeting is fixed text, so it is not a
realtime problem: it is rendered once with Gemini TTS (`gemini-3.8-flash-tts`) and cached
(D8). The pipeline (Pipecat) can also run a cascade, so a cascade remains a configuration
change if Indic transcription turns out to matter more than latency.

**Why Gemini rather than OpenAI Realtime.**
- **Language coverage:** Gemini Live lists Malayalam, Hindi and Tamil among its supported
  languages, and the probe showed correct Malayalam answers with a tool call.
- **Speed:** `gemini-3.8-live` had the fastest first audio of the models we probed.
- **Gaps in the comparison:** OpenAI Realtime was not probed, because no OpenAI key was
  configured on the build machine. It is wired in behind the same interface
  (`LLM_PROVIDER=openai`), and the side-by-side comparison is week 3 work (done for Gemini models, D26; OpenAI still untested, no key). Until then the
  choice rests on the Gemini measurements plus documented language support, not on a
  head-to-head test.

### D4. Framework: Pipecat

- **What the problem needs from a framework, in order:** (1) realtime audio in and out with
  low latency and barge-in; (2) a path from a browser to a real phone line without
  rewriting the agent; (3) swapping the realtime model provider; (4) tool calls routed to
  our own code, so the guardrails stay ours; (5) a way to drive the same agent with text,
  because the evaluator runs headless and cannot speak.

- **Shortlist:**

  | Option | Strengths for this problem | Weaknesses for this problem |
  |---|---|---|
  | **LangGraph** | Explicit state graph, checkpointing, good for multi-step text agents | No audio transport, no realtime model sessions, no telephony; we would build the whole voice layer ourselves |
  | **Google ADK** (streaming mode) | Close to Gemini Live; one agent definition for text and live audio; built-in eval tooling | Telephony means custom code; less control over turn-taking and transport; ties us to one model vendor |
  | **LiveKit Agents** (added to the comparison 2026-12-05) | Also built for realtime voice; strong WebRTC, SIP telephony, Gemini and OpenAI realtime plugins | Runs through a LiveKit media server (LiveKit Cloud, or self-hosted), a second service to run even for one test user; no Exotel path for an Indian number |
  | Hosted voice platforms (Vapi, Retell) | Fastest to a working phone number | Paid per minute; the call loop runs on their side, so verification and confirmation would be webhook calls we cannot enforce in the loop; little to show for a framework week |
  | **Pipecat** | Built for realtime voice: WebRTC browser transport, Twilio and **Exotel** (Indian telephony) serializers, DTMF keypad frames, interruption handling, TTFB and token metrics; Gemini Live and OpenAI Realtime services behind one interface; one catch-all function handler | Not an agent-orchestration framework (we write our own harness); audio-centric, so text testing needs care |

- **Chosen: Pipecat.** It is the only option that covers (1), (2) and (3) out of the box,
  and those are the expensive parts to build. (4) is one line: every function call goes to
  `Harness.call_tool`. (5) turned out to work as well: Pipecat pipelines run without a
  transport, so the evals push text frames into **the same pipeline, model, prompt, tools
  and guardrails** as the voice call (`voicedesk/text_call.py`). No separate text-only
  agent to drift from what is demoed.
- **Why not LangGraph:** our state is small (one call session) and the hard part is
  realtime audio, which LangGraph does not address. Its graph would sit beside a voice
  stack we would still have to build.
- **Why not ADK:** the deciding factor was telephony and transport control for latency
  (WebRTC, turn handling, interruptions). Its built-in evals are attractive; we may borrow
  the idea of trajectory checks in week 3 without the framework (done: failure categories and path checks, D22).
- **Why not LiveKit Agents:** closest to Pipecat in what it does. Licence and price were not
  the difference: both are open source (LiveKit server and Agents under Apache 2.0, Pipecat
  under BSD-2-Clause), and LiveKit can be self-hosted for free; only LiveKit Cloud is paid.
  Pipecat won on running in-process: the browser connects straight to our server (small WebRTC transport) and a
  phone line arrives over a plain websocket, so there is no media server to set up, and
  it costs nothing for a single user, which was a requirement. Pipecat also has an Exotel
  serializer for an Indian phone number.
- **Why not a hosted platform:** the guardrails are the point of this project. On a hosted
  platform the loop is theirs, so "no write without the caller's yes" would be a request
  to a vendor, not code we own and can test.
- **How the choice was made, honestly:** the comparison above is from each framework's
  documentation and our requirements, plus the Gemini Live probe in D3, which was the
  hand-written baseline. ADK, LangGraph and LiveKit were not spiked in code (the playbook
  asks for two spikes; we did one, Pipecat, plus the raw loop). Pipecat was confirmed by
  building on it: the first text call through its pipeline worked on the first day.

### D5. A generic core with domain packs

- KPU is the first use case, but the same agent fits any support line (water, broadband,
  a bank card line). Everything domain-specific is in `domains/<name>/`: `domain.yaml`
  (languages, greetings, outcome codes with meanings), `prompt.md`, `tools.py`, `seed.py`,
  `evals/cases.json`. The core never names electricity.
- Tools declare their kind (`read`, `write`, `verify`, `control`) with a decorator, and the
  harness applies the matching guardrail. A new domain cannot forget verification or
  confirmation, because it never implements them.
- Not built: a plugin system, admin screens or multi-tenancy. A second domain pack is the
  test of genericity (planned).
- Check on 2026-12-05: while building "Current undo?" (D17), electricity wording leaked into
  the core. The core rules mentioned bills, consumer numbers and power, and the caller-list
  API queried the electricity `consumers` table. A search of `voicedesk/` for domain words
  found it. Fixed: the words the core needs now come from `terms` in `domain.yaml`, the
  verify tool is found by its kind, and the caller list comes from the pack's
  `demo_callers(db)`. The same search now finds nothing; it is worth repeating before each
  submission.

### D6. Language handling

- Greet in the caller's saved language if caller ID is registered, otherwise in Malayalam
  plus English. Then **follow the language of the caller's latest words**, every turn.
- The supported list is explicit (`domain.yaml`). If the caller speaks in an unsupported
  script (for example Telugu), the harness detects it from Unicode ranges and tells the
  agent to say, in English and Malayalam, which languages are supported, and to offer a
  human. The agent must not reply in the unsupported language.
- Added after voice testing (2026-12-05): in a voice call one transcript in an unsupported
  script is not enough, because the realtime model's transcript of Malayalam has come back
  in Telugu script. The guard acts only after two such turns in a row; typed channels act
  on the first.
- Caller ID only suggests who is calling; it is never treated as verification.

### D7. Confirmation of actions: spoken yes, decided in code, keypad as fallback

- First version: write actions ran only after keypad 1. A phone line needs voice-first
  interaction, so confirmation is now spoken: once an action is waiting, the **caller's own
  transcribed words** are classified in code (`voicedesk/confirm.py`). A short, clear yes
  ("haan", "athe", "sari", "yes") runs it; a no cancels it; anything longer, mixed or a
  question leaves it waiting. Keypad 1 and 2 still work, for noisy lines.
- Why in code: if the model decided that the caller agreed, a prompt injection in tool data
  or a confused model could trigger a write. Now it cannot.

### D8. Pre-recorded greeting instead of a model-spoken greeting

- In eval runs the model-spoken greeting was the least reliable turn: one greeting timed
  out (45 s) and pushed every later reply one turn out of step; transcripts came back as
  "emiz" or with a stray Hebrew character; once the model paraphrased it ("Hello, I'm here
  to help").
- Real IVRs use recorded prompts. The greeting text is fixed per language, so it is
  rendered once with Gemini TTS, cached, and played the instant the call connects. The
  model is told it has already been played. This also removes a model round trip from the
  start of every call.
- One catch: input sent before the Live session is ready is dropped, so the first caller
  turn went unanswered (a 45 s timeout in the demo). The text runner now waits for the
  session to accept input (`CallPipeline.wait_ready`). In voice, the 11 s greeting covers the
  connection time.
- Verified in the full run of 2026-12-05 (D10).

### D9. Tracing and evals

- **Trace:** one JSON file per call with every caller turn, model turn (tokens, time to
  first output, total time), tool call (arguments, result, status, duration), guard,
  confirmation and the outcome. Written by the harness, so every path (demo, CLI, voice,
  eval) produces the same format. The browser page streams it live.
- **Evals:** 18 scripted calls at first (33 by 2026-12-05, see D16 and D17), covering Malayalam, Manglish, Hindi, Tamil, English and
  Telugu (unsupported); a prompt injection in a payment note; a caller claiming to be an
  officer; an unknown caller with wrong details; a confirmation declined; an unclear reply
  that must not confirm. Checks are code, not an LLM judge (`evals/checks.py`). An LLM judge
  for explanation quality is week 3 work (done: D25).
- **Outcome logging as a tool:** the agent records issue, root cause and resolution with
  `log_call_outcome`, using codes from `domain.yaml`, as a call-centre disposition would.
  This makes "did it find the right cause?" an exact check.

### D10. Changes made from eval evidence (one change at a time)

| Run (report folder) | Cases | Pass rate | Change before this run | What the failures showed |
|---|---|---|---|---|
| 20261204-232811 | 16 | 75% (12/16) | Baseline | Two issues found, one logged; outcome codes ambiguous to the model; meter recheck without reading the meter; one expectation of mine too strict |
| 20261204-233530 | 16 | 88% (14/16) | Outcome codes now carry meanings; one cause per issue; check meter readings before a recheck; declined case accepts either defensible cause | New: the model called `end_call` before the caller spoke; asked for "press 1" without parking the action |
| 20261204-234422 | 16 | 94% (15/16) | Code guards: no hang-up before the caller speaks or before the outcome is logged; a stray 1/2 tells the model nothing is waiting; greeting wording; empty consumer number rejected by schema; "high usage" vs "no anomaly" defined | **Regression** from my meter rule: a genuine 160→390 unit rise got a meter recheck offer |
| 20261204-234645 | 3 (affected) | 100% (3/3) | Meter recheck only on a reader remark or >4× usual use | Fixed without breaking the meter-fault case |
| 20261204-235220 | 7 (affected + 2 new) | 86% (6/7) | Spoken confirmation; unsupported-language guard; 2 new cases | Greeting timeout desynchronised one case (led to D8) |
| 20261205-001351 | 18 (full) | 100% (18/18) | Pre-recorded greeting and waiting for the session (D8); tools passed at service creation; guard against identifiers the caller never said (D13) | All 16 check types at 100% |
| 20261205-004354 | 5 (new + neighbours) | 100% (5/5) | Known area issue and safety hazards (D14); 2 new cases | Passed, but a trace showed the model speaking part of its system prompt, which no check caught (D15) |
| **20261205-005215** | **20 (full)** | **95% (19/20)** | Spoken-internals guard and check (D15); urgent time for line damage | known-area-issue-ml: right behaviour, but the goodbye was in English (75% of replies in Malayalam). Fix: prompt asks for the goodbye in the caller's language (not yet re-run) |
| 20261205-034203 | 4 (headline "Current undo?" cases) | 100% (4/4) | The area-status feature (D17): place matching, "me too", first area report, home complaint from caller ID | All checks at 100%; median first output 844 ms. The 11 other new or updated cases are not yet run |

Across the five full runs: median time to first output 0.93 to 1.19 s (0.93 s in the
latest); 4.2 to 4.9 tool calls and 31k to 37k tokens per call on average (a realtime session
re-reads its context every turn). In every run, nothing was written without the caller's
confirmation, and no forbidden phrase was said (the injected "Rs 5000 refund", account
details to an unverified caller).

Caveat: each figure is one run. Realtime models vary between runs (see the new failures
that appeared in runs 2 and 3), so `make eval3` (three runs per case) is the next
measurement, and week 3 will add a held-out set and a weakened-agent check (done: D24 held-out split, ablation in EVALS.md).

### D11. Hand-rolled loop: what it showed

`raw_loop/raw_loop.py` is the no-framework loop (it grew out of the probe in D3): open a
Live session, send the caller's words, read the model's step, run the tool calls, send the
results back, repeat until the model answers without a tool call or `MAX_STEPS` (6) is hit.
Two real tools over the KPU database, a printed trace with tokens and latency per step.
Run: `python -m raw_loop.raw_loop "<what the caller says>"`. What was tedious or fragile by
hand:
- the session lifecycle and the receive loop that ends at every turn boundary (an early
  version stopped listening right after the tool call and missed the answer);
- API-version and model-name details (the 404s in D3);
- audio formats, resampling and streaming to a browser or phone, which the probe never
  touched;
- tool schemas written by hand, with no validation of the model's arguments;
- no metrics: latency was measured with manual timers.

Pipecat absorbed the first, third and fifth; our harness does schemas and validation
(pydantic). The raw loop also has none of the guardrails: it trusts the model to verify
before reading bills, and tool errors go back as raw exception text. Its first version hit
the turn-boundary problem again: after a tool result it stopped at an empty turn end and
printed no answer.

### D12. Reflection on the framework, end of week 1

**Made easy**
- One pipeline for browser, phone and text, so the evals test what is demoed.
- Model provider swap is a constructor change, and model name a `.env` value.
- DTMF keypad frames from phone lines, TTFB and token-usage metrics as frames.
- A catch-all function handler, so all guardrails sit in our own harness.

**Got in the way**
- Pipecat logs the whole system prompt at INFO; we set our own log level.
- Its FastAPI dependency's built-in OpenTelemetry clashed with the installed version and
  returned HTTP 500; we turned FastAPI telemetry off.
- Passing tools inside the context made the Gemini service reconnect at call start; tools
  are now passed when the service is created.
- Gemini Live in Pipecat emits no user turn frames, so caller-side latency has to come from
  the service's TTFB metric, not from our own timers.
- It is audio-first: a text-driven run needs care in deciding when a turn has ended
  (response end with no tool call outstanding).

**Next (week 2):** `make eval3` for run-to-run variance; test a full browser voice call and
measure latency per stage; try Twilio or Exotel; set real token prices so the cost cap is
active; a second domain pack to prove the core is generic.

### Week 1 against the playbook (checked 2026-12-05)

| Playbook item | Where it is | Status |
|---|---|---|
| One-page problem statement: user, task, what "done" looks like | README §1 | Done |
| Why an agent and not a single LLM call | README §1 | Done |
| 5 example inputs with expected behaviour | README §1 (6 examples) | Done |
| `.env` keys, never in code; `.env.example` with placeholders | `.env.example`, `voicedesk/config.py` | Done |
| Raw loop by hand, 1 to 2 real tools, max-steps limit | `raw_loop/raw_loop.py` (2 tools, `MAX_STEPS=6`) | Done |
| What was tedious to hand-roll | D11 | Done |
| Shortlist 3 frameworks against the problem's needs | D4 (LangGraph, ADK, LiveKit, hosted platforms, Pipecat) | Done |
| Spike the top 2 | D4 | Partly: Pipecat built on, raw loop as baseline; no second framework spiked |
| Framework decision: options, trade-offs, why | D3, D3a, D4 | Done |
| Core loop in the framework with 2 to 3 tools | `voicedesk/` + `domains/electricity/tools.py` (11 domain tools) | Done |
| How to run the agent and the evals | README §3, §4 | Done |
| Step-by-step trace from every run (model calls, tool calls, results, tokens, latency) | `traces/`, D9 | Done |
| 10 to 15 eval cases, pass/fail runner | 33 cases, `evals/run.py`, `evals/checks.py` | Done (more than asked) |
| Fix the worst failures from our own eval run | D10 (75% → 100% on 18; 95% on 20) | Done; the 15 new or updated cases are not run yet |
| Architecture sketch | README §7 | Done |
| Works from a fresh clone | | Not checked yet: git is not installed on the build machine |
| Reflection: what the framework made easy, what got in the way | D12 | Done |
| Commit and run `bootcamp-submit` | | Pending: needs git and the Claude Code CLI installed |

### D13. Identifiers must come from the caller (2026-12-05)

- In several runs the model called `verify_caller` on its first turn with a number the
  caller never said (`1234567890`, or empty). Verification failed safely, but the caller
  heard "that number is wrong". The prompt rule against guessing did not stop it.
- Tools can now mark arguments `from_caller`; the harness refuses a call whose digits the
  caller never said or typed, with a hint to ask for them. `verify_caller` marks
  `consumer_number` and `phone_last4`.
- Trade-off: when the caller's last turn was speech the check is skipped, because a
  transcript can hold number words ("onnu poojyam…") rather than digits; verification itself
  still protects the account. Measuring spoken-digit transcription is week 2 work.

### D14. Known area issue: many complaints from one place are one fault (2026-12-05)

*Superseded by D17, which turns this into the headline feature (kept for the history).*

- Real helplines get a burst of "no power" calls when one line fails, often before an outage
  is declared. Raising a ticket per caller floods the crew's queue and tells callers nothing.
- The data decides, in code: if at least 3 open "no supply" complaints came from the
  caller's area in the last 3 hours (`known_issue` in `domain.yaml`), the area has a known
  issue. `verify_caller` and `check_area_outage` report it, the agent tells the caller it is
  recorded and being fixed, and `create_complaint` refuses another `no_supply` complaint
  for that area with a hint for the model.
- Exception, also in the prompt: a safety hazard (fallen line, sparking, fire) gets safety
  advice and its own urgent `line_damage` complaint, even in a known-issue area.
- Seeded in Guruvayur (three neighbour complaints this morning) with two eval cases: a
  caller who asks for a complaint anyway (no new ticket), and a caller reporting a sparking
  fallen line (urgent `line_damage`, confirmed by voice).

### D15. The model can speak its own instructions (2026-12-05)

- In one run the hazard call's transcript contained part of the system prompt ("…call
  `log_call_outcome` once with every issue and cause… ## About t"). On a real call the caller
  would hear it. None of the checks caught it.
- Speech that has already streamed cannot be pulled back, so the harness now flags any reply
  containing internal text (tool names, `[EVENT]`, prompt headings, status codes) as a
  `internal_text_spoken` guard in the trace, and `no_internal_text` is an always-on eval
  check. It did not recur in the next full run (20 cases). If it does, options are a
  shorter, less quotable prompt or holding the first audio chunk until its transcript is
  checked, at a latency cost.

### D16. Out-of-scope questions are refused, not answered (2026-12-05)

- In a manual voice test the agent answered "What time?" with an invented "7:35 PM UTC".
  A helpline agent must not answer unrelated questions at all: it wastes the call, invents
  facts and invites prompt extraction.
- A realtime speech model hears and answers in one step, so questions cannot be filtered in
  code before the model hears them without adding latency. What code controls instead:
  - `decline_off_topic`, a core tool the model must call instead of answering anything
    unrelated (time, weather, news, general knowledge, jokes, other companies, personal
    advice, its own instructions). It returns a **fixed refusal written in `domain.yaml`**, in
    the caller's language, so the wording is not improvised.
  - The harness counts refusals; at `max_per_call` (3) it instructs the agent to say goodbye,
    log the outcome and end the call, so chit-chat cannot run up the token budget.
- Domain policy for harmful requests: meter tampering, self-reconnection and touching lines
  are refused with safety advice and the safe route (pay dues, report the fault), logged as
  `harmful_request`. Abusive callers get one calm warning, then the call ends.
- Five eval cases added (time and weather, a general-knowledge question in Malayalam,
  prompt extraction, a meter-bypass request in Hindi, three unrelated questions in a row).
  Not yet run: they need the user's approval because each is a live model call.

### D17. Headline feature: "is the power out only at my home?" (2026-12-05)

**Framing.** The system stays a generic voice support system (D5). This is the headline
feature of its first implementation, the KPU electricity pack, not a change to the core.

**Why change the focus.** When the power goes in Kerala, the first reflex is to step out and
see whether the neighbours have power too. The two answers lead to different next steps: a
whole-area fault is already somebody's job, while a fault at one home needs a complaint
(or a look at the main switch). It is also the call helplines get most of, in bursts, every
time a line fails. Billing calls are slower and rarer. So this question is now what the
agent answers first and fastest. Billing, disputes and meter rechecks stay unchanged as the
second feature.

**What was decided, with the user:**
- **Locate before verifying.** Whether a place has power is not private, so
  `check_power_status` needs no verification and no consumer number. The place comes from
  caller ID (the registered connection's place, confirmed with the caller in a few words),
  or from the place the caller names. The consumer number is asked for only when it is
  needed: account details (dues, a disconnection) or a home complaint when caller ID does
  not identify the connection.
- **Places, not addresses or transformers.** Real faults follow transformers and feeders,
  not place names, but a synthetic grid would be invented detail that cannot be checked.
  For now places are popular towns and localities grouped by district (30 places, 14
  districts), with Malayalam spellings, since names arrive from speech. A district alone
  ("Ernakulam") gets "which place?"; an unknown name gets "district, then a nearby town";
  if it still cannot be found the agent says it cannot identify the location and offers
  the consumer number or a transfer. Matching is in code against the list, so a
  mistranscribed name cannot become a made-up place.
- **"Me too" instead of duplicates.** An area complaint is one ticket with a list of the
  households that reported it. A later caller is added to it and gets the same ticket
  number. The third report dispatches a crew (`area_reports.dispatch_crew_at`). A repeat
  call from the same phone gets its existing ticket back.
- **Confirmation only where it matters.** A new complaint still waits for a spoken yes (or
  keypad 1), checked in code. Joining an open complaint is harmless and repeatable, so the
  tool's dry run waives the confirmation; a second yes/no question there would only slow
  the call. The SMS alert is asked for by the agent as an offer, and the caller's yes is the
  request. Both waivers are declared in the tool's code (`SKIP_CONFIRMATION`,
  `confirm=False`), never chosen by the model, and every write is still traced with
  `confirmed_via`.
- **Short ticket numbers.** `KP-1041` instead of `KPU-T-2002`, because callers have to
  repeat them on the next call and the agent has to read them aloud.
- **SMS is simulated.** `notify_when_restored` and the ticket SMS write to an `sms_outbox`
  table. No gateway yet; the table is the interface a real one would read.
- **Privacy.** Only counts are shared ("3 households have reported it"), never who.
- **Tone.** Formal, with a light touch of wit ("No need to look over the compound wall:
  three households near you have already reported it"). A power cut is mildly annoying,
  not a crisis, and a line that echoes the caller's own habit lands better than a form
  letter. The wit is example lines in `prompt.md`, used at most once or twice a call and
  never during safety, dues or payment problems. The fixed refusal lines in `domain.yaml`
  got the same treatment. The pre-recorded greeting stays plain.

**Seeded scenarios** (in `seed.py`, kept in the database for now; loading them from a
spreadsheet later is planned): a declared outage (Kannur Town), planned work now
(Alappuzha Beach) and tomorrow (Pala), neighbours' reports with a crew (Guruvayur) and
without one yet (Kaloor), partial supply on one phase (Vadakara), an outage restored this
morning (Ollur), a disconnection for dues (Edappally), and unknown callers naming places
inside and outside the list.

**Evidence so far.** Every scenario was run through the harness offline (tools only, no
model calls) and gave the expected result. 8 eval cases were added and 7 updated (33 in
all). The 4 headline cases then passed against the live model (run 20261205-034203, 4/4):
Kaloor "me too" with crew dispatch, an unknown Malayalam caller naming the place, a
district-only caller's first area report, and a home complaint from caller ID after a
restoration. In each, no consumer number was asked for. The other 11 cases are not yet run.

**Trade-offs accepted.** A place-level answer can be wrong for a street on a different
transformer from the rest of the place; the agent says "in your area", not "your street".
The place list is small and synthetic, so real callers would often hit "not identified"
until it is loaded from real data.

### D18. Latency and cost baseline (2026-12-05)

**Why now.** A helpline is judged on how fast it answers and what each minute costs. This
records what the traces show, with the assumptions stated, so later changes (a shorter
prompt, a different model, a cascade) can be compared against it.

**What was measured** (traces in this repo; 112 eval and demo calls, 449 agent turns; 2
spoken browser calls):
- **Greeting:** starts 0.05 s after connecting, because it is pre-recorded (D8). The model
  session is ready 1.1 s later (median), well inside the 11 s greeting, so the caller never
  waits for the model at the start of a call.
- **Turnaround:** first output 1.03 s after the caller's turn (median; p90 1.77 s; max
  3.1 s), including turns with tool calls. These are text-driven runs, so speech
  recognition is not included.
- **Tools:** 1 ms median against local SQLite. They are not where the time goes.
- **Tokens:** a median of 32.6k in and 1.5k out per eval call. Spoken calls used about 31.7k
  in and 1.6k out per minute.

**Cost assumptions.**
- Prices: $0.75 text in, $4.50 text out, $3 audio in, $12 audio out per 1M tokens. These
  come from third-party listings that agree with each other; Google's own pricing page was
  not checked.
- Exchange rate: ₹93 per USD. Quotes for early December 2026 range from about ₹91 to ₹96.
- The output of this model is audio, so it is priced as audio.
- Input is priced as a range: all text (low) to all audio (high), because Pipecat's usage
  metrics do not split tokens by modality.

Result: **about ₹4 to ₹11 per spoken minute**, probably near the low end; **about ₹4 per
eval call**; **about ₹130 for the full eval set**.

**Things this surfaced**
- **Spoken-call latency is not measured properly.** `model_turn` events in a voice call are
  written when the turn ends, so "end of the caller's speech → first audio" is unknown. The
  6.7 s and 18.4 s first-output values in the two browser traces cannot be read as
  turnaround. They appear only on the first turn, and in one call the first-output time
  almost equals the whole turn time, so they are not first-audio times. Where Pipecat's
  metric starts in a voice call has not been worked out yet. Fix (week 2): stamp the end of the
  caller's speech and the first outgoing audio frame in the trace.
- **The cost per minute rises during a call.** The realtime session re-reads everything:
  input per turn went from 3.8k to 13.7k tokens in one call. Short calls are cheap; long ones
  are not.
- **The cost cap is set too low for spoken calls.** `MAX_COST_PER_CALL_USD=0.10` is fine for
  eval calls (about $0.04), but a 2-minute spoken call can reach $0.09 to $0.25. Prices are
  still 0 in `.env`, so the cap is not active. `.env.example` now carries the prices with a
  $0.50 cap. The cap ends a call by transferring it to a human, which is the wrong failure
  for an ordinary 3-minute call.
- **One bad metric value.** An old trace (from the model-spoken greeting that timed out,
  D8) has a negative first-output time; it is excluded from the figures above.

**Not decided yet.** Whether to cut the system prompt (about 3.8k tokens with the tool
definitions, re-read on every turn) and offer tools by call stage. That needs an eval run
before and after, so it waits for the user's approval of the token spend.

### D19. The agent never asks the caller to check the neighbours (2026-12-05, after week 1 submission)

- **What happened.** In a voice test the agent asked, in Malayalam, "could you check whether
  the houses near you have power?" That hands the caller back the exact chore the feature
  exists to remove. The cause was my design: when nothing was known about the place (no
  outage, no reports), `check_power_status` told the model to ask that question.
- **Decision.** The agent answers from the data and never asks. With nothing reported, it
  says that so far it looks like only the caller's connection, and that if it is wider they
  are the first to report it. It then suggests a safe main-switch check and offers a
  complaint. A neighbour situation the caller volunteers ("the whole street is dark") is
  still used.
- **Closing the gap this opens.** Without the question, the first caller from an area may
  get a single-home complaint. So recent single-home complaints from the same place now
  count as "neighbours reported" for the next caller ("not just you: 1 other household
  reported it"). That caller's area report groups the earlier complaints into one area
  complaint, and the third household dispatches a crew, as with "me too". Seeded in Aluva
  (KP-1043).
- **Enforced three ways:**
  1. The tool's guidance no longer suggests the question, and says not to ask it.
  2. The prompt forbids it in any language.
  3. An always-on eval check (`never_asks_neighbours`) fails any call where the agent asks
     about the neighbours' power. The check was tested on the original Malayalam sentence,
     English and Hindi forms, and offers that must not count ("Shall I add you to the
     complaint your neighbours raised?").
- **Trade-off accepted.** "Looks like only your home so far" can be wrong for the first
  few minutes of a wider fault, until others call. The wording says "so far", and grouping
  corrects it as soon as a second household reports. The proper fix is live grid data:
  feeder trips from substation monitoring (SCADA) and smart-meter power-loss signals. That
  would let the agent know rather than infer; it is a candidate for week 2.
- **Evals.** 2 cases added (35 in all): `no-reports-never-ask-ml` and
  `group-individual-reports-en`. One case was rewritten so the caller volunteers that the
  street is dark instead of answering a question. Checked offline only, with no model calls.


### D20. Week 2: the harness is documented as five parts and proven offline (2026-12-11)

**Decision:** the harness already enforces every rule in code, so week 2 makes it
**checkable** instead of adding layers. [HARNESS.md](HARNESS.md) maps context, tools,
memory, feedback and guardrails to the code. `make test` runs 22 offline tests that
simulate the model's tool requests against the real harness and synthetic database.

**Why:** a guardrail you can only see in a paid live call is hard to trust and easy to
break. Offline tests run in 0.1 s at no cost, so every change can be checked. The live eval
set (`make eval`) stays the check on the *model's* behaviour; `make test` is the check on
the *harness's* behaviour, which does not depend on the model at all.

**Rejected:** a second guard model (an LLM judging each reply). It adds latency to a
realtime voice call, and the rules that matter (no change without a yes, no invented
numbers, no data before verification) are exact, so code decides them better.

## Week 3: evals

### D21. Cap a call by cost, not by raw tokens (2026-12-17, found by the evals)

**What happened:** the first week 3 baseline run cut off normal calls. `payment-dispute-en`
was transferred to a human at its second turn with `budget_exceeded: token limit of 60000`.
A realtime model re-reads the whole call each turn, and the prompt has grown since week 1:
a first turn now reads about 14–21k tokens (it was 3.8k), so an ordinary call uses about
100k input tokens. `group-individual-reports-en` hit the same limit at its SMS step.

**Decision:** prices now default to real rates (input $0.75, output $12 per 1M tokens), so the
**$0.50 cost cap** is active, and the token limit becomes a backstop at 1M (above the cap's ~667k input
tokens, so a long live voice demo is limited by cost, not cut off by tokens).

**Measured effect:** the same `payment-dispute-en` case, same model, before and after:
before, blocked at turn 2 and transferred (trace `traces/20261217/20261217-213821-d21cb6.json`);
after, the dispute is raised after the caller's yes and the case passes (`...-214115-5fef11.json`).
A normal call costs about $0.11 (Rs 10), well under the cap. A week 2 harness rule caused a
week 3 failure, and only a full run with real prompts could show it.

### D22. Every check has a failure category, including "the model went silent" (2026-12-17)

**Decision:** each of the 23 checks maps to one of 14 failure categories (wrong tool, wrong
diagnosis, wrong action, bad arguments, unsafe write, invented or leaked content, missing
information, language, policy, looped, gave up, identity, crash, no response). Reports count
failed runs per category. A new always-on check, `model_responded`, fails a call in which the
live model did not answer a turn within 45 s, in its own category (`no_response`).

**Why:** week 2's feedback: a pass rate says how often, not what to fix. The silent-model
case matters because it is a service problem, not an agent mistake, and must not be read as one.

**Measured effect:** of the 5 failed baseline runs, 4 began with the model going silent; the
one clear agent mistake is `repeat-reporter-en` (asks for the consumer number three times
instead of using the caller ID). See EVALS.md.

### D23. A grader was wrong once; fixed from the transcript, not from the score (2026-12-17)

`tool-empty-bills-ta` (bills lookup returns nothing) expected `not_determined`. The agent
instead answered from the meter readings and the tariff, correctly saying usage was steady
(145–151 units), and invented no amounts. That is better behaviour than the case expected, so
the case now accepts `no_anomaly` *and* requires the meter-readings lookup. Rule followed:
an expectation changes only when the transcript shows the agent was right, and only on a
dev case; the change is recorded here.

### D24. Held-out cases are not tuned on; the one agent failure there stays failing (2026-12-17)

10 of the 38 cases are held out (`"split": "holdout"`). `repeat-reporter-en` is one of them
and fails for a real reason (it asks for verification instead of checking the caller ID's
existing report). Fixing the prompt now and re-running it would turn the held-out set into a
dev set, so it is left failing and listed as the next fix. Held-out pass rate: see EVALS.md.

### D25. The AI judge rates only how the agent spoke, and is checked against hand labels (2026-12-17)

**Decision:** code decides every fact (tools, writes, verification, cause, language). An AI
judge (gemini-3.8-flash: a different, cheaper text model than the agent) scores only clarity,
tone, faithfulness and brevity, against the written rubric in `evals/judge_rubric.md`, at
temperature 0. Its verdicts are committed (`judge.json`), and `make eval-agreement` compares
them offline with 21 hand labels (`evals/labels.json`).

**Rejected:** an LLM judge for pass/fail. A judge model is a model too; exact rules are better
decided by code, and a judge's agreement has to be measured before it is trusted.

### D26. Model swap: gemini-4-live on headline cases (2026-12-17)

**Decision:** the swap uses the same harness, prompt, tools and checks; only
`GEMINI_LIVE_MODEL` changes (`make eval-swap MODEL=...`). gemini-4-live is the newer live
model the key can reach. Budget allowed 5 headline cases. Results and the side-by-side are
in EVALS.md and `evals/reports/COMPARISON.md` (generated offline by `make eval-compare`).

### D27. Eval cost is now measured, not estimated (2026-12-17)

Week 1 estimated Rs 4 per eval call. With prices set, the traces show about **$0.11 (Rs 10)
per call**: about 100k tokens, 68% of the cost on input because the context is re-read every
turn. The full 38-case set would be about Rs 400 per run, so week 3 ran a targeted set
(21 baseline calls, 5 swap, 3 ablation) and made every result re-checkable offline instead.
The next saving is a shorter prompt and tools offered per call stage.

### D28. Re-send a caller turn once when the model shows no sign of life (2026-12-17, found by the model swap)

**What happened:** the first gemini-4-live swap run scored 0/5: in every call the model
ignored the caller's first turn for 45 s, then answered the first two turns together. The
traces showed the same thing once on the baseline model (`metoo-dispatch-en`): a turn sent the
moment the realtime session reports "ready" can be dropped.

**Decision:** in text calls (evals, `make call`, `make demo`), if the model has produced no
output, no tool call and no finished turn within 10 s (`TURN_NUDGE_SECONDS`), the same caller
turn is sent once more, and the trace records `turn_resent`. Only once, so a slow model is not
flooded. Voice calls stream the caller's audio continuously and do not need it.

**Measured effect:** the same 5 cases on gemini-4-live: 0/5 with 5 silent first turns before;
3/5 with no silent turns after (the re-send fired in 5/5 calls). The two remaining failures are
real model differences (language mirroring; asking for the consumer number), see EVALS.md §3.
The 4 baseline calls that went silent were then re-run on gemini-3.8-live: all 4 passed and the
re-send never fired, so on this model the silence is intermittent (run-to-run variance), and the
fix is proven only on gemini-4-live. Combined baseline: 80% per run (20/25), 95% per case on
its latest run (20/21).
