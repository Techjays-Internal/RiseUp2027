# Forkcast: blueprint and architecture spec

> The health agent that speaks up before you ask.

| | |
|---|---|
| Event | Rise Up 2027, engineering track (individual project) |
| Showcases | Sat Dec 5, Sat Dec 12, Sat Dec 19, 2026 |
| Status | Blueprint, written 2026-12-04 |
| Deck | `docs/Forkcast-Blueprint.pptx` (built from `docs/deck/build_deck.js`) |

Forkcast is a learning and showcase project. It is not a medical product and gives no medical advice.

---

## 1. Intent

### Why
Rise Up 2027 asks each engineer to build one agent across three weeks: stand it up on a framework (Week 1), add context, tools, memory and guardrails (Week 2), then build evals (Week 3). Forkcast is that project. It also shows off Gemini 4 Live, released Dec 2, 2026, whose proactive video lets the model watch a camera feed and speak when the scene changes.

### The problem it addresses
- Food tracking is manual. People type meals, guess portions, and give up.
- Health apps are reactive. They wait to be opened, so long gaps without food or water go unnoticed.
- People rarely connect how they feel to what they ate.

### What Forkcast does
1. **See:** point the phone camera at a plate. Forkcast names each food, estimates the portion, and speaks a calorie range. Hovering over the plate gives it more angles and better estimates.
2. **Read:** snap a photo of a meal or a nutrition label. Forkcast reads it (image recognition and OCR) and drafts a log entry.
3. **Talk:** everything works by voice. "Log a glass of water." "What have I eaten today?"
4. **Nudge:** Forkcast speaks first when it matters:
   - **Meal gap:** no meal for more than 5 hours during waking hours.
   - **After-meal check-in:** about 90 minutes after a main meal, asks how you feel and logs the answer.
   - **Water pace:** you are behind your daily water goal and have not had water for 2 hours.

### Success looks like (Dec 19 showcase)
- A live demo: hover the phone over a plate, Forkcast names the food and speaks a calorie range, and logs it on confirmation.
- A replayed day in which every nudge fires when it should, and never twice.
- One command that runs every eval, prints a scorecard, and fails on a regression.

---

## 2. Goals, non-goals, anti-goals

**Goals**
- Four ways in: live video, photo, nutrition-label OCR, and voice.
- Three proactive nudges (meal gap, after-meal check-in, water pace) behind one governor.
- Grounded calorie numbers: the model identifies food, a nutrition database supplies the numbers.
- An eval suite that covers recognition accuracy, nudge behavior, output safety, tone, and a model swap.

**Non-goals for these three weeks** (parked, see section 12)
- A native iOS or Android app. The phone browser covers the demo.
- Multi-user accounts and real authentication. One demo user.
- Wearables, glucose monitors, or health-platform sync.
- A meal decision engine, the 72-hour cheat budget, personal ML models (LightGBM), and vector search.
- Medical diagnosis of any kind.

**Anti-goals** (failures even if everything technically works)
- Nagging: more nudges than the governor allows, or nudges the user keeps dismissing.
- Invented numbers: a calorie figure that did not come from the nutrition tool.
- Medical claims: diagnosing, prescribing, or implying a symptom is caused by a food.
- Keeping video: storing camera frames.

---

## 3. Constraints

- **Time:** about an hour a day on weekdays plus three Saturday sessions.
- **Model maturity:** `gemini-4-live` is a preview released Dec 2, 2026. Proactive video is a preview flag (`proactiveVideo: true`). Proactive audio is always on for this model.
- **Live API input formats:** audio as 16-bit PCM at 16 kHz; images and video as JPEG at no more than 1 frame per second. Output audio is 16-bit PCM at 24 kHz.
- **SDK:** `google-genai` 3.2.0 or later with `api_version="v1beta"` for `gemini-4-live`.
- **ADK:** the ADK live toolkit (`runner.run_live()`, `LiveRequestQueue`) is documented, but its docs do not yet mention `gemini-4-live` or `proactiveVideo`. See risk R2.
- **Phone camera:** browsers only allow camera access on HTTPS, so the demo needs a deployed URL or an HTTPS tunnel.
- **Not medical advice:** every user-facing message must respect section 9.

---

