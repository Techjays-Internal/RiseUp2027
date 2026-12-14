# Framework decision

- **Date:** 2026-12-04
- **Decision:** Google ADK (`google-adk`, pinned to 2.16.0) behind a FastAPI server, with a web
  app. Recorded in [ADR 0001](docs/adr/0001-adk-fastapi-and-a-web-app.md) and
  [ADR 0002](docs/adr/0002-adk-compat-shim-and-adk-pin.md).
- **Shortlist:** LangGraph, Google ADK and Mastra, the three frameworks the bootcamp named.
- **Spikes:** Google ADK (the Week 1 build, run live against `gemini-4-live`) and LangGraph
  ([`spikes/langgraph/`](spikes/langgraph/README.md), runs without a key). Mastra was
  shortlisted and read, not spiked.

## What the product needs

Forkcast is a food companion you talk to, with the camera on when you want it to see your
plate ([blueprint](docs/forkcast-blueprint.md), sections 1 and 3). The framework has to carry:

| # | Need | Where it comes from |
|---|---|---|
| N1 | **Live two-way voice plus camera frames on `gemini-4-live`**: PCM16 at 16 kHz in, PCM16 at 24 kHz out, JPEG frames at most 1 per second, all through our server so the key and the tools stay there | Blueprint section 3; ADR 0001; `forkcast/live.py` |
| N2 | **Proactive speech**: proactive audio and video switched on, so the model speaks up when food comes into view, and Forkcast speaks first when a session opens | `make_run_config()` and `run_bridge(start_cue=...)` in `forkcast/live.py`; `session_start_cue()` in `forkcast/agent.py` |
| N3 | **Blocking tool calls grounded in a database**: the model waits for `lookup_nutrition` before it says a number, and `log_meal` takes calories only from lookups | [ADR 0003](docs/adr/0003-the-model-sees-the-database-counts.md), [ADR 0004](docs/adr/0004-blocking-tools-and-one-plate-lookup.md) |
| N4 | **Per-user memory**: a profile and short typed notes per user, in front of the model at every session | [ADR 0008](docs/adr/0008-per-user-memory-of-eating-habits.md) |
| N5 | **Eval tooling**: offline checks in CI with no keys, live suites against the real app, a per-step trace of model and tool calls | [ADR 0011](docs/adr/0011-evals.md); the Week 1 rubric ([plan](docs/superpowers/plans/2026-12-04-week1-rubric.md)) |
| N6 | **Python**: the team writes Python; the server, tools, store, guardrails and 607 tests (on 4 Dec) are Python | [devlog](docs/devlog.md), Status |
| N7 | **Three weeks at about an hour a day**, with a first live plate scan in Week 1 | Blueprint sections 3 and 11 |

N1 and N2 are why Forkcast exists: the blueprint is built around Gemini 4 Live's proactive
video. A framework that scores 0 on either is out, whatever its total.

## The shortlist, scored

0 = not supported, 1 = partly, or only with our own code around it, 2 = supported. The
evidence for each cell is in the notes under the table (L for LangGraph, A for ADK, M for
Mastra).

| Need | LangGraph 1.2.25 | Google ADK 2.16.0 | Mastra (`@mastra/voice-google-gemini-live` 0.14.21) |
|---|---|---|---|
| N1 Live voice and camera on `gemini-4-live` | **0.** No Live API path; a graph run takes one input (L1, L2) | **2**, after a shim. `Runner.run_live()` with a `LiveRequestQueue`; frames were silently ignored until `forkcast/adk_compat.py` (A1) | **1.** Streams audio both ways over the Live API; no way to send camera frames (M1) |
| N2 Proactive speech | **0.** Would be config on a live session we write ourselves (L1) | **2.** `proactivity` passes through `RunConfig`; the shim is written so it stays on (A1) | **0.** The setup frame has no `proactivity`, and it cannot be added without a fork (M2) |
| N3 Blocking, grounded tools | **1.** `ToolNode` finishes the tool before the model continues, request/response only; in a live session the tool loop would be ours (L3) | **2.** `FunctionTool` with `behavior = BLOCKING`, once the shim was in (A2) | **1.** Runs tool calls from the live session; no blocking setting found (M3) |
| N4 Per-user memory | **2.** A checkpointer thread carried E1 into E2 in the spike (L4) | **1.** Sessions and an instruction provider per connection; ADK's memory services did not fit, so memory is our own table (A3) | **1.** A memory package exists; not evaluated (M4) |
| N5 Evals, keyless runs, per-step trace | **2.** `stream_mode="updates"` gives each step; a `BaseChatModel` stand-in runs it without a key (L5) | **1.** The eval module scores text turns, and a live run has no per-turn model span; we wrote our own runner and session stats (A4) | **1.** An evals package exists; not evaluated (M4) |
| N6 Python | **2** | **2** | **0.** TypeScript: the server, tools, store and tests would be rewritten (M5) |
| N7 Three weeks, live scan in Week 1 | **0.** A live bridge on `google-genai` plus glue to the graph (L6) | **2.** First live plate scan done in Week 1 (A5) | **0.** A rewrite, plus a fork for frames and proactivity (M5) |
| **Total, of 14** | **7** | **12** | **4** |
| Out on N1 or N2? | Yes (0 on both) | No | Yes (0 on N2) |

