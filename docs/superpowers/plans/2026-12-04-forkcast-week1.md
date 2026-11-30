# Forkcast Week 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up Forkcast for the Sat Dec 5 showcase: point a laptop camera at a plate, Gemini 4 Live names the food unprompted, speaks a calorie range grounded in FoodData Central, and logs the meal on "yes"; the Today panel shows it.

**Architecture:** A FastAPI server holds one ADK live session per browser WebSocket. The browser streams 16 kHz PCM mic audio and ≤1 fps JPEG frames up and plays 24 kHz PCM back. ADK runs `gemini-4-live` with proactive audio and video on, and executes three tools (`lookup_nutrition`, `log_meal`, `get_today_summary`) against a SQLite store. All time comes from a `Clock`.

**Tech Stack:** Python 3.13 (uv), google-adk 2.16, google-genai 3.7, FastAPI + uvicorn, httpx, SQLite (stdlib), plain HTML/JS with AudioWorklets, pytest + pytest-asyncio.

**Spec:** `docs/forkcast-blueprint.md` (sections 5, 6, 8, 11 are the Week 1 scope)

## Global Constraints

- Python `>=3.12,<3.14`; `google-adk>=2.16.0`; `google-genai>=3.7.0` (already in `pyproject.toml`, venv built).
- Live model ID from config, default `gemini-4-live`. Gemini API version `v1beta`, set by giving the ADK `Gemini` model `base_url="https://generativelanguage.googleapis.com/v1beta"` (ADK otherwise uses `v1alpha` for live).
- `RunConfig.proactivity = types.ProactivityConfig(proactive_audio=True, proactive_video=True)`. ADK 2.16 passes it through for `gemini-4-live` (it only strips it for `gemini-3.x` live models).
- Live input: audio `audio/pcm;rate=16000` (16-bit LE mono); video `image/jpeg`, at most 1 frame per second. Output audio is 16-bit PCM at 24 kHz.
- Only `SystemClock` may read the wall clock. Everything else takes a `Clock`.
- Calorie numbers come from `lookup_nutrition`, always as a range, rounded to the nearest 10.
- Camera frames are never written to disk or the database.
- Secrets come from `.env` (`GEMINI_API_KEY`, optional `FDC_API_KEY`, default `DEMO_KEY`). `.env` is git-ignored.
- Commits: no `Co-Authored-By` trailer (user's global rule).

## Review Focus

1. **Missing `GEMINI_API_KEY`** → the server still starts and `/api/today` works; `/ws/live` sends `{"type":"error","message":...}` naming the variable, then closes. (Task 4 test)
2. **FoodData Central rate limit or outage (DEMO_KEY allows ~30 requests/hour)** → `lookup_nutrition` falls back to the model's own per-100 g estimate, marked `confidence="low"`, with a wider range, never raises. (Task 2 test)
3. **The model calls `log_meal` twice for the same plate** → the second call with the same food names within 2 minutes returns the existing meal id and stores nothing new. (Task 3 test)
4. **Browser closes the tab mid-session** → the server closes the `LiveRequestQueue` and cancels both pump tasks with no traceback. (Task 4 test on the session runner's cleanup)
5. **Camera or mic permission denied** → the web app shows which permission is missing instead of a silent black screen. (Task 5 manual check)

---

## File Structure

| File | Responsibility |
|---|---|
| `forkcast/config.py` | `Settings` dataclass loaded from env / `.env` |
| `forkcast/clock.py` | `Clock` protocol, `SystemClock`, `FakeClock` |
| `forkcast/store.py` | SQLite schema (all six spec tables plus `nutrition_cache`) and the Week 1 queries |
| `forkcast/nutrition.py` | FoodData Central client, range maths, cache, fallback |
| `forkcast/tools.py` | ADK tool functions bound to store, nutrition and clock |
| `forkcast/agent.py` | Agent instruction and `build_agent` |
| `forkcast/live.py` | Pure translation between browser messages, `LiveRequestQueue` and ADK events; session pump |
| `forkcast/server.py` | FastAPI app: static web app, `/api/today`, `/ws/live` |
| `forkcast/__main__.py` | `python -m forkcast` runs uvicorn on `0.0.0.0:8000` |
| `forkcast/web/` | `index.html`, `app.js`, `style.css`, `recorder-worklet.js`, `player-worklet.js` |
| `tests/` | one test file per module |

---

### Task 1: Project basics, config, clock and store

**Files:**
- Create: `.gitignore`, `.env.example`, `forkcast/__init__.py`, `forkcast/config.py`, `forkcast/clock.py`, `forkcast/store.py`
- Test: `tests/test_clock.py`, `tests/test_store.py`

**Interfaces:**
- Produces:
  - `Settings(gemini_api_key: str | None, fdc_api_key: str, live_model: str, db_path: str)`; `load_settings() -> Settings` (defaults: `fdc_api_key="DEMO_KEY"`, `live_model="gemini-4-live"`, `db_path="data/forkcast.db"`).
  - `class Clock(Protocol): def now(self) -> datetime` (timezone-aware). `SystemClock()`; `FakeClock(start: datetime)` with `advance(**timedelta_kwargs) -> None` and `set(dt: datetime) -> None`.
  - `Store(path: str)` (`":memory:"` allowed): `add_meal(eaten_at: datetime, logged_at: datetime, label: str, source: str, items: list[dict]) -> int`, `meals_on(day: date) -> list[dict]` (each meal with its `items`), `find_recent_duplicate(food_names: list[str], since: datetime) -> int | None`, `today_summary(day: date) -> dict` with keys `meals`, `kcal_low`, `kcal_high`, `water_ml` (0 in Week 1), `cache_get(query: str) -> dict | None`, `cache_put(query: str, row: dict) -> None`.
  - Item dict keys: `food`, `grams`, `kcal_low`, `kcal_high`, `fdc_id` (nullable).

- [ ] **Step 1: `git init`, `.gitignore` (`.venv/`, `.env`, `data/`, `__pycache__/`, `docs/deck/node_modules/`), `.env.example` listing the three variables.**
- [ ] **Step 2: Write failing tests**
  - `test_fake_clock_advances`: `FakeClock(datetime(2026,12,5,12,40,tzinfo=UTC))`, `advance(minutes=15)` → `now()` is 12:55.
  - `test_system_clock_is_timezone_aware`: `SystemClock().now().tzinfo is not None`.
  - `test_add_meal_and_read_back`: add lunch with two items (biryani 300 g 540–740; raita 100 g 50–70) → `meals_on(date(2026,12,5))` returns one meal, two items, label `"lunch"`.
  - `test_eaten_at_and_logged_at_are_separate`: eaten 12:00, logged 15:00 → both stored as given.
  - `test_today_summary_sums_ranges`: two meals → `kcal_low`/`kcal_high` are sums; meals on another day are excluded.
  - `test_find_recent_duplicate`: same food names (case-insensitive, order-insensitive) logged 1 min ago → returns that id; logged 3 min ago with `since` = now − 2 min → `None`.
  - `test_cache_round_trip`.
- [ ] **Step 3: Run `uv run pytest tests/test_clock.py tests/test_store.py -v`** → fails (modules missing).
- [ ] **Step 4: Implement.** Store timestamps as ISO 8601 strings with offset; `meals_on` filters on the local date part of `eaten_at`. Create all spec tables (`profile`, `meals`, `meal_items`, `water_logs`, `symptoms`, `nudges` with `idempotency_key UNIQUE`) plus `nutrition_cache`, so Week 2 needs no migration. `check_same_thread=False`.
- [ ] **Step 5: Run the tests** → PASS.
- [ ] **Step 6: Commit** `feat: clock, config and SQLite store`.

### Task 2: Nutrition lookup

**Files:**
- Create: `forkcast/nutrition.py`
- Test: `tests/test_nutrition.py`

**Interfaces:**
- Consumes: `Store.cache_get/cache_put` (Task 1).
- Produces: `NutritionClient(api_key: str, store: Store, http: httpx.AsyncClient | None = None)`; `async lookup(food: str, grams: float, fallback_kcal_per_100g: float) -> dict` returning `food`, `grams`, `kcal_low`, `kcal_high`, `kcal_per_100g`, `protein_g`, `carbs_g`, `fat_g`, `fdc_id`, `matched_name`, `confidence` (`"high"` or `"low"`), `source` (`"fooddata_central"` or `"model_estimate"`).

- [ ] **Step 1: Write failing tests** using `httpx.MockTransport`:
  - `test_fdc_match_gives_tight_range`: search returns a food with Energy (nutrient number `"208"`) 180 kcal/100 g → `lookup("chicken biryani", 300, 200)` gives `kcal_low == 460`, `kcal_high == 620` (±15 %, nearest 10), `source == "fooddata_central"`, `confidence == "high"`.
  - `test_no_match_uses_model_estimate`: empty `foods` → uses 200 kcal/100 g → 300 g gives `kcal_low == 420`, `kcal_high == 780` (±30 %), `confidence == "low"`.
  - `test_rate_limit_falls_back`: HTTP 429 → same as no match, no exception.
  - `test_cache_hit_skips_http`: second lookup for the same food makes no request.
- [ ] **Step 2: Run** `uv run pytest tests/test_nutrition.py -v` → FAIL.
- [ ] **Step 3: Implement.** `GET https://api.nal.usda.gov/fdc/v1/foods/search` with `query`, `pageSize=5`, `dataType=["Survey (FNDDS)","SR Legacy","Foundation"]`, `api_key`. Take the first food that has nutrient `208` (kcal); macros from `203` protein, `205` carbs, `204` fat. Cache key is the lower-cased food name. Range maths in one helper: `kcal = per100 * grams / 100`; spread 0.15 when matched, 0.30 for fallback; round each bound to the nearest 10. Timeout 4 s.
- [ ] **Step 4: Run the tests** → PASS.
- [ ] **Step 5: Commit** `feat: FoodData Central lookup with fallback`.

### Task 3: Agent tools and agent

**Files:**
- Create: `forkcast/tools.py`, `forkcast/agent.py`
- Test: `tests/test_tools.py`, `tests/test_agent.py`

**Interfaces:**
- Consumes: `Store`, `NutritionClient`, `Clock`.
- Produces:
  - `MealItem(BaseModel)`: `food: str`, `grams: float`, `kcal_low: int`, `kcal_high: int`, `fdc_id: int | None = None`.
  - `make_tools(store, nutrition, clock) -> list[Callable]`, returning three async functions whose names and docstrings become the declarations:
    - `lookup_nutrition(food: str, grams: float, fallback_kcal_per_100g: float) -> dict`
    - `log_meal(items: list[MealItem], label: str, source: str = "live") -> dict` → `{"meal_id": int, "duplicate": bool, "kcal_low": int, "kcal_high": int}`. Accepts items as dicts or models. Duplicate window 2 minutes.
    - `get_today_summary() -> dict`
  - `build_agent(tools: list, settings: Settings, store: Store, clock: Clock) -> google.adk.agents.Agent`, with `name="forkcast"`, model `Gemini(model=settings.live_model, base_url="https://generativelanguage.googleapis.com/v1beta")`, and an instruction function that appends today's summary from `store.today_summary(clock.now().date())`.
  - `INSTRUCTION` (str) in `agent.py`.

- [ ] **Step 1: Write failing tests**
  - `test_log_meal_saves_and_returns_totals` (FakeClock, in-memory store).
  - `test_log_meal_twice_is_a_duplicate` (Review Focus 3): second identical call 30 s later → `duplicate is True`, same `meal_id`, still one meal stored.
  - `test_log_meal_accepts_plain_dicts`.
  - `test_tool_declarations`: wrap each with `FunctionTool` → declaration names are exactly `lookup_nutrition`, `log_meal`, `get_today_summary`.
  - `test_instruction_includes_today`: after logging lunch, the agent's instruction text contains `"lunch"`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** The instruction must say:
  - You are Forkcast, a friendly food companion, not a medical service.
  - When food appears on camera, speak up without being asked: name each food, estimate grams, call `lookup_nutrition` for each, then say one short sentence with the calorie range.
  - Never state a calorie number that did not come from `lookup_nutrition`.
  - If unsure what a food is, ask one short question instead of guessing.
  - Ask "Want me to log it?" and call `log_meal` only after the user says yes.
  - Keep replies under 2 sentences; no diagnosis, no medical claims, no shaming words (bad food, cheat, guilty).
  - If the plate hasn't changed, stay quiet.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: Forkcast agent and tools`.

### Task 4: Live session bridge and server

**Files:**
- Create: `forkcast/live.py`, `forkcast/server.py`, `forkcast/__main__.py`
- Test: `tests/test_live.py`, `tests/test_server.py`

**Interfaces:**
- Consumes: `build_agent`, `make_tools`, `Store`, `NutritionClient`, `load_settings`, `SystemClock`.
- Produces:
  - Browser → server JSON messages: `{"type":"audio","data":<base64 PCM16 16 kHz>}`, `{"type":"image","data":<base64 JPEG>}`, `{"type":"text","text":str}`.
  - Server → browser JSON messages: `{"type":"audio","data":<base64 PCM16 24 kHz>}`, `{"type":"transcript","role":"user"|"agent","text":str,"final":bool}`, `{"type":"tool","name":str,"response":dict}`, `{"type":"turn_complete"}`, `{"type":"interrupted"}`, `{"type":"error","message":str}`.
  - `live.py`: `to_live_request(msg: dict) -> tuple[str, Blob | Content]` (`"realtime"` for audio/image, `"content"` for text; raises `ValueError` on unknown type); `event_to_messages(event: Event) -> list[dict]`; `async run_bridge(ws_receive: Callable[[], Awaitable[dict]], ws_send: Callable[[dict], Awaitable[None]], runner: Runner, user_id: str, session_id: str, run_config: RunConfig) -> None` that runs the upstream and downstream pumps, and on either finishing or raising, closes the queue and cancels the other.
  - `make_run_config() -> RunConfig`: `streaming_mode=StreamingMode.BIDI`, `response_modalities=["AUDIO"]`, input and output audio transcription on, proactivity as in Global Constraints, `session_resumption=types.SessionResumptionConfig()`.
  - `create_app(settings: Settings, clock: Clock | None = None, store: Store | None = None) -> FastAPI`: `GET /` serves `forkcast/web/index.html` and `/static` the rest; `GET /api/today` returns `store.today_summary(clock.now().date())` plus `meals_on`; `WS /ws/live`.

- [ ] **Step 1: Write failing tests**
  - `test_audio_message_becomes_pcm_blob`: mime `audio/pcm;rate=16000`, bytes decoded.
  - `test_image_message_becomes_jpeg_blob`.
  - `test_unknown_message_type_raises`.
  - `test_event_with_audio_and_transcript`: a constructed ADK `Event` with an inline `audio/pcm` part and `output_transcription` → one `audio` message and one `transcript` message with `role="agent"`.
  - `test_event_with_function_response`: `log_meal` response → `{"type":"tool","name":"log_meal",...}`.
  - `test_bridge_cleans_up_on_disconnect` (Review Focus 4): fake `ws_receive` raises `WebSocketDisconnect` at once; a stub runner whose `run_live` yields forever → `run_bridge` returns within 1 s and the queue is closed.
  - `test_today_endpoint` (TestClient, FakeClock, in-memory store with one meal).
  - `test_index_served`.
  - `test_live_without_key_reports_error` (Review Focus 1): settings with `gemini_api_key=None` → first WS message is `type == "error"` and mentions `GEMINI_API_KEY`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** One `InMemorySessionService` and one `Runner(app_name="forkcast", ...)` per app; one ADK session per WebSocket. Put `GEMINI_API_KEY` into `os.environ` at startup for the genai client. Log each event type at debug level; never log image bytes.
- [ ] **Step 4: Run** `uv run pytest -v` → all PASS.
- [ ] **Step 5: Commit** `feat: live WebSocket bridge and API`.

### Task 5: Web app

**Files:**
- Create: `forkcast/web/index.html`, `forkcast/web/app.js`, `forkcast/web/style.css`, `forkcast/web/recorder-worklet.js`, `forkcast/web/player-worklet.js`

**Interfaces:**
- Consumes: the WebSocket messages and `/api/today` from Task 4.

- [ ] **Step 1: Build the page.** Layout: camera preview (large), a Start/Stop button, a live transcript list (user and agent lines), and a Today panel (meals with calorie ranges and a day total). It must work at phone width.
- [ ] **Step 2: Capture.** Start asks for camera (`facingMode: "environment"`) and mic. Every 1000 ms, draw the video to a canvas, scaled so the long side is 768 px, and send a JPEG at quality 0.7. The recorder worklet resamples mic input to 16 kHz Int16 and posts about 100 ms chunks; send each as an `audio` message.
- [ ] **Step 3: Playback.** The player worklet is a ring buffer at 24 kHz. On `interrupted`, clear the buffer.
- [ ] **Step 4: Events.** Show transcripts. On a `tool` message for `log_meal`, refresh the Today panel. On `error`, show it in a banner. If `getUserMedia` fails, name the permission that was denied (Review Focus 5).
- [ ] **Step 5: Manual check** with the server running and no key: page loads at `http://localhost:8000`, Start shows the camera, the error banner names `GEMINI_API_KEY`, and the Today panel renders.
- [ ] **Step 6: Commit** `feat: web app with camera, mic and Today panel`.

### Task 6: End-to-end run with Gemini 4 Live

**Files:**
- Modify: whatever the run exposes; `PROGRESS.md`

- [ ] **Step 1: With `GEMINI_API_KEY` in `.env`, run** `uv run python -m forkcast`, open `http://localhost:8000`, press Start.
- [ ] **Step 2: Hold a plate (or a photo of one on a phone screen) in front of the camera.** Expected: the agent speaks without being asked, names the food, says a calorie range; tool messages for `lookup_nutrition` appear in the server log.
- [ ] **Step 3: Say "yes".** Expected: a `log_meal` tool message, and the Today panel shows the meal.
- [ ] **Step 4: Fix what breaks.** Likely spots: API version or model ID errors on connect, audio sample-rate mismatch (chipmunk or slow voice), the frame rate being too high.
- [ ] **Step 5: Run `uv run pytest -v`** → all PASS. Update `PROGRESS.md` (Week 1 status, how to run). Commit `chore: week 1 end-to-end`.