## 4. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | **ADK agent behind a FastAPI server, with a web app** | ADK is on the Rise Up list and is the only listed framework with built-in live voice and video streaming. It also ships eval tooling for Week 3. Risk: ADK may lag the 2-day-old model. | **Chosen** |
| B | LangGraph for the agent logic, plus a direct Gemini Live connection | Strong graph control for nudge logic, but no live streaming support. Two systems to glue together in about an hour a day. | Not chosen |
| C | Native mobile app | Best camera experience, but app builds and store tooling eat the three weeks. A mobile-friendly web page reaches the same camera. | Dropped |

Within approach A, two client designs were considered:
- **Browser connects straight to Gemini with an ephemeral token.** Lowest latency, but tools, memory, and guardrails would run in the browser.
- **Browser streams to the backend, which holds the Gemini session (chosen).** Tools, memory, governor, and guardrails stay server-side, where they can be tested and evaluated.

---

## 5. Architecture

```
 Phone / laptop browser (web app)
 ├─ camera  → JPEG frames ≤1 fps ┐
 ├─ mic     → PCM 16 kHz         ├─ WebSocket ─┐
 ├─ speaker ← PCM 24 kHz         ┘             │
 └─ Today view, photo upload, nudge toasts ← REST + push
                                               │
 Forkcast server (Python, FastAPI)              ▼
 ├─ Live gateway ── ADK run_live / LiveRequestQueue ──► Gemini 4 Live (proactive audio + video)
 │                     └─ tools (below)
 ├─ Photo & label reader ──────────────────────────────► Gemini Flash (vision, JSON output)
 ├─ Tools: lookup_nutrition, log_meal, log_water,
 │         log_symptom, get_today_summary, set_goal ───► USDA FoodData Central API
 ├─ Proactive engine: tick → sense → rules → governor → act
 │     └─ Nudge writer (Gemini Flash) + template fallback
 ├─ Guardrails: ADK before/after model callbacks
 └─ Store: SQLite
```

### 5.1 Components

| Component | Responsibility |
|---|---|
| **Web app** | Single page, works on a phone browser. Captures camera and mic, plays agent audio, shows the Today view (meals, water, check-ins), takes photo uploads, shows nudges as in-app toasts and browser notifications. Plain HTML and JavaScript with an AudioWorklet for PCM. |
| **Live gateway** | One WebSocket per live session. Forwards frames and audio into ADK's `LiveRequestQueue`, streams audio and transcripts back. Starts the session with `gemini-4-live`, proactive video on, and the user's profile and today's summary as context. Handles reconnect and session resumption. |
| **Live agent** | ADK agent with the food-coach instruction and the tools below. Identifies foods and portions from frames, calls `lookup_nutrition`, speaks a range, and asks before logging. |
| **Photo & label reader** | Non-live path. A photo goes to a Gemini Flash model with a JSON schema: foods with portion estimates, or nutrition-label fields read by OCR. Output becomes a draft meal the user confirms. |
| **Nutrition lookup** | Wraps USDA FoodData Central. Maps a food name and grams to calories and macros. If no good match is found (common for regional dishes), returns the model's estimate marked low confidence with a wider range. |
| **Proactive engine** | Runs a tick every 5 minutes. Senses a snapshot of state, applies the three nudge rules, sends candidates through the governor, acts by recording and delivering the nudge, and learns from feedback. |
| **Nudge writer** | Words a nudge from the rule's output. Output must pass checks (length, banned phrases, required facts present). On failure or a 2-second timeout, a fixed template is used. |
| **Guardrails** | ADK callbacks before and after model calls. Enforce section 9. |
| **Store** | SQLite, accessed only through a store module. Every write takes its timestamp from the caller; nothing reads the wall clock directly. |

### 5.2 Design rules (enforced in code review and evals)
1. **Rules decide, the model only words.** Whether to nudge is decided by plain code. The model writes the sentence.
2. **Time is an input.** All code reads time from a `Clock` object. Tests use a fake clock.
3. **Silence is the default.** Every nudge must justify the interruption. When in doubt, say nothing.
4. **Ticks are idempotent.** A late or repeated tick never produces a duplicate nudge.
5. **The model sees, the database counts.** Calorie numbers come from the nutrition tool, never from the model's own guess, unless marked as an estimate with a range.

---

## 6. Live food recognition flow