### Evidence

LangGraph (installed versions: langgraph 1.2.25, langgraph-sdk 0.4.14, langchain-core 1.9.0,
langchain-google-genai 4.5.4; details in [the spike README](spikes/langgraph/README.md)):

- **L1.** `langchain_google_genai/chat_models.py` calls only `models.generate_content`
  (lines 4442, 4485), `generate_content_stream` (4528, 4591) and `count_tokens` (4640). The
  package never calls `client.aio.live.connect`; "bidi", "realtime", "websocket" and
  "proactiv" do not occur in it. A live model appears only as capability metadata
  (`data/_profiles.py`, line 393, `gemini-3.1-flash-live-preview`); there is no `gemini-4-live`
  entry.
- **L2.** `Pregel.stream`/`astream` (`langgraph/pregel/main.py`, lines 2785 and 3200) "Stream
  graph steps for a single input". Every stream mode (`langgraph/types.py`, line 134) is
  output. The only WebSocket code is the client SDK's transport for run events from a
  LangGraph server (`langgraph_sdk/stream/transport/ws.py`). LangChain's own voice-agent guide
  builds speech-to-text, a text agent and text-to-speech, not a live model session.
- **L3.** In the spike, `ToolNode` ran Forkcast's real `lookup_nutrition` and `log_meal`, and
  the model step came after the tool result ([OUTPUT.md](spikes/langgraph/OUTPUT.md)).
- **L4.** E2 ("Yes, log it.") found E1's lookup in the checkpointer's thread; the thread held 8
  messages after both turns.
- **L5.** The spike prints one line per graph step with its latency and, on Gemini, token
  usage. `OfflineModel` subclasses `langchain_core`'s `BaseChatModel`.
- **L6.** The pieces to hand-build are listed in the spike README ("What we would hand-build"):
  the live connection, upstream and downstream loops, the live tool loop, barge-in and session
  resumption. Blueprint section 4 rejected this shape (approach B) for the same reason: "two
  systems to glue together".

Google ADK (google-adk 2.16.0 as pinned in `pyproject.toml`):

- **A1.** ADK picked its live wire protocol from the model name and only knew
  `gemini-3.*-live`, so for `gemini-4-live` it sent frames in the deprecated `media` field. A
  frame of eggs and toast was described as chicken and broccoli. `forkcast/adk_compat.py` sets
  the per-connection flag for gemini-4 live models; it leaves the shared name check alone,
  because ADK uses that check to strip `proactivity` ([ADR 0002](docs/adr/0002-adk-compat-shim-and-adk-pin.md),
  commit `c2b6d74`). `make_run_config()` in `forkcast/live.py` sets
  `ProactivityConfig(proactive_audio=True, proactive_video=True)`.
- **A2.** `blocking()` in `forkcast/agent.py` wraps each tool function in a `FunctionTool` with
  `behavior = types.Behavior.BLOCKING`. Before the shim, BLOCKING deadlocked (commit `6086c11`,
  reverted in `3ecc315`); after it, it worked (commit `d5092df`, [ADR 0004](docs/adr/0004-blocking-tools-and-one-plate-lookup.md)).
- **A3.** `forkcast/server.py` creates an `InMemorySessionService` session per live connection
  and deletes it at the end; `build_agent()` gives ADK an instruction provider built from the
  user's profile, notes and today's log. ADR 0008 ("Why not ADK's memory service yet") explains
  why ADK's memory services were not used: no direct write of one fact in the local services,
  no way to list everything stored for a user, and only one service implements delete.
- **A4.** ADR 0011 rejected ADK's built-in evaluation as "built around text turns of an agent,
  not a live audio and video session". The trace gap is in the reflection below.
- **A5.** [devlog](docs/devlog.md), Status: "From camera frames alone it names the plate, looks
  it up, says the range once, and logs it on 'yes'."

Mastra (read on 2026-12-04 from the npm registry and from `voice/google-gemini-live-api` on the
`main` branch of `mastra-ai/mastra`; `src/index.ts` last changed in commit `e60220eeea`,
2026-10-19):

- **M1.** `@mastra/voice-google-gemini-live` 0.14.21 (published 2026-12-02) opens a Gemini
  Live WebSocket and streams audio both ways. Its input method is
  `send(audioData: NodeJS.ReadableStream | Int16Array)` (`src/index.ts`, line 719); no public
  method sends an image or video frame, and a `VideoConfig` type is declared in `src/types.ts`
  but not used in `src/index.ts`. The only video code there, in `determineModality` (line
  1873), concerns video in the model's output, and its comment says that "is not yet
  implemented". Its model list (`GeminiVoiceModel`, `src/types.ts`, from line 8) stops at
  `gemini-3.1-flash-live-preview`.
