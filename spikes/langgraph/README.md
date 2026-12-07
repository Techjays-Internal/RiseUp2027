# Spike: Forkcast's tools on LangGraph

Written 2026-12-04, for the framework decision in [DECISIONS.md](../../DECISIONS.md). The
question: could LangGraph carry Forkcast instead of Google ADK? Two parts: run examples E1
and E2 on a LangGraph agent with Forkcast's own tools, and find out from LangGraph's and
langchain-google-genai's source whether either can drive a Gemini Live session.

## Run it

From the repository root. No API key is needed, and `pyproject.toml` and `uv.lock` are not
touched: uv adds the packages to a temporary environment.

```bash
uv run --with langgraph --with langchain-core python spikes/langgraph/spike.py

# Gemini instead of the offline stand-in, when GEMINI_API_KEY is set
# (FORKCAST_SPIKE_MODEL picks the model, default gemini-2.5-flash; --offline forces the stand-in):
uv run --with langgraph --with langchain-core --with langchain-google-genai \
    python spikes/langgraph/spike.py
```

The recorded run is in [OUTPUT.md](OUTPUT.md).

## What was built

`spike.py` (about 330 lines) is a LangGraph `StateGraph` over `MessagesState`:

```
START -> agent --(tool calls?)--> tools -> agent -> ... -> END
                 tools_condition          ToolNode
```