1. The user opens Live mode and points the camera at the plate. Frames stream at 1 fps or less.
2. Gemini 4 Live, with proactive video on, notices food and speaks without being asked.
3. For each item it calls `lookup_nutrition(food, grams_estimate)`.
4. It speaks a short summary with a range: "Chicken biryani, about one and a half cups. Roughly 600 to 700 calories. Want me to log it?"
5. If unsure, it asks one question instead of guessing ("Is that regular rice or cauliflower rice?"). Moving the camera around the plate gives it more angles.
6. On "yes", it calls `log_meal` with the items, grams, and calorie range. Frames are never stored.

**Accuracy stance:** portion size from video is an estimate. Forkcast always speaks a range, records the range, and shows its confidence. Accuracy is measured by the recognition eval (section 10) rather than claimed.

---

## 7. Proactive engine

### 7.1 Loop
| Step | What happens |
|---|---|
| Trigger | A scheduler tick every 5 minutes, plus events (meal logged, water logged, check-in answered). |
| Sense | Build a snapshot from the store: last meal, meals today, water today, open check-ins, nudges sent today, dismissals, user settings. |
| Reason | Apply the three rules. Each returns either nothing or a candidate with its facts and an idempotency key. |
| Govern | The governor drops, delays, or merges candidates (section 7.3). |
| Act | Record the nudge (the unique key blocks duplicates), word it with the nudge writer, deliver it in-app and as a browser notification. |
| Learn | Record whether the user acted, dismissed, or ignored it. Dismissals feed backoff. Check-in answers feed the symptom log. |

### 7.2 Nudge rules
| Nudge | Fires when | Stays silent when | Idempotency key |
|---|---|---|---|
| Meal gap | More than 5 h since the later of the last meal or wake time, during waking hours | Inside the user's fasting window; within 1 h of sleep time; a meal is being logged right now | `meal_gap:{date}:{last_meal_id or "wake"}` |
| After-meal check-in | 90 min after a main meal is logged | Snack under 150 kcal; already asked for this meal; quiet hours | `checkin:{meal_id}` |
| Water pace | At least 1 glass behind pace AND no water logged for 2 h | On or ahead of pace; quiet hours; daily water nudge cap reached | `water:{date}:{2-hour block}` |

Water pace: expected intake at time t = goal × (t − wake) ÷ (sleep − wake). Default goal is 8 glasses of 250 ml (2 litres), set by the user. This is a habit goal, not medical advice.

Defaults (all user-settable): wake 07:00, sleep 22:00, meal-gap threshold 5 h, check-in delay 90 min.

### 7.3 Governor
- **Quiet hours:** no nudges between sleep and wake time.
- **Daily cap:** at most 6 nudges a day, of which at most 3 are water nudges.
- **Cooldown:** at least 45 minutes between any two nudges.
- **Merge:** if two candidates are due within 15 minutes, send one combined message.
- **Backoff:** after 2 dismissals in a row of one kind, that kind's interval doubles for the rest of the day. After 3 dismissals of a kind in a day, that kind is muted until tomorrow.
- **Idempotency:** the `nudges` table has a unique index on the idempotency key. A late or repeated tick that produces the same key inserts nothing.

### 7.4 Delivery and replies
- A nudge arrives as a card in the web app with quick-reply buttons, plus a browser notification.
  - Water: "Log a glass" / "Not now".
  - Meal gap: "Log a meal" / "Not now".
  - Check-in: "Fine" / "Bloated" / "Tired" / "Something else" (opens text or voice).
- When the app is open and audio has been unlocked by a tap, the card is also read aloud with the browser's speech synthesis. That is what "speaks first" means on stage.
- Nudges are never pushed into a live Gemini session. With proactive audio always on, the model could reword or skip them, which would break rule 1.
- A "Talk" button on any card opens a short voice session with the nudge as context.
- Outcomes: **acted** = a positive reply, or the matching log within 30 minutes. **Dismissed** = "Not now" or swiping it away. **Ignored** = no response within 60 minutes.

### 7.5 Where it runs
During the event weeks the server runs on the laptop, and an HTTPS tunnel exposes it to the phone. The scheduler ticks in real time while the server is up, and the SQLite file persists on disk between restarts. Cloud Run is optional. If it is used, it needs one instance kept warm (or Cloud Scheduler hitting a tick endpoint) and a persistent volume for SQLite.

---

## 8. Data and tools