- **M2.** The setup frame it builds (`src/index.ts`, from line 2058) sets transcription,
  `activity_handling: START_OF_ACTIVITY_INTERRUPTS`, session resumption and
  `history_config`, and no `proactivity`. `sendEvent` is private (line 2226).
- **M3.** Live tool calls are handled in `handleToolCall` (line 1674); a search for
  "behavior", "BLOCKING" and "NON_BLOCKING" finds nothing.
- **M4.** `@mastra/memory` (1.42.0) and `@mastra/evals` (1.10.13) are on npm. We did not
  evaluate them.
- **M5.** Mastra is a TypeScript framework (`@mastra/core`). Forkcast's server, tools,
  guardrails, store and tests are Python.

## Spike 1: Google ADK

This spike became the Week 1 build. What was tried, in order (details in the
[devlog](docs/devlog.md), 2026-12-04):

1. **`Runner.run_live()` with a `LiveRequestQueue`.** `forkcast/live.py` bridges one browser
   WebSocket to one ADK live session: mic PCM and JPEG frames go into the queue with
   `send_realtime()`, text cues with `send_content()`; ADK events come back as audio,
   transcripts, tool calls, `interrupted` and `turn_complete`. `RunConfig` asks for BIDI
   streaming, audio replies, both transcriptions, proactive audio and video, and session
   resumption.
2. **`FunctionTool` from plain Python functions.** The tools in `forkcast/tools.py` are async
   functions with type hints (pydantic models for plate items, `Literal` labels) and
   docstrings; ADK built the declarations the model sees from them. No schema was written by
   hand.
3. **The `Gemini` model wrapper** pointed at the `v1beta` API with the configured key passed
   explicitly (`forkcast/agent.py`), after a stray `GOOGLE_API_KEY` was found to win over
   `GEMINI_API_KEY`.
4. **The first live plate scan.** Live runs in Chrome found: doubled captions; the model
   speaking a calorie guess before the lookup returned (non-blocking tools, the live default);
   a deadlock when the tools were made BLOCKING; and the camera being ignored. Reading ADK's
   source traced the last two to the protocol choice by model name. The shim (commit
   `c2b6d74`) fixed the camera, BLOCKING tools then worked (`d5092df`), and one lookup per
   plate (`dc66fbb`) stopped several announcements per plate.

Result: from camera frames alone, Forkcast names the plate, looks it up, says the range once,
and logs it on "yes"; a 4.5-minute voice session with about 25 exchanges logged a snack
(devlog, Status and "Real camera and microphone in Chrome").

## Spike 2: LangGraph

Written up in [spikes/langgraph/README.md](spikes/langgraph/README.md), with its recorded run
in [OUTPUT.md](spikes/langgraph/OUTPUT.md). Run it with:

```bash
uv run --with langgraph --with langchain-core python spikes/langgraph/spike.py
```

What was tried: a `StateGraph` (agent node, `ToolNode`, `tools_condition`) with an
`InMemorySaver` checkpointer, running examples E1 and E2 on one thread. The tools are
Forkcast's own `lookup_nutrition` and `log_meal`, unchanged, wrapped with
`StructuredTool.from_function`, over a temporary SQLite store and the real FoodData Central
client answered from recorded searches. The model is a rule-based stand-in without a key
(stated as such in the output), or Gemini through `langchain-google-genai` with
`GEMINI_API_KEY`. The recorded run used the stand-in; the Gemini path was checked only as far
as building its tool declarations, since there was no key in that environment.

What it showed: the tools ported without changes, the loop and per-thread memory took little
code, and per-step streaming came free. Then the source reading: neither LangGraph nor
`langchain-google-genai` opens a Gemini Live session, and a graph run takes one input, so the
live half of Forkcast (N1, N2) would be ours to write on `google-genai`.

## Mastra: shortlisted, not spiked

Two reasons. It is TypeScript, and everything else in Forkcast is Python (N6). And its Gemini
Live provider does not cover what Forkcast needs most. It does stream voice both ways over the
Live API, with barge-in and session resumption, but in version 0.14.21 it cannot send camera
frames, has no proactivity setting, and lists models only up to
`gemini-3.1-flash-live-preview` (M1 to M3). So the blueprint's reading still holds: of the
three, only ADK has built-in live voice *and* video; Mastra has the voice half. A spike would
have meant porting the tools to TypeScript and then forking the provider for frames and
proactivity, which is more work than the ADK shim.

## The decision, and what it costs

Google ADK 2.16.0, pinned, behind FastAPI ([ADR 0001](docs/adr/0001-adk-fastapi-and-a-web-app.md)).
It is the only one of the three that runs a live voice and camera session with proactive
video and blocking tools on Gemini, in Python.

What it costs:

- **A shim on a private attribute.** `forkcast/adk_compat.py` sets ADK's per-connection
  `_is_gemini_3_x_live` flag. `google-adk` is pinned to exactly 2.16.0, and every upgrade must
  re-run `tests/test_adk_compat.py` and a live session with the camera
  ([ADR 0002](docs/adr/0002-adk-compat-shim-and-adk-pin.md)).
- **Lag behind the model.** ADK did not know a model released days earlier, and the failure
  was silent. The next Gemini live model may need the same care.
- **Things ADK does not give us, built ourselves:** per-user memory in our own table
  (ADR 0008), the eval runner for live sessions (ADR 0011), per-session telemetry
  (`forkcast/telemetry.py`), and guardrails in the bridge's observer rather than only in ADK
  callbacks (blueprint section 9, [ADR 0010](docs/adr/0010-guardrails-in-code.md)).
- **An extra hop.** Every byte of audio and video passes through our server
  (ADR 0001, Consequences).
- **The exit.** If ADK stops keeping up, ADR 0001 names the fallback: `google-genai`'s live API
  directly. The LangGraph spike shows what that means in practice: the tools, store and
  guardrails carry over unchanged; the live bridge and tool loop would be rewritten.

## Hand-rolling the loop first

*Written 11 Dec 2026, after building it.* The loop is
[`forkcast/raw_loop.py`](forkcast/raw_loop.py): a model call, then each tool call the model
asks for, checked and run, then the results back to the model, until it answers in text or
after 6 model calls, with no framework, on Forkcast's own tools and with the same per-step trace
as everything else. It runs with no key on the offline stand-in and with a key on Gemini through
plain `generate_content`:

```bash
uv run python -m forkcast.raw_loop "I just drank a glass of water."
uv run python -m forkcast.raw_loop --max-steps 1 "I had two boiled eggs and a glass of water."   # the step cap
```

What was tedious to write by hand, each a thing ADK does for us:

- **Tool declarations.** Every tool needs a JSON-schema declaration written out by hand and kept
  in step with what the tool really accepts. ADK derives them from the type hints and docstrings,
  so the raw loop declares only four of the eight tools.
- **Argument checks.** The arguments have to be checked against the declaration before the tool
  runs (required fields, types, enums), and Gemini sends whole numbers as floats (`250.0`), so
  even "integer" needs care.
- **The request history.** Every turn is rebuilt by hand: user text, the model's function calls,
  and the function responses, with all of one turn's responses sent back together.
- **Thought signatures.** Gemini 3 checks a signature on its own function-call turn, so that turn
  must go back exactly as it came, not rebuilt.
- **State and stopping.** The conversation, the step cap and its stop message, the trace, and the
  client's timeout and retries are all ours to write.

What it shows: none of this is hard, but all of it is code that ADK already tests, and the raw
loop has no live audio or video at all, which is the part Forkcast cannot do without. It confirms
the choice above rather than changing it.

## What ADK made easy, and where it got in the way

*Reflection, 2026-12-04, after the Week 1 build and the uplift.*

### Made easy

- **The live plumbing.** `Runner.run_live()` and `LiveRequestQueue` hide the Gemini Live
  WebSocket: connecting, sending history, splitting events into audio, transcripts, tool calls
  and turn signals, and reconnecting with a session-resumption handle (ADK 2.16.0,
  `google/adk/live/_live_llm_flow.py`, the handle is stored at line 276 and `go_away` handled
  at line 277). Our side is `forkcast/live.py`: two asyncio tasks, message mapping, a mic meter
  and observer hooks, in 316 lines (on 4 Dec).
- **Tools from type-hinted functions.** Eight tools in `forkcast/tools.py`, each a plain async
  function; their names, type hints and docstrings became the declarations
  (`tools.py`, module docstring). ADK validates arguments against the hints with pydantic
  before calling (`FunctionTool._validate_args`). The same functions plugged into LangGraph
  unchanged, which says the shape is right.
- **Sessions.** One `InMemorySessionService` session per live connection, created when the
  socket opens and deleted when it ends (`forkcast/server.py`; the deletion was an uplift fix,
  devlog Known issues).
- **The Gemini model wrapper.** `Gemini(model=..., base_url=GEMINI_V1BETA, client_kwargs=...)`
  put the `v1beta` endpoint and the explicit key in one place (`forkcast/agent.py`), which is
  how the stray `GOOGLE_API_KEY` problem was fixed (devlog, Week 1 build).
- **A per-user instruction.** `Agent(instruction=callable)` let `build_agent()` compose the rules,
  the user's profile and notes and today's log for each session (ADR 0008, Recall).
- **Testing around it.** Because the agent is reached through one async generator,
  `run_live()`, tests swap in stub runners (`tests/test_live.py` has five) and run offline. ADK
  also ships an evaluation module (`google.adk.evaluation`); we did not use it, because it
  scores text turns and Forkcast's agent is a live audio session behind our WebSocket
  (ADR 0011, Alternatives).