- **Tools.** `lookup_nutrition` and `log_meal` are Forkcast's own functions from
  `forkcast.tools.make_tools`, unchanged, each wrapped with
  `StructuredTool.from_function(coroutine=...)`. Behind them: a `Store` (SQLite in a temporary
  directory), a `FakeClock` at 08:30, and the real `NutritionClient` whose HTTP calls are
  answered by an `httpx.MockTransport` with every search recorded in
  `evals/data/fdc_fixtures.json`. The real result picker chooses the match, so E1 is priced
  from FoodData Central records ("Egg, whole, boiled or poached", 143 kcal per 100 g; "Bread,
  white, toasted", 293 kcal per 100 g).
- **Model.** Without a key, `OfflineModel`: a `langchain_core` `BaseChatModel` subclass written
  for the spike. It is a rule-based stand-in, not a language model. It reads the last message:
  a food mention becomes one `lookup_nutrition` call for the plate, a lookup result becomes the
  plate range and "want me to log it?", a "yes" becomes `log_meal` with the foods of the last
  lookup in the thread, and a `log_meal` result becomes a confirmation. Every number it says
  comes from a tool result. With `GEMINI_API_KEY` set and `langchain-google-genai` installed,
  `ChatGoogleGenerativeAI` takes its place and the graph is the same.
- **Memory.** An `InMemorySaver` checkpointer and one `thread_id` for both turns. E2 works
  only because the checkpointer kept E1: the stand-in finds the foods for `log_meal` in the
  thread's earlier `lookup_nutrition` call.
- **Trace.** `graph.astream(..., stream_mode="updates")` yields one update per graph step; the
  spike prints the node, the time since the previous step, the tool call or result, and token
  usage when the model reports it.

Why not `GenericFakeChatModel` or `FakeMessagesListChatModel` from `langchain_core`: neither
overrides `bind_tools` (the base class raises `NotImplementedError`), and both replay fixed
messages, so the reply after the lookup would have to contain a number typed into the script
rather than one read from the tool result. Why not `create_react_agent`: in langgraph-prebuilt
1.1.3 it is marked deprecated ("moved to `langchain.agents`"), and the explicit graph above
takes seven lines in `build_graph()`.

## What happened

E1 made one `lookup_nutrition` call for both foods, the reply gave the tool's plate range
(190 to 260 kcal) and asked to log it, and nothing was logged. E2 called `log_meal` with both
foods and `breakfast`; `log_meal` recomputed the calories from the E1 lookup and saved one
meal. See [OUTPUT.md](OUTPUT.md).

Two keyless checks outside the recorded run:

- With `langchain-google-genai` 4.5.4, `ChatGoogleGenerativeAI(...).bind_tools(tools)` builds
  Gemini function declarations for both tools: the nested `FoodPortion` and `MealItem` objects
  are inlined (it logs "Key '$defs' is not supported in schema, ignoring" while doing so) and
  the `Literal` label and source become enums. The pydantic bounds (`grams` 1 to 2000) do not
  reach the declaration.
- Given a call with `grams: 0`, `ToolNode` validates the arguments against the tool's pydantic
  schema, does not run the function, and returns a `ToolMessage` with `status="error"` and the
  text "items.0.grams: Input should be greater than or equal to 1 ... Please fix the error and
  try again." ADK 2.16 does much the same (`FunctionTool._validate_args`), so this is not a
  difference between the two.

## What was easy

- **The tools ported unchanged.** Forkcast's tool functions are plain async Python with type
  hints and docstrings. `StructuredTool.from_function` read the same signatures and docstrings
  ADK's `FunctionTool` reads. Grounding (calories only from lookups) lives in the tools, so it
  came along for free.
- **Control flow is explicit.** The agent/tools loop is visible in the graph, and
  `recursion_limit` caps the steps of a turn.
- **Per-step visibility.** `stream_mode="updates"` gives each model step and tool step as it
  happens, which is the per-step trace the Week 1 rubric asks for. Live ADK runs have no
  equivalent (see DECISIONS.md, the reflection).
- **Conversation memory.** A checkpointer and a `thread_id` carried E1 into E2 with no code
  of ours.
- **A keyless model.** Subclassing `BaseChatModel` takes `_generate`, `_llm_type` and a
  `bind_tools` override.

## What was missing for Forkcast

Forkcast is a live voice session with an optional camera, on `gemini-4-live`, where the model
speaks first and speaks up when food comes into view. That is the part LangGraph does not do.

### Evidence: LangGraph and langchain-google-genai do not drive Gemini Live

Checked in the installed packages (langgraph 1.2.25, langgraph-sdk 0.4.14, langchain-core
1.9.0, langchain-google-genai 4.5.4) on 2026-12-04:

1. **langchain-google-genai only calls the request/response API.** The model calls in
   `langchain_google_genai/chat_models.py` are `client.models.generate_content` (line 4442),
   `async_client.models.generate_content` (4485), `generate_content_stream` (4528, 4591) and
   `count_tokens` (4640). Nothing in the package calls `client.aio.live.connect`, and a search
   of the package for "bidi", "realtime", "websocket", "send_realtime" and "proactiv" finds
   nothing. Live models appear only as capability metadata: `data/_profiles.py` (generated
   from models.dev) lists `gemini-3.1-flash-live-preview` at line 393 with `audio_inputs` and
   `video_inputs` true, but no code path opens a live session for it, and there is no
   `gemini-4-live` entry.
2. **A LangGraph run takes one input.** `Pregel.stream` and `Pregel.astream`
   (`langgraph/pregel/main.py`, lines 2785 and 3200) are documented as "Stream graph steps for
   a single input"; their input is `InputT | Command | None`. Every `StreamMode`
   (`langgraph/types.py`, line 134: values, updates, checkpoints, tasks, debug, messages,
   custom, tools) streams output. There is no way to keep pushing audio or frames into a run
   that is in progress; new input means a new run on the thread (or `Command(resume=...)`
   after an `interrupt()`).
3. **No media transport.** A search of `langgraph/` for "audio", "pcm", "websocket" and
   "realtime" finds nothing. The only WebSocket code is in the client SDK,
   `langgraph_sdk/stream/transport/ws.py`, the "Async WebSocket transport for the v3
   thread-centric protocol": run events from a LangGraph server to a client, not audio.
4. **Audio in langchain-core is a whole clip.** `AudioContentBlock`
   (`langchain_core/messages/content.py`, line 627) carries base64 data, a URL or a file id
   inside one message, for request/response models.
5. **LangChain's own voice guide uses a different architecture.** "Build a voice agent with
   LangChain" (docs.langchain.com/oss/python/langchain/voice-agent, read 2026-12-04) builds the
   "sandwich": speech-to-text, a text agent, text-to-speech, with the app owning the browser
   WebSocket. It describes speech-to-speech models only in general terms and says nothing
   about Gemini Live, camera input or barge-in.

So with LangGraph, Gemini Live would be a second system beside the graph, as the blueprint's
approach B said (section 4).

### What we would hand-build

Each item below is something ADK 2.16 does for Forkcast today, or that Forkcast's
`forkcast/live.py` gets from ADK:

| Piece | With ADK (today) | With LangGraph |
|---|---|---|
| Live connection to `gemini-4-live` with proactive audio and video, transcription and session resumption | `RunConfig` in `make_run_config()`, opened by `Runner.run_live()` | `google.genai` `client.aio.live.connect(model, config=LiveConnectConfig(...))` and its lifecycle, by hand |
| Mic audio (PCM16, 16 kHz) and JPEG frames (at most 1 per second) up | `LiveRequestQueue.send_realtime(Blob)` | `session.send_realtime_input(audio=..., video=...)` in our own upstream task |
| Audio (PCM16, 24 kHz), transcripts, `interrupted` and `turn_complete` down | ADK events from `run_live`, mapped in `event_to_messages()` | our own `session.receive()` loop and mapping |
| Tool calls in a live session, BLOCKING, results sent back | `FunctionTool` with `behavior = BLOCKING`; ADK runs the function and replies | read `tool_call` messages, run the tool (a `ToolNode` could be called here, but outside any graph run), `session.send_tool_response(...)` |
| Barge-in | ADK passes `interrupted` through; the browser flushes its playback buffer | the same flag from our receive loop; the browser part is unchanged |
| Session resumption and `goAway` | ADK stores the handle and reconnects (`google/adk/live/_live_llm_flow.py`, lines 276 to 278, and the reconnect around line 690) | store `session_resumption_update.new_handle`, reconnect on `go_away` or a drop, skip resending history |
| Conversation state | ADK session per live connection (`InMemorySessionService`) | the live session's history lives at Google; the checkpointer would only see what we copy into it (transcripts, tool calls) |

The browser side (`forkcast/web/`, the two AudioWorklets) and Forkcast's tools, store,
guardrails and nudges would not change. The live bridge is the part that would, and it is the
part where ADK did the most work for us; it is also where ADK got in the way (the protocol
shim in [ADR 0002](../../docs/adr/0002-adk-compat-shim-and-adk-pin.md)).

## Verdict

LangGraph handles the request/response half well: the tools, the loop, per-thread memory and
per-step streaming all worked with little code. It does not give us the live half, which is
the reason Forkcast exists: proactive voice and video on Gemini Live. Choosing it would mean
writing the live bridge on `google-genai` ourselves, which ADR 0001 already lists as the
fallback if ADK fails, and then gluing it to a graph that runs once per input.