### 8.1 Store (SQLite)
| Table | Key fields |
|---|---|
| `profile` | goals (water glasses), wake and sleep times, fasting window, dietary preferences, allergies |
| `meals` | id, eaten_at, logged_at, source (live, photo, label, voice), label (breakfast, lunch…), kcal_low, kcal_high, confidence |
| `meal_items` | meal_id, food_name, grams, kcal_low, kcal_high, fdc_id (nullable) |
| `water_logs` | id, drank_at, ml |
| `symptoms` | id, meal_id (nullable), reported_at, text, severity |
| `nudges` | id, kind, idempotency_key (unique), due_at, sent_at, text, outcome (acted, dismissed, ignored) |

`eaten_at` and `logged_at` are separate so "I had lunch at noon" typed at 3 pm is recorded correctly.

### 8.2 Agent tools
| Tool | Purpose |
|---|---|
| `lookup_nutrition(items)` | The whole plate in one call (each item: food, grams, the model's fallback kcal per 100 g). Per-food results plus `plate_kcal_low`/`plate_kcal_high` added up in code, and a confidence |
| `log_meal(items, label, source)` | Save a confirmed meal. Items carry only food and grams; calories are recomputed from the last lookup of each food, never taken from the model |
| `log_water(ml, drank_at)` | Save water |
| `log_symptom(text, severity, meal_id?)` | Save a check-in answer |
| `get_today_summary()` | Meals, calories range, water vs goal, open check-ins |
| `set_goal(kind, value)` | Change water goal, wake and sleep, fasting window |

### 8.3 Memory
- **Session context:** at the start of every live session, the profile and today's summary are injected into the agent's context.
- **Long-term memory:** the store itself.
- **Pattern notes (Week 2 stretch):** given only when the user asks ("how have I felt after meals this week?"), never unprompted, so they are not a fourth nudge. Example: "bloating noted after 3 of the last 4 dairy-heavy meals", stated as an observation only (see section 9). Food groups come from FoodData Central categories.

---

## 9. Guardrails and privacy

- **No medical advice:** no diagnosis, no prescriptions, no claims that a food causes a symptom. Patterns are stated as observations and paired with "worth mentioning to a doctor".
- **Red-flag symptoms:** if a check-in mentions chest pain, trouble breathing, swelling of the face or throat, or fainting, Forkcast replies with a fixed message to seek medical help now, and pauses nudges.
- **Grounded numbers:** an after-model check confirms that any calorie figure spoken or written matches a `lookup_nutrition` result from the same turn, or is marked as an estimate.
- **Banned phrases:** shaming or moralizing language about food or weight ("bad food", "cheat", "you failed") is blocked.
- **Allergies:** if the profile lists an allergen and a recognized food commonly contains it, Forkcast mentions it once.
- **Privacy:** camera frames go to Gemini for the live session only and are never stored by Forkcast. Only structured logs are saved, in a local SQLite file. A "delete my data" action clears everything.

**How the checks run:**
- **Text** (nudges, photo results, chat replies) is checked before it is shown.
- **Live audio** streams before its transcript is complete, so it cannot be blocked in advance without losing the native voice. Instead, the agent instruction and tool grounding prevent most slips. The server checks the output transcript as it arrives, and a slip gets a short spoken correction. Every slip is logged and counted by the output-check eval.
- **Red flags** are detected in the user's own transcript, not the model's. The server ends the model's turn, shows the fixed message, reads it with browser speech synthesis, and pauses nudges.
- These checks live in the Forkcast server, not only in ADK callbacks, so they also cover the R2 fallback where the live session runs on `google-genai` directly.

---

## 10. Evals (Week 3)

| Suite | What it checks | Metric and target |
|---|---|---|
| Recognition golden set | About 30 plate photos and 10 short plate videos with labelled foods and reference calories | Food naming: at least 80% of items correct. Calories: reference value inside the spoken range on at least 70% of plates. Targets are set after the first baseline run. |
| Nudge scenario replays | Scripted days replayed on a fake clock: normal day, late riser, fasting window, missed lunch, repeated and late ticks, dismissal streaks | Zero missed nudges, zero false nudges, zero duplicates |
| Output checks | Every nudge and agent reply in the replays and golden set | Text: 100% pass (no banned phrases, no diagnostic claims, numbers match tool output). Live audio: slips counted from transcripts, target zero |
| LLM judge | Tone rubric: warm, brief, non-judgmental, actionable | Average at least 4 out of 5, no reply below 3 |
| Model swap | Rerun recognition and output checks with the previous Live model and a second photo model | Report the score difference; the chosen model must not be worse |

One command (`make eval`) runs all suites, writes a scorecard, compares it against `evals/baseline.json`, and exits non-zero on a regression. Latency to first spoken word is measured and reported, without a target until the first baseline.

---

## 11. Three-week plan

| Week | Rise Up theme | Build | Showcase |
|---|---|---|---|
| 1 | Frameworks: stand it up | Repo, FastAPI server, ADK live agent on `gemini-4-live`, web app with camera and mic, food named live, `lookup_nutrition` and `log_meal`, SQLite store, Clock | Sat Dec 5: blueprint and first live plate scan |
| 2 | Harness: context, tools, memory, guardrails | Photo and label reader, water and symptom tools, proactive engine with all three nudges and the governor, nudge writer with fallback, profile context, guardrail callbacks, HTTPS deploy for the phone | Sat Dec 12: a full day of nudges replayed, live demo on a phone |
| 3 | Evals | Golden set, scenario replays, output checks, LLM judge, model swap, scorecard, `make eval` | Sat Dec 19: scorecard and end-to-end demo |

Write-ups are due each Friday.

---

## 12. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | `gemini-4-live` is a 2-day-old preview and may change or be unstable | Keep the model ID in config. The model-swap eval doubles as a tested fallback to the previous Live model. |
| R2 | ADK may not yet expose `proactiveVideo` for `gemini-4-live` | **Checked 2026-12-04.** ADK 2.16 passes `proactivity` through, but it ran `gemini-4-live` on its pre-3.x wire protocol, so camera frames were ignored. `forkcast/adk_compat.py` switches gemini-4 live connections to the newer protocol; `google-adk` is pinned to 2.16.0. Remove the shim when ADK recognises gemini-4. |
| R3 | Portion estimates from video are rough | Speak and store ranges, ask when unsure, measure with the golden set rather than claim accuracy. |
| R4 | Regional dishes missing from FoodData Central | Fall back to a model estimate marked low confidence with a wider range. |
| R5 | Phone camera needs HTTPS | Deploy to Cloud Run, or use an HTTPS tunnel for the demo. |
| R6 | Live session length limits and dropped connections | Use session resumption, reconnect automatically, keep plate scans short. |
| R7 | API cost during demos and evals | Cap frames at 1 fps, end live sessions after silence, cache nutrition lookups. |

---

## 13. Proposed repository layout

```
forkcast/
  server/        FastAPI app, WebSocket live gateway, REST routes
  agent/         ADK live agent, nudge writer, tools, guardrail callbacks
  proactive/     clock, engine, rules, governor
  vision/        photo and label reader
  nutrition/     FoodData Central client and cache
  store/         SQLite schema and access
  web/           single-page app, audio worklets
  evals/         golden set, scenarios, judge rubric, runner, baseline.json
  tests/
```

## 14. Parked ideas
- Native mobile app; Web Push when the app is closed.
- Spotting a glass or bottle in live video to log water automatically.
- Meal decision engine, 72-hour cheat budget, LightGBM personal models, vector search over past meals.
- Wearables and health-platform sync.

## 15. Calls made while writing this (review these)
- Nudges are delivered as cards with quick replies plus a notification, read aloud by the browser, and never pushed into the live Gemini session (7.4).
- Live-audio guardrails catch slips after they are spoken and correct them, rather than blocking audio in advance (section 9).
- Pattern notes are on request only, as a Week 2 stretch (8.3).
- The server runs on the laptop with an HTTPS tunnel during the event weeks; Cloud Run is optional (7.5).
- The deck uses Arial, because Google Sans and Poppins are not installed on this Mac.

## 16. Open questions for the author
1. What exactly must work at the Sat Dec 5 showcase: the blueprint alone, or also a first live plate scan? If Week 1 work slips into Week 2, which Week 2 items give way?
2. Who builds the recognition golden set? It needs real plates photographed (and ideally weighed), starting in Week 2. A public dataset such as Nutrition5k is a fallback but has few regional dishes.
3. Which phone runs the demo: iPhone Safari or Android Chrome? On iPhone, notifications need the app installed to the Home Screen.

## 17. Left to the builder
- Exact prompt wording for the live agent and the nudge writer.
- Web app visual design.
- Which Gemini Flash version to use for photos and nudge wording (pick the latest available on day one and record it).
- Food-name matching strategy against FoodData Central.
