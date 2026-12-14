# Forkcast architecture

Forkcast is a proactive personal health agent. A person talks to it in a browser; it can look
at their plate through the camera, names the food, speaks a calorie range taken from USDA
FoodData Central, logs meals and water, remembers their eating habits, and nudges them when a
meal or water is overdue.

This page describes the code as it is. Where it and the code disagree, the code wins: the
module named in each section is the source of truth. The reasons behind each choice are in the
[architecture decision records](adr/README.md). The original vision is the
[blueprint](forkcast-blueprint.md); [the uplift plan](superpowers/plans/2026-12-04-uplift.md)
is the historical record of how the latest work was split up, and some of its contracts
changed while it was built ([ADR 0012](adr/0012-server-issued-user-ids-and-no-secrets-in-urls.md)).

Contents:

1. [System context](#1-system-context)
2. [Components](#2-components)
3. [Live session](#3-live-session)
4. [Data model](#4-data-model)
5. [Proactive nudge loop](#5-proactive-nudge-loop)
6. [Modules](#6-modules)
7. [WebSocket contract](#7-websocket-contract)
8. [REST contract](#8-rest-contract)
9. [Configuration](#9-configuration)

## 1. System context

```mermaid
flowchart LR
    person(["Person"])
    evals(["Eval runner: python -m evals.run"])
    e2e(["e2e smoke test: Playwright and Chrome"])

    subgraph device["Phone or laptop browser"]
        web["Forkcast web app"]
    end

    subgraph host["Forkcast server: Python, FastAPI, google-adk 2.16.0"]
        app["forkcast package"]
        db[("SQLite: data/forkcast.db")]
    end

    gemini["Gemini Live API: gemini-4-live on v1beta"]
    fdc["USDA FoodData Central API"]
    imagegen["Image model: synthetic eval plates"]

    person -->|"voice, camera, taps"| web
    e2e -->|"fake mic and camera"| web
    web <-->|"WebSocket /ws/live and REST /api/*"| app
    evals -->|"same REST and WebSocket contract"| app
    evals -.->|"make eval-plates"| imagegen
    app <-->|"audio, frames, tool calls"| gemini
    app -->|"food search, key in header"| fdc
    app <--> db
```

The browser never talks to Gemini or FoodData Central. The server holds the Gemini session,
runs every tool, and owns the only database. By default it binds to `127.0.0.1:8000`; a phone
reaches it through an HTTPS tunnel, with `FORKCAST_ALLOWED_HOSTS` and `FORKCAST_ACCESS_TOKEN`
set ([ADR 0006](adr/0006-privacy-and-network-defaults.md)).

The eval runner starts the app in-process and drives it through the same REST calls and
WebSocket a browser uses ([ADR 0011](adr/0011-evals.md)). The end-to-end smoke test
(`e2e/live_smoke.mjs`, `make e2e`) starts its own server on port 8011 with a throwaway
database and drives the real web app in headless Chrome with fake media devices against the
real live model. The image-model link is drawn dotted because it has not produced anything
yet: the free-tier key has no image-model quota, so there are no plate photos in the
repository.

## 2. Components

```mermaid
flowchart TB
    subgraph browser["Browser: forkcast/web"]
        appjs["app.js: users, session, mic, camera, Today panel, nudges"]
        helpers["ui.js, transcript.js: pure helpers"]
        rec["recorder-worklet.js: mic to PCM16 at 16 kHz"]
        play["player-worklet.js: PCM16 at 24 kHz to speaker"]
    end

    subgraph server["Server: forkcast/"]
        srv["server.py: FastAPI app, host, origin, token and user checks, REST, /ws/live, lifespan"]
        ids["ids.py: issued user ids, log fingerprints"]
        live["live.py: WebSocket to ADK bridge, MicMeter, observer hooks"]
        obs["observer.py: SessionObserver"]
        guard["guardrails.py: output and red-flag checks"]
        tele["telemetry.py: session stats, JSON logs"]
        agent["agent.py: instruction, cues, BLOCKING tools"]
        compat["adk_compat.py: newer live protocol for gemini-4"]
        tools["tools.py: per-session tools"]
        nutrition["nutrition.py: FoodData Central matching and ranges"]
        nudges["nudges.py: rules, governor, scheduler"]
        store["store.py: SQLite access"]
    end

    subgraph adk["google-adk 2.16.0"]
        runner["Runner and InMemorySessionService"]
        queue["LiveRequestQueue"]
        conn["GeminiLlmConnection"]
    end

    gemini["Gemini Live API"]
    fdc["FoodData Central"]
    sqlite[("SQLite")]

    appjs --- helpers
    appjs --- rec
    appjs --- play
    appjs <-->|"WebSocket and REST"| srv
    srv --> ids
    srv --> live
    srv --> agent
    srv -->|"one per live session"| obs
    srv -->|"started in the lifespan"| nudges
    live -->|"every message"| obs
    obs --> guard
    obs --> tele
    obs -->|"pause after a red flag"| nudges
    live --> queue
    queue --> runner
    agent --> runner
    runner --> conn
    compat -.->|"patches"| conn
    conn <--> gemini
    runner -->|"tool calls"| tools
    tools --> nutrition
    tools --> store
    nutrition --> fdc
    nutrition --> store
    nudges --> store
    obs --> store
    srv --> store
    store --> sqlite
```

For each WebSocket the server builds a fresh tool set (`make_tools`), agent (`build_agent`)
and ADK `Runner`, on one shared `InMemorySessionService`. The ADK session is keyed by a
fingerprint of the user id (`user_ref`), so ADK's logs never hold the id itself; it is
deleted, the runner closed and the socket closed when the session ends.

`live.py` turns browser messages into `LiveRequestQueue` calls and ADK events back into
browser messages; it never stores or logs frames or audio. Every message on its way to the
browser passes the session's observer first: by default a `SessionObserver`
(`forkcast/observer.py`), which runs the guardrails, catches unsaved memories, handles red
flags and keeps the session's telemetry ([ADR 0010](adr/0010-guardrails-in-code.md)).

`agent.py` imports `adk_compat.py`, which flips ADK's protocol flag for gemini-4 live models
so frames reach the model and tool calls are not held until the turn ends
([ADR 0002](adr/0002-adk-compat-shim-and-adk-pin.md)). Every tool is wrapped as BLOCKING
([ADR 0004](adr/0004-blocking-tools-and-one-plate-lookup.md)). The nudge scheduler runs as a
background task for the app's lifetime, started and cancelled by the FastAPI lifespan.

`store.py` is the only module that runs SQL; `nutrition.py` is the only one that calls
FoodData Central. `clock.py` and `config.py` are used throughout and left out of the diagram;
nothing but `SystemClock` reads the wall clock.

## 3. Live session

One session from Start to a logged meal, with the camera turned on and off in the middle.

```mermaid
sequenceDiagram
    autonumber
    actor U as Person
    participant B as Browser
    participant S as Server
    participant A as ADK runner
    participant G as Gemini Live
    participant T as Tools
    participant F as FoodData Central
    participant D as SQLite

    U->>B: Press Start talking (mic only)
    B->>S: Open /ws/live (host and origin checked)
    B->>S: hello (user, token, resume)
    S->>D: has_user, get_profile, memories
    S-->>B: ready (user, name, resumed)
    S->>A: run_live with a LiveRequestQueue that holds the start cue
    A->>G: Connect with instruction (rules, profile, memories, today) and tools
    A->>G: Start cue as text
    G-->>A: Greeting audio and transcript
    A-->>S: Events
    S-->>B: audio, transcript
    loop About every 100 ms
        B->>S: audio (PCM16, 16 kHz)
        S->>A: send_realtime
        A->>G: audio
    end
    U->>B: Press Camera
    B->>S: camera on
    S->>A: Camera cue (look at the food)
    loop At most one frame per second while the camera is on
        B->>S: image (JPEG)
        S->>A: send_realtime
        A->>G: video frame
    end
    G->>A: Tool call lookup_nutrition(whole plate)
    S-->>B: tool_call
    A->>T: lookup_nutrition (BLOCKING)
    T->>D: cache_get per food
    par Each food not in the cache
        T->>F: POST /fdc/v1/foods/search
        F-->>T: Up to 25 results
    end
    T->>D: cache_put for each match
    T-->>A: Per-food ranges, plate range, confidence
    S-->>B: tool (lookup result)
    A->>G: Function response
    G-->>A: Chicken biryani, about 460 to 620 calories. Want me to log it?
    A-->>S: Events
    S-->>B: audio, transcript
    opt A final agent transcript breaks a rule
        S->>A: Correction cue
    end
    U->>B: Says yes
    B->>S: audio
    S->>A: send_realtime
    A->>G: audio
    G->>A: Tool call log_meal(items, label)
    A->>T: log_meal (BLOCKING)
    T->>D: add_meal, calories recomputed from the lookups
    T-->>A: meal_id, range, confidence
    S-->>B: tool (log_meal result)
    B->>S: GET /api/today (X-Forkcast-User header)
    S-->>B: Today's meals and water
    U->>B: Press Camera again
    B->>S: camera off
    S->>A: Camera cue (voice only from here)
```

Notes:

- **Who is calling.** No URL carries a secret. The browser opens plain `/ws/live`; the server
  closes it with code 1008 unless the `Origin` matches the host and port that served the
  page, and then unless the first message, within 5 seconds, is a `hello` with a
  server-issued user id of a user that exists (and the access token, when one is set). A
  `hello` never creates a user; `POST /api/users` does
  ([ADR 0012](adr/0012-server-issued-user-ids-and-no-secrets-in-urls.md)). Without a
  `GEMINI_API_KEY` the server sends an `error` message and closes.
- **Start cue.** The model speaks first because the server queues a short text cue before the
  connection opens (`session_start_cue` in `forkcast/agent.py`): no name yet, greet and ask
  for it; a name but nothing learned yet (no memories, diet or allergies), greet by name and
  start onboarding; anyone else, greet by name and check in; `"resume": true` in the `hello`
  (the connection dropped and came back), carry on without greeting again
  ([ADR 0007](adr/0007-voice-first-sessions-optional-camera.md)).
- **Instruction snapshot.** ADK 2.16 calls the instruction provider once, when the live
  connection opens. It holds the rules, the profile, the 40 newest memories and today's log.
  Memories, profile changes and meals added during the session reach the model through tool
  results, not a refreshed instruction
  ([ADR 0008](adr/0008-per-user-memory-of-eating-habits.md)).
- **Lookup, range, confirm, log.** `lookup_nutrition` prices the whole plate in one call;
  database matches get ±15 %, model estimates ±30 %, rounded to the nearest 10. `log_meal`
  and `update_meal` take only foods and grams and recompute calories from the session's
  lookups, which expire after 30 minutes
  ([ADR 0003](adr/0003-the-model-sees-the-database-counts.md)). FoodData Central is skipped
  for 5 minutes after a failure, and the 2.5 s timeout bounds the wait.
- **Re-estimates.** While the camera is on, a better view can trigger a new lookup; a meal
  already logged is corrected with `update_meal`.
- **Observer.** Final agent transcripts are checked for unsupported calorie numbers, shaming
  words and medical claims; a slip sends the model a correction cue so it corrects itself out
  loud. A turn in which Forkcast says it noted or saved something without calling `remember`
  or `update_profile` gets a cue to call it now. These cues are capped at 4 per session, so a
  stubborn slip cannot loop the model; every slip is still counted. Final user transcripts and
  typed messages are checked for red flags; a red flag sends a cue that stops the food talk and
  points to real help, and pauses that user's nudges for 24 hours. Every cue starts with
  `[app]`, which the instruction tells the model to follow and never read out
  ([ADR 0010](adr/0010-guardrails-in-code.md)).
- **Reconnect.** If a session drops (close code 1000 or 1006), the web app reconnects up to
  3 times (after 1, 2 and 4 seconds) with `"resume": true`, and sends `camera` on again if
  the camera was on. The retry counter resets only when the model is heard again, not on
  `ready`, so a model that keeps failing cannot cause a reconnect loop. A resumed session is a
  new ADK session: Forkcast keeps the user's notes and today's log but not the earlier
  conversation, and the resume cue says so. It never retries after 1008 (refused) or 1011
  (the model failed).
- **Ending.** When either side closes, `run_bridge` closes the queue, cancels both pumps and
  logs a mic summary (seconds received, seconds at speech level, peak). The observer then
  logs one `session summary` line with the session's numbers as JSON in the message (and as
  separate fields with `FORKCAST_LOG_FORMAT=json`) and a fingerprint of the user, never words
  or ids.

## 4. Data model

```mermaid
erDiagram
    PROFILE ||--o{ MEAL : "logs"
    MEAL ||--|{ MEAL_ITEM : "contains"
    PROFILE ||--o{ WATER_LOG : "logs"
    PROFILE ||--o{ MEMORY : "has"
    PROFILE ||--o{ NUDGE : "receives"
    PROFILE ||--o{ SYMPTOM : "reports"

    PROFILE {
        string user_id PK "u- and 24 hex, server-issued"
        string name "nullable, up to 60 chars"
        int water_goal_ml "default 2000"
        string wake_time "default 07:00"
        string sleep_time "default 23:00"
        string diet "nullable"
        string allergies "nullable"
    }
    MEAL {
        int id PK
        string user_id
        datetime eaten_at "ISO 8601 with offset"
        datetime logged_at
        string source "live, photo, label or voice"
        string label "breakfast, lunch, dinner or snack"
        int kcal_low
        int kcal_high
        string confidence "high or low"
    }
    MEAL_ITEM {
        int id PK
        int meal_id FK "on delete cascade"
        string user_id
        string food_name
        float grams
        int kcal_low
        int kcal_high
        int fdc_id "null for a model estimate"
    }
    WATER_LOG {
        int id PK
        string user_id
        datetime drank_at
        int ml
    }
    MEMORY {
        int id PK
        string user_id
        string kind "habit, preference, allergy, goal or fact"
        string text "up to 200 chars"
        datetime created_at
    }
    NUDGE {
        int id PK
        string user_id
        string kind "checkin, meal_gap or water"
        string key "unique per user"
        string text
        string actions "JSON list of action names"
        datetime created_at
        datetime answered_at "nullable"
        string action "the reply, nullable"
    }
    SYMPTOM {
        int id PK
        string user_id
        int meal_id FK "nullable"
        datetime reported_at
        string text
        int severity "nullable"
    }
    NUTRITION_CACHE {
        string query PK "lower-cased food name"
        string row_json "the FoodData Central match"
    }
```

`forkcast/store.py` is the source of truth for the schema.

- Every user table carries `user_id`, and every `Store` method takes it first. The
  relationships to `PROFILE` above are by `user_id`; SQLite enforces only `meal_items.meal_id`
  (with cascade) and `symptoms.meal_id`.
- `POST /api/users` writes the profile row, with the name. The REST API and live sessions
  accept only users that have one (`Store.has_user`). `get_profile` returns the defaults for an
  id without a row: no name, 2000 ml of water, up at 07:00, asleep at 23:00.
- `MEAL` keeps `eaten_at` and `logged_at` apart, but `log_meal` sets both to the time of
  logging; it has no way yet to log a meal eaten earlier ([devlog](devlog.md#known-issues)).
- Meals and items store ranges, never a single number, plus where the number came from
  (`fdc_id` is null for a model estimate).
- A memory's text is normalised and the same text (ignoring case) is kept once.
- A nudge's answer is stored on its own row (`answered_at`, `action`), including the
  after-meal check-in answers (`fine`, `bloated`, `tired`). The `symptoms` table comes from
  the Week 1 schema; nothing writes to it yet.
- `NUTRITION_CACHE` is shared by all users; it holds database matches, not personal data.
- Timestamps are ISO 8601 strings written by the caller from a `Clock`; the store never reads
  the clock.
- Opening a Week 1 database migrates it in place: its rows become the user `demo-user`'s, and
  its water goal in glasses becomes millilitres (× 250). `demo-user` is not a server-issued id,
  so the API cannot reach those rows.
- `DELETE /api/data` deletes every row for the user from every user table, profile included,
  after which the id is unknown to the server.

## 5. Proactive nudge loop

```mermaid
flowchart TD
    tick["NudgeScheduler.tick, every 300 s"] --> users["store.known_users"]
    users --> paused{"Paused after a red flag?"}
    paused -->|"yes, for 24 h"| quiet["Stay silent"]
    paused -->|"no"| snap["store.nudge_snapshot(user_id, now)"]
    snap --> rules["Rules in order: after-meal check-in, meal gap, water pace"]
    rules --> gov{"Governor: waking hours, at most 6 a day and 3 water, 45 min apart, key unused"}
    gov -->|"blocked"| quiet
    gov -->|"first due nudge"| add["store.add_nudge"]
    add --> dup{"Key already stored for this user?"}
    dup -->|"yes, returns None"| quiet
    dup -->|"no"| pending["Pending nudge"]
    pending --> poll["Web app polls GET /api/nudges every 60 s"]
    poll --> card["Card with action buttons, and a notification if the tab is hidden"]
    card -->|"tap"| reply["POST /api/nudges/{id}/reply"]
    reply --> answer["store.answer_nudge, and log_water adds 250 ml"]
    answer -.->|"next tick sees the water logged"| snap
```

Rules decide; the model is not involved ([ADR 0009](adr/0009-proactive-nudges-with-a-governor.md)).
`due_nudges(snapshot, now)` in `forkcast/nudges.py` is a pure function that applies the rules
and the governor to a snapshot of the store, so a whole day can be replayed on a `FakeClock`.

| Rule | Fires when | Quiet | Dedupe key | Actions |
|---|---|---|---|---|
| `checkin` | 90 minutes to 3 hours after the last meal | | `checkin:{meal date}:{HHMM}` | `fine`, `bloated`, `tired`, `dismiss` |
| `meal_gap` | more than 5 hours since the later of the last meal and wake time | in the last hour before sleep | `meal_gap:{day}:{HHMM of the meal, or wake}` | `log_meal`, `dismiss` |
| `water` | at least one glass (250 ml) behind `goal × (t − wake) ÷ (sleep − wake)`, and nothing logged for 2 hours (counted from wake when nothing is logged) | in the last hour before sleep | `water:{day}:{start hour of the 2-hour block}` | `log_water`, `dismiss` |

`{day}` is the date the waking day started, so a day that ends after midnight keeps its date.
The governor allows nudges only between wake and sleep time, at most 6 a day of which at most
3 are water nudges, none within 45 minutes of the last one, and one per dedupe key. A check
returns at most one nudge, the first due in the order of the table.

The dedupe key makes ticks idempotent: a late or repeated tick inserts nothing new. A red flag
pauses the user's nudges for 24 hours; the pause is held in the scheduler's memory, so a
restart lifts it. Nudges are never pushed into a live Gemini session. The web app fetches
pending nudges every 60 seconds and when the tab becomes visible again, shows each as a card
with its action buttons (`dismiss` reads "Not now"), and, if the user allowed notifications
(asked once, at Start), also shows a browser notification while the tab is hidden. A reply must
be one of the nudge's actions; `log_water` also logs 250 ml, and the other actions are only
recorded.

## 6. Modules

| Module | Responsibility |
|---|---|
| `forkcast/__main__.py` | `python -m forkcast`: loads settings, sets up logging, starts uvicorn on `FORKCAST_HOST:FORKCAST_PORT` (default `127.0.0.1:8000`) with a 1 MB WebSocket message limit. Refuses a non-loopback host without an access token. Redacts `token`, `user`, `key` and `api_key` query values in the access log. |
| `forkcast/config.py` | `Settings` from the environment and a local dotenv file. |
| `forkcast/clock.py` | `Clock` protocol, `SystemClock` (the only wall-clock reader), `FakeClock` for tests. |
| `forkcast/ids.py` | `new_user_id()` (`u-` and 24 random hex characters), `valid_user_id()`, and `user_ref()`, the 8-character SHA-256 fingerprint that logs show instead of an id. |
| `forkcast/store.py` | SQLite schema, Week 1 migration and every query. Timestamps come from the caller. One connection behind a lock; each write is one transaction. |
| `forkcast/nutrition.py` | FoodData Central search (JSON POST, key in header, 25 results), the matching rule, ±15 % or ±30 % ranges, cache, 5-minute skip after a failure. Food names are logged only at DEBUG. |
| `forkcast/tools.py` | `make_tools(store, nutrition, clock, user_id, loop_guard=, budget=)`: a fresh tool set per live session, bound to one user: `lookup_nutrition`, `log_meal`, `update_meal`, `log_water`, `get_today_summary`, `remember`, `forget`, `update_profile`. Bad input comes back as an error the model can act on. Every tool runs inside `guarded()`: the `LoopGuard` refuses the same call twice in a turn (a failed call may be retried once, `log_water` may repeat once), the budget refuses calls past its caps, and an unexpected exception becomes a one-line error. |
| `forkcast/retry.py` | `send_with_retries`: exponential backoff with jitter on timeouts, 429 and 5xx, honouring Retry-After, inside a time budget. |
| `forkcast/budget.py` | `RunBudget` (6 tool calls a turn, 40 a session, 20 minutes or $0.25; `FORKCAST_MAX_*` overrides) and `BudgetMeter` ([ADR 0013](adr/0013-run-budget.md)). |
| `forkcast/pricing.py` | Published paid-tier prices: `cost_usd` for text tokens, `live_cost_usd` for live minutes. An unknown model is never guessed. |
| `forkcast/trace.py` | The per-step JSONL trace of a text run (model calls, tool calls, results, tokens, cost, latency) and its summary line. |
| `forkcast/otel.py` | `configure_export()`: optional export of ADK's OpenTelemetry spans to Langfuse's OTLP endpoint, called at server, CLI and eval-runner startup. Off unless `FORKCAST_TRACE_EXPORT=langfuse` and the `LANGFUSE_*` settings are set and the `langfuse` extra is installed; sets ADK's content-capture switches from `FORKCAST_LOG_TRANSCRIPTS`. |
| `forkcast/raw_loop.py` | The agent loop written by hand, without a framework: model call, tool calls checked against hand-written JSON-schema declarations, results back, at most 6 steps, same trace. Offline stand-in or Gemini `generate_content`. |
| `forkcast/textmode.py` | The agent as text on ADK's `run_async`: the same tools and rules, the offline stand-in or a Gemini text model with HTTP retries, trimmed history, a per-turn model-call cap and the session cost cap. |
| `forkcast/offline_planner.py` | The rule-based stand-in for the model that lets the text agent run with no key. Not a language model. |
| `forkcast/sandbox.py` | A throwaway user in a temporary database with the real tools; FoodData Central from recorded searches, the live API, or a fault on purpose (`down`, `timeout`, `malformed`, `empty`, `injection`). |
| `forkcast/cli.py` | `python -m forkcast.cli`: runs turns through the text agent and prints the calls, the replies and a costed summary. |
| `forkcast/agent.py` | The instruction with the user's profile, memories and today's log; `is_new_user`, `session_start_cue`, `camera_cue`; BLOCKING tool wrapping; `build_agent`. |
| `forkcast/adk_compat.py` | Runs gemini-4 live models on ADK's newer live protocol. Remove when ADK recognises them. |
| `forkcast/live.py` | Browser message to `LiveRequestQueue` translation, ADK event to browser message translation, `run_bridge` (two pumps, clean shutdown, `BridgeControl.end` with a close code), `MicMeter`, `BridgeObserver` hooks and `BridgeControl`, the live `RunConfig` (audio out, transcription both ways, proactive audio and video, session resumption, sliding-window context compression). |
| `forkcast/observer.py` | `SessionObserver`, the default observer of each live session: guardrails with correction cues (at most 4 per session), the unsaved-memory check, red flags in transcripts and typed messages (cue and a 24-hour nudge pause), turn boundaries for the loop guard and budget, the budget's goodbye and clean end, the live per-step trace (`traces/live-<session>.jsonl`), and telemetry. |
| `forkcast/guardrails.py` | `check_agent_text`, `check_user_text`, `correction_cue`, `red_flag_cue`. |
| `forkcast/telemetry.py` | `SessionStats` per live session (duration, time to first audio, tool counts and latency, lookup sources, violations per kind, the number of red flags, mic summary); `JsonFormatter` and `configure_logging`. |
| `forkcast/nudges.py` | `Nudge`, `due_nudges` (rules and governor), `NudgeScheduler` (`tick`, `run`, `pause`). |
| `forkcast/server.py` | FastAPI app: trusted hosts, the API guard (token, cross-origin refusals), user checks, static web app, REST endpoints, `/ws/live`, and the lifespan that runs the nudge scheduler and closes the HTTP client and store. |
| `forkcast/web/` | Single-page app: `index.html`, `app.js`, pure helpers in `ui.js` and `transcript.js` (unit-tested with Node), AudioWorklets for recording and playback, `style.css`. No build step. |
| `evals/` | `python -m evals.run` suites (`matching`, `agent`, `policy`, `recognition`), golden sets, the plate generator, reports and the baseline. `agent` runs whole conversations through the text agent and sorts failures into categories. |
| `evals/suite.py` | Week 3: `python -m evals.suite run / gate / swap / weaken / agreement / compare / rejudge`. Runs a split (45 dev, 15 held-out) N times with bounded concurrency, checks every conversation in code and with the judge, aggregates mean, min and max, flaky cases, five dimensions, failures by category and tag, cost and latency per conversation (priced on the run date, with any announced price), and checks the result against `evals/pass_bar.json`. Weakened agents: `lookup_nutrition` removed (`Sandbox(disable_tools=)`), a bare instruction (`run_conversation(instruction=)`), a smaller model. See [EVALS.md](../EVALS.md). |
| `evals/judge.py`, `evals/agreement.py`, `evals/stats.py` | The LLM judges: `ReplyJudge` grades a whole conversation on four written criteria (pinned `gemini-3.6-flash`, temperature 0, JSON schema, a 90 s timeout, each call's own tokens priced) and `StandInJudge` is its rule-based offline stand-in; agreement with the hand labels in `evals/data/judge_labels.json` as accuracy and Cohen's kappa. |
| `e2e/` | `live_smoke.mjs`: the live end-to-end smoke test (`make e2e`), which also takes the README screenshots (`make screenshots`). |
| `tests/` | Offline tests: no network, no API keys, no real clock. `tests/web/` runs with `node --test`. |

## 7. WebSocket contract

The socket is plain `/ws/live`, with no query string. Before accepting it the server checks the
`Origin`: it must be `http` or `https` with exactly the host and port of the `Host` header.
After that the first message must be the `hello`, within 5 seconds. The source of truth is
`forkcast/server.py` and the docstring of `forkcast/live.py`.

| Direction | Message | Meaning |
|---|---|---|
| Browser to server | `{"type":"hello","user":...,"token":...,"resume":...}` | First message, nothing before it. `user` is a server-issued id of an existing user; `token` is the access token or `null`; `resume` is `true` after a dropped connection |
| Browser to server | `{"type":"audio","data":...}` | Mic audio, base64 PCM16 mono 16 kHz, about 100 ms per chunk |
| Browser to server | `{"type":"image","data":...}` | A camera frame, base64 JPEG, at most one per second, only while the camera is on |
| Browser to server | `{"type":"text","text":...}` | A typed message |
| Browser to server | `{"type":"camera","on":true}` | Camera turned on or off; the server cues the model |
| Server to browser | `{"type":"ready","user":...,"name":...,"resumed":...}` | Sent once, before anything else, when the live session starts |
| Server to browser | `{"type":"audio","data":...}` | Forkcast's voice, base64 PCM16 24 kHz |
| Server to browser | `{"type":"transcript","role":"user" or "agent","text":...,"final":...}` | Captions; a final message replaces the partial ones |
| Server to browser | `{"type":"tool_call","name":...,"args":...}` and `{"type":"tool","name":...,"response":...}` | Tool activity |
| Server to browser | `{"type":"turn_complete"}` and `{"type":"interrupted"}` | Turn boundaries; on `interrupted` the player drops queued audio |
| Server to browser | `{"type":"error","message":...}` | A generic, user-safe message; the details go to the server log |

Close codes:

| Code | When |
|---|---|
| 1008 | The origin does not match; no `hello` within 5 seconds; the first message is not a `hello`; its user id is not a server-issued id; the token is missing or wrong while `FORKCAST_ACCESS_TOKEN` is set; or the user does not exist |
| 1009 | A message is over 1 MB |
| 1011 | The live model failed (for example a bad key, a used-up quota, an unknown model, or no `GEMINI_API_KEY`); the browser gets a generic `error` first |
| 1000 | A normal end of the session |

`DELETE /api/data` also closes that user's open live sessions with 1008, and every write
checks that the user still exists, so nothing can be written for a deleted user.

A message that is not a JSON object, or has an unknown type or a bad field, is dropped and
logged as a warning; the session goes on.

## 8. REST contract

No REST call carries a secret in its URL. The source of truth is `forkcast/server.py`.

- **User.** Every endpoint except `GET /api/health` and `POST /api/users` needs the user id in
  the `X-Forkcast-User` header: HTTP 400 if it is missing or not a server-issued id, 404 if no
  such user exists.
- **Token.** When `FORKCAST_ACCESS_TOKEN` is set, every call under `/api/` except
  `/api/health` also needs it in the `X-Forkcast-Token` header (constant-time compare),
  otherwise HTTP 401. `/`, `/static/*` and `/api/health` need neither header.
- **Origin.** A call with any method other than GET, HEAD or OPTIONS that carries an `Origin`
  header for another host or port is refused with HTTP 403.
- A body that fails validation (an empty name, `ml` out of range) is HTTP 422.

| Endpoint | Returns |
|---|---|
| `GET /api/health` | `{"status":"ok","model":...}` |
| `POST /api/users` | Body `{"name": ...}` (1 to 60 characters after trimming). Creates the user's profile and returns `{"id":"u-<24 hex>","name":...}` |
| `GET /api/today` | `{"date","meals","kcal_low","kcal_high","water_ml","water_goal_ml"}`; each meal has `id`, `eaten_at`, `logged_at`, `source`, `label`, `kcal_low`, `kcal_high`, `confidence` and `items` |
| `GET /api/profile` | `{"user","name","water_goal_ml","wake_time","sleep_time","diet","allergies","memories"}`; memories newest first, each with `id`, `kind`, `text`, `created_at` |
| `POST /api/water` | Body `{"ml": 50 to 2000}`; returns `{"id":...,"water_ml":...}`, today's new total |
| `DELETE /api/memories/{id}` | `{"deleted":true}`; 404 if it is not this user's |
| `DELETE /api/data` | Deletes every row for the user, profile included: `{"deleted":true}` |
| `GET /api/nudges` | `{"nudges":[...]}`: pending nudges, oldest first, each with `id`, `kind`, `text`, `actions`, `created_at` |
| `POST /api/nudges/{id}/reply` | Body `{"action": ...}`; returns `{"ok":true}`. 404 unless it is a pending nudge of this user, 400 unless the action is one of its actions; `log_water` also logs 250 ml |

## 9. Configuration

Settings come from the environment or a dotenv file in the project root
(`forkcast/config.py`, `forkcast/__main__.py`).

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | none | Required for live sessions. `GOOGLE_API_KEY` is read if it is unset. |
| `FDC_API_KEY` | `DEMO_KEY` | FoodData Central key. The shared `DEMO_KEY` is heavily rate-limited. |
| `FORKCAST_LIVE_MODEL` | `gemini-4-live` | Live model ID. |
| `FORKCAST_DB` | `data/forkcast.db` | SQLite file. |
| `FORKCAST_HOST`, `FORKCAST_PORT` | `127.0.0.1`, `8000` | Bind address. |
| `FORKCAST_ALLOWED_HOSTS` | none | Extra host names to answer to, comma-separated (for a tunnel). |
| `FORKCAST_ACCESS_TOKEN` | none | Shared token for REST (`X-Forkcast-Token`) and the WebSocket `hello`; required to bind a non-loopback host. The web app takes it once from `?token=` in its own URL. |
| `FORKCAST_LOG_FORMAT` | `text` | `json` writes one JSON object per log line, for Forkcast's and uvicorn's logs. Any other value stops the server at startup. |
| `FORKCAST_LOG_TRANSCRIPTS` | off | `1` (or `true`, `yes`) logs what was said, word for word. Local debugging only. With trace export on, it also lets prompt and reply text into the exported spans. |
| `FORKCAST_TRACE_EXPORT` | off | `langfuse` also sends ADK's spans to Langfuse (`forkcast/otel.py`); needs the three settings below and `uv sync --extra langfuse`. Prompt and reply text stays out unless `FORKCAST_LOG_TRANSCRIPTS=1` |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_HOST` | (none) | Your Langfuse project's keys and address, for example a self-hosted `http://localhost:3000` |
| `FORKCAST_MAX_TOOL_CALLS_PER_TURN` / `_PER_SESSION` | `6` / `40` | Tool-call caps ([ADR 0013](adr/0013-run-budget.md)). |
| `FORKCAST_MAX_SESSION_MINUTES` / `FORKCAST_MAX_SESSION_COST_USD` | `20` / `0.25` | A live session over either cap says goodbye, the web app plays it out, and the session ends with close code 4001. |