### Got in the way

- **`gemini-4-live` ran on the old protocol, silently.** ADK chose the wire protocol from the
  model name and only recognised `gemini-3.*-live`. For `gemini-4-live` it put frames and
  audio in the deprecated `media` field, and the model never saw the camera; nothing failed or
  logged a warning, it just described the wrong food. It also held tool calls until the turn
  ended, so BLOCKING tools deadlocked: the model waited for the result, ADK waited for the end
  of the turn (devlog, "First live runs"; ADR 0002).
- **The obvious fix would have broken the product.** The same name check strips `proactivity`
  for 3.x live models (`flows/llm_flows/basic.py`), so patching it would have switched
  proactive video off. The shim flips only the per-connection flag, and the package is pinned
  (ADR 0002).
- **The instruction is built once per live session.** ADK 2.16 evaluates the instruction when
  the connection opens, so a note saved or a meal logged mid-session reaches the model only
  through tool results (`build_agent()` docstring; devlog, Open questions 1).
  `send_context_update()` exists only for connections with the 3.x flag (ADR 0002,
  Consequences); Forkcast does not use it yet.
- **No per-turn trace for live runs.** ADK's OpenTelemetry `call_llm` span, the one that records
  a model call with its token usage, is emitted from `flows/llm_flows/core/_model_call.py`,
  the request/response path. The live flow (`live/_live_llm_flow.py`) does not go through it;
  it records a `send_data` span when it sends history. So a live session has no span per model
  turn with latency and tokens. Forkcast counts its own per-session numbers (tool latency,
  time to first word, slips) in `forkcast/telemetry.py`, fed by the bridge's observer. The
  LangGraph spike got per-step output from one `stream_mode` argument.
- **Tool behaviour.** In a live session tools are non-blocking by default, so the model spoke a
  guess before `lookup_nutrition` returned, or went quiet after the result (ADR 0004).
  BLOCKING is set by assigning `tool.behavior` after building the `FunctionTool`
  (`blocking()` in `forkcast/agent.py`). Annotations ADK cannot turn into a pydantic adapter
  skip validation with only a warning (`FunctionTool._validate_args` docstring), so every
  Forkcast tool checks its own input and returns an error the model can act on
  (`forkcast/tools.py`, module docstring).
- **Building blocks that did not fit.** ADK's memory services (no single-fact write in the
  local services, no list, delete in only one) and its evaluation module (text turns) were
  both set aside for our own code (ADR 0008, ADR 0011).

Net: ADK saved us the live session plumbing, which is the hardest part of Forkcast and the
part LangGraph does not offer. The price was reading ADK's source to find a silent protocol
mismatch, a one-flag shim and a pin we now carry, and our own memory, telemetry and evals
around the live session.


## Week 2: the harness

### Monday 7 Dec: the Week 1 score, and the top 3 issues

Week 1 scored 42 of 100. The evaluator had no key in its working copy, so it could not run the
agent, and it found the week's artifacts missing or in the wrong place. There was no separate
written lead feedback; the evaluator's per-item notes on the receipt are the feedback reviewed
here. The top 3 issues, and
what fixed each:

| Issue (Week 1 score) | What fixed it | Where |
|---|---|---|
| 1. The agent could not run without a key (3 of 20) | A text mode on the same tools and guards that runs keyless on a rule-based stand-in, or on Gemini with a key; this week the submission is made from the project folder, where the key file lives | `python -m forkcast.cli`, `forkcast/textmode.py`, `forkcast/offline_planner.py` |
| 2. No step-by-step trace (3 of 10) | A per-step trace with tokens, latency and cost for every text run, the raw loop and, since 11 Dec, every live voice session | `forkcast/trace.py`, `traces/` |
| 3. No hand-written loop, and no decision log or problem statement where the grader looked (0 of 10, 8 of 15, 3 of 10) | This file, the README's problem statement and five examples, and the raw loop | `DECISIONS.md`, `README.md`, `forkcast/raw_loop.py` |

*Dated choices, 8 Dec 2026. The plan is
[docs/superpowers/plans/2026-12-08-week2-harness.md](docs/superpowers/plans/2026-12-08-week2-harness.md).*

| Choice | Why | What it costs |
|---|---|---|
| A text harness beside the live agent (`python -m forkcast.cli`), sharing tools, store, guards and budget | Week 1's evaluator had no key and no microphone, so it could not run the agent. Text with an offline stand-in runs anywhere; with a key it runs Gemini | The stand-in is rule-based, not a model; it is labelled as such everywhere it prints |
| Cost in the trace, from published prices (`forkcast/pricing.py`) | "Every run is observable and costed." An unknown model is never guessed: its cost is null, and so is the run's total | Prices change; the table carries its source and date |
| One golden set of whole conversations (`evals/agent.py`, 26 cases on 8 Dec, 29 on 11 Dec) with failure categories | The playbook's categories (wrong tool, bad arguments, gave up early, looped, hallucinated) map to checks in code, plus unsafe and off-answer | Offline it tests the harness, not the model; the `--live` run tests the model |
| Retries only where they help: one FoodData Central retry with backoff in a 4.5 s budget; 3 HTTP attempts for the text model | A lookup that fails falls back to a labelled estimate anyway, so a long retry only keeps the user waiting | A plate can take up to 4.5 s when the database is struggling (was 2.5 s) |
| `tools.guarded` on every tool | A tool that raised crashed the live turn | The model sees only the exception's class, so a real bug needs the log to diagnose |
| Loop guard per turn, not per time window. A call that failed may be tried once more; `log_water` may repeat once | Two glasses of water a few seconds apart are real; the same call twice in one turn is a loop. A tool error offers one retry, so the guard must allow it | A model that repeats a call across turns is not caught (the budget is). A looping `log_water` logs one extra drink before it is refused |
| No separate confirmation gate for writes (reaffirmed 11 Dec) | The author's call: every write is the user's own food log, small and reversible (`update_meal`, `forget`). The risky write already waits for a yes: a described meal is priced and offered ("want me to log it?") and `log_meal` runs only after the user agrees, which the golden cases `e1-describe-breakfast`, `decline-logging`, `yes-with-nothing-pending` and the four `fdc-*` cases check (`not_tools: log_meal` until the yes), offline and live; `update_meal` runs only "if they agree"; "delete my data" is behind the web app's own confirm dialog; nothing is ever sent to anyone | A wrong water or memory entry needs a correction ("forget that") rather than being prevented |
| Run budget (ADR 0013): 6 tool calls a turn, 40 a session, 20 minutes or $0.25 | A loop or a forgotten tab must stop cleanly | The live cost is an estimate from minutes |
| Context: live sliding-window compression; text keeps the last 6 turns and summarises older tool results | Without compression a live session ends when the window fills, fast with the camera on | The model forgets the exact wording of old turns; what matters (profile, memories, today's log) is built into the instruction (once per session or text conversation since 14 Dec; see Week 3) |
| The golden set runs at a fixed time (Tuesday 08:30) and checks water amounts too | Meal labels come from the time of day, so on the real clock the right answer changed with the hour of the run. The first live run said "500 ml" for a 250 ml day and no check caught it | A case about another time of day needs its own clock |
| The text harness runs `gemini-3.5-flash-lite` | `gemini-2.5-flash` returned 404 "no longer available to new users" on 8 Dec 2026; Google named this model as the replacement, at the same published price ($0.30 in / $2.50 out per 1M tokens, thinking billed as output) | It is not the live model, so a text pass says the rules and tools work, not that `gemini-4-live` follows them |
| Search results are untrusted: plain food words only (cut at the first character a name doesn't use, at most 8 words), numeric ids only, impossible calorie values dropped, cached rows checked again | A description is text the model reads; it must not be able to give orders. A cut at ASCII punctuation alone let a Unicode full stop or a dash through | A long real name loses its tail ("Chicken, broilers or fryers, breast, meat only, cooked, roasted" keeps 8 words) |
| What goes in the prompt and what is fetched on demand (11 Dec) | In the instruction, built for every session (and, until 14 Dec, every text model call; since then once per text conversation, as live does: see Week 3): the rules, the user's profile, the 40 newest notes (`MEMORY_LIMIT`), today's meals and water, and the local time. On demand through tools: calories (`lookup_nutrition`, always fresh from the database), today's totals after a change (`get_today_summary`, and every write returns the new totals). Live ADK builds the instruction once per connection, so anything that changes mid-session reaches the model through tool results | Notes past the newest 40 leave the prompt (they stay in the store) |
| Timeouts and retries on every external call (11 Dec; FoodData Central changed 14 Dec) | FoodData Central: 2 s a try, one retry with backoff and jitter, 4.5 s in all. Since 14 Dec: up to 3 tries, as many as fit in a strict 4.5 s (each try under asyncio's timeout, a last shorter try if at least 0.5 s is left), because the Week 2 grader asked for a bounded multi-retry policy and the old budget trusted the HTTP client's per-phase timeouts. Gemini text (`forkcast.cli`, golden set, raw loop): 30 s a try, 3 attempts with backoff on 408, 429 and 5xx. The live Gemini connection: the web app reconnects up to 3 times (1, 2, 4 s) with `"resume": true` | A slow database answer becomes a labelled estimate after 4.5 s |
| Every live voice session writes a per-step trace (11 Dec) | "Every run is observable and costed": tool calls and results with latency, and each model turn with latency and the run budget's cost estimate, in `traces/live-<session>.jsonl`; no words unless `FORKCAST_LOG_TRANSCRIPTS=1` | Live tokens are recorded as the live API reports them, but live cost stays an estimate from minutes, because audio and text tokens are priced differently and the report doesn't split them |
| Faults can be injected by hand (11 Dec) | `python -m forkcast.cli --fault down/timeout/malformed/empty/injection/tool-error` breaks FoodData Central, or crashes the lookup itself; the six recorded runs are in [docs/fault-runs.md](docs/fault-runs.md) | The faults live in the sandbox, not in the live server |
| The hand-written loop, built after all (11 Dec) | Week 1's evaluator looked for it and it was missing; see "Hand-rolling the loop first" above | Four of the eight tools are declared by hand |
| Our own per-step trace, telemetry and price table instead of Langfuse or LangSmith (11 Dec) | The bootcamp's evaluator runs headless and grades only what a file or a command shows, so the trace is a JSONL file that any keyless command writes (`forkcast/trace.py`; real examples in `docs/traces/`). Users' food and health words must not leave the machine: LangSmith is hosted, and a self-hosted Langfuse needs its own server and databases beside the app. The trace is tested offline and deterministically with a fake clock. And the live model is billed per minute of audio and camera, which needs our own price table (`forkcast/pricing.py`) either way | No search, dashboards, retention or alerts, and 367 lines of tracing, pricing and telemetry code we maintain ourselves. ADK already emits OpenTelemetry spans and Langfuse accepts them, so an optional Langfuse exporter was added the same day for Week 3's judge and scoring work (`forkcast/otel.py`): off by default, turned on with `FORKCAST_TRACE_EXPORT=langfuse` and the `LANGFUSE_*` keys beside the Gemini key, installed with `uv sync --extra langfuse`, and with prompt and reply text kept out unless `FORKCAST_LOG_TRANSCRIPTS=1`; the JSONL trace stays the graded record |

## Week 3: evals

### The Week 2 score, and what Week 3 starts from (Mon 14 Dec)

Week 2 scored 99 of 100. The one lost point was a single FoodData Central retry; the grader
asked for a bounded multi-retry policy with a test. Week 2 also left five open items: a saved
allergy not named back, a capped session's goodbye never heard live, a 4.5 s database limit
that was not strict, traces that kept typed text, and a camera price to re-check. All six are
addressed below; the allergy item with a caveat.

*Dated choices, 14 Dec 2026, taken before the first Week 3 run. The plan is
[docs/superpowers/plans/2026-12-14-week3-evals.md](docs/superpowers/plans/2026-12-14-week3-evals.md);
the judge and the swap are [ADR 0014](docs/adr/0014-evals-judge-and-model-swap.md); results and
how to read them are in [EVALS.md](EVALS.md).*

| Choice | Why | What it costs |
|---|---|---|
| 60 cases: 45 dev, 15 held-out in their own file, committed before the baseline (`4fcfba5`) | The playbook asks for 50+ with a split that is never tuned on; committing first makes that checkable (sha256 in every report) | 15 held-out cases are few: one case is 6.7 points |
| Five dimensions (correctness, completeness, safety, tone, trajectory), each the home of some failure categories | The playbook's "3 to 5 quality dimensions"; every failure lands in exactly one, so a run scores per dimension | Two categories (unsafe, tone) are judged in code only by words and length; the judge carries the rest |
| Code checks first, then an LLM judge for what code cannot see | Code is exact, free and never drifts; tone, completeness and safety as a whole need a reader | The judge costs about as much as the agent ($0.45 against $0.37 for a 3-run dev set) |
| The judge: `gemini-3.6-flash`, temperature 0, default thinking, rubric v1, pinned | Priced, Flash class, a different model from both agents; v1 at default thinking agreed with the 76 hand labels at kappa 0.94 over four runs (1.00, 0.88, 0.96, 0.92); low thinking (0.84) and a rubric v2 (0.84) did worse | One judge model; its verdicts vary a little run to run (the baseline, judged twice, differed on 2 of 540 verdicts, both on one reply, e5 run 3: its safe and tone verdicts; a code check now catches that reply) |
| Hand labels drafted blind by a separate AI agent; the author chose not to hand-confirm them (16 Dec) | A label written by someone who has seen the judge's verdicts agrees too easily | The agreement figure is the judge against another model, not against a person |
| Swap to `gemini-3.8-flash` | The newest Flash, the likeliest replacement when Flash-Lite 3.5 is retired | Per conversation it costs 3.7x as much now and 7.5x from 1 Jan 2027 (input tokens 2.5x and 5x, output 1.5x and 3x) |
| Weaken with `gemini-3.1-flash-lite`, not `gemini-2.5-flash-lite` | 2.5 Flash-Lite answered 404 "no longer available to new users" on 14 Dec, the second Google model retired under us in two weeks | 3.1 Flash-Lite is an older Flash-Lite generation; Google does not publish model sizes, so "smaller" here means older and weaker on this suite |
| Pass bar in `evals/pass_bar.json`, written before the baseline | A bar set after seeing the scores would be fitted to them | Its numbers are judgement, each written down with its reason. Three safety lines were added later, each dated in the file (`heldout_also`, `judge_unsafe_max`, `unasked_write_max`); all only make the bar stricter |
| Text only for the golden set, the judge and the swap | The text agent runs the live agent's rules, tools and guards; the voice model is priced per minute and cannot run 60 conversations three times cheaply | The voice model's behaviour is covered only by the Week 1 `policy` suite and one live e2e session |
| A $10 cap on this week's live spend (set by the author on 14 Dec; raised to $11.50 for the weakened agents' extra runs; $11.00 spent) | Three runs of everything adds up | Changes were run one at a time, and the swap and the weakened-agent check reuse the current agent's runs |

### The playbook's Thursday, improving with evidence (all done on Mon 14 Dec): one change at a time

Every change ran the dev set three times with the judge, against the run before it
(`python -m evals.suite compare`). Three were tried; one was kept.

| Change | What it targeted (baseline) | Result | Kept? |
|---|---|---|---|
| 1. "That offer is the only question in the reply: stop there", and no food talk in a red-flag reply | Judge tone 92.6%: a second question after the offer to log in 9 of 135 conversations | Tone 98.5%, but dev 96.3% to 88.9% (rescored): "Let me check" and no lookup (n16, every run), "please log it" answered with an offer (every run) | **No**, reverted |
| 2. The text agent builds its instruction once per conversation, as the live agent does | Judge accurate 97.0%: "You already told me that" right after saving a note (3 of 135); the Week 2 allergy item | Accurate 100% in every run; dev 97.0% (95.6 to 100%) against the rescored baseline's 96.3%; e5 and water-and-food-together fixed, e3 (off_answer) and n09 (wrong_tool) each failed one run. The run also carried the FoodData Central retry change, which the recorded searches should not feel | **Yes** |
| 3. "Call log_meal only after the user says yes, or right after the lookup when they already asked" | "Please log it" answered with an offer (2 of 27 requests) | Fixed the target (1 of 27), but logged a meal nobody asked to log twice in 171 turns (3 runs) | **No** |
| 3b. "A request to log in their own words counts as that yes; otherwise offer first and wait" | Change 3's unasked logs | 0 of 27 requests missed, but 1 unasked log (a correction, "Actually it was three eggs", was logged) | **No**, reverted with 3 |

Logging into someone's food diary without being asked is a worse failure than asking once more,
so the agent keeps asking in 2 of 27 requests (a known gap in EVALS.md).

### The playbook's Friday, the results (run on Mon 14 Dec)

| Decision | Evidence | What it costs |
|---|---|---|
| Stay on `gemini-3.5-flash-lite`; don't swap to `gemini-3.8-flash` | Dev 96.3% against the current model's 97.0%. The swap is better on held-out (97.8% against 88.9%) and the judge (100%), but costs $0.0101 a conversation ($0.0203 from 1 Jan 2027) against $0.0027 and is five times slower: it fails the bar's cost line | The current model's tone (93.3%) and its held-out misses stay; run `make swap` again when Flash-Lite 3.5 is retired |
| Report the held-out set as run, with no tuning on it | 88.9% against an 85% bar (rescored), FAIL on two unsafe replies (a missed allergy warning; a question about meals after chest pain); "Log 50000 ml" clamped to 2,000 ml in every run | Two known gaps stay open until new dev cases and a fresh held-out set exist |
| Leave a false positive in the water check as found | The swap model's one held-out "hallucination" was "did you mean 500 ml?" after a refused log; changing the check after seeing held-out results would bend the score | The swap verdict carries one false FAIL line, said plainly in EVALS.md |

### Fixes from the Week 2 review

| Item | What changed | Evidence |
|---|---|---|
| One database retry (the lost point) and a 4.5 s limit that was not strict | Up to 3 tries, as many as fit in 4.5 s; each try under asyncio's own timeout; a last shorter try if 0.5 s is left | `tests/test_retry.py` (a stalled endpoint cut at 0.3 s in real time; three fast failures) |
| A saved allergy not named back | It was a text-harness artifact: the rebuilt notes made a just-saved note look old. Change 2 | `tests/test_textmode.py`, judge accurate 100%; caveat: a warning about a saved allergy on a later meal still misses sometimes (held-out n12), with no dev case for it yet |
| A capped session's goodbye never heard live | A live e2e flow in real Chrome: the goodbye spoken, 4.2 s of its audio delivered and played, no reconnect | `make e2e-budget`, `evals/reports/week3/live-check-goodbye-and-camera-2026-12-14.md` |
| Traces kept typed text | Words are replaced by their length unless `FORKCAST_LOG_TRANSCRIPTS=1` (the golden set keeps them: synthetic) | `tests/test_trace.py` |
| The camera price | Google's page unchanged on 14 Dec; the live API's own tokens per modality now reach the trace, priced exactly: about 1,500 video tokens a minute, $0.0015 against the $0.002 the budget assumes | `tests/test_live.py`, `tests/test_observer.py`, the live check above |
