# Changelog

All notable changes to Forkcast are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Decisions behind the larger
changes are in [docs/adr/](docs/adr/README.md).

## [Unreleased]

The uplift: from a working Week 1 demo to the agent the blueprint describes, kept and
documented like an open-source project. It started from the contracts in
[docs/superpowers/plans/2026-12-04-uplift.md](docs/superpowers/plans/2026-12-04-uplift.md);
[docs/architecture.md](docs/architecture.md) describes what was built.

### Added

- Voice-first sessions: *Start talking* opens a mic-only session and Forkcast speaks first,
  with onboarding for a new user and a short check-in otherwise; a `ready` message once the
  session is live; after a dropped connection the web app reconnects up to 3 times with
  `"resume": true` in its `hello`, and Forkcast carries on without a new greeting
  ([ADR 0007](docs/adr/0007-voice-first-sessions-optional-camera.md)).
- A Camera button that turns video on and off during a session (`{"type":"camera"}` message),
  with a cue to the model each time.
- Re-estimates while the camera is on, and the `update_meal` tool to re-price a logged meal
  from the latest lookups.
- Users: `POST /api/users` issues a random user id (`u-` and 24 hex characters); every table
  and store method is per user; the web app remembers the users created on the device and
  lets a returning person pick their name
  ([ADR 0012](docs/adr/0012-server-issued-user-ids-and-no-secrets-in-urls.md)).
- Memory of eating habits: a profile (name, water goal, wake and sleep times, diet, allergies)
  and typed memories (`habit`, `preference`, `allergy`, `goal`, `fact`), learned in
  conversation with the `update_profile`, `remember` and `forget` tools and given to the agent
  in its instruction; the web app lists them with a delete button each
  ([ADR 0008](docs/adr/0008-per-user-memory-of-eating-habits.md)).
- Water logging: the `log_water` tool, a one-tap glass button and `POST /api/water`;
  `GET /api/today` reports `water_ml` and `water_goal_ml`.
- `GET /api/health`, `GET /api/profile`, `DELETE /api/memories/{id}` and `DELETE /api/data`.
- Proactive nudges (after-meal check-in, meal gap, water pace) decided by rules, limited by a
  governor (waking hours only, 6 a day, 3 water, 45 minutes apart, one per dedupe key, one per
  check), checked every 5 minutes by a scheduler that runs for the app's lifetime, and
  delivered through `GET /api/nudges` and `POST /api/nudges/{id}/reply` as cards in the web
  app, with a browser notification while the tab is hidden
  ([ADR 0009](docs/adr/0009-proactive-nudges-with-a-governor.md)).
- Guardrails in code, run by a per-session observer (`forkcast/observer.py`): the agent's
  final transcripts are checked for unsupported calorie numbers, shaming words and medical
  claims, and a slip gets a correction cue so Forkcast corrects itself out loud; a turn that
  claims a save without a `remember` or `update_profile` call gets a cue to make it (at most 4
  such cues per session); red flags in what the user says or types get a cue that points to
  real help and pause that user's nudges for 24 hours. Every cue starts with `[app]`, so the
  model follows it without reading it out
  ([ADR 0010](docs/adr/0010-guardrails-in-code.md)).
- Session telemetry: duration, time to first audio, tool counts and latency, lookup sources,
  guardrail hits per kind, the number of red flags (never their kind) and the mic summary,
  logged once per session as a `session summary` line without words or ids; `FORKCAST_LOG_FORMAT=json` for one JSON object per log line,
  uvicorn's included.
- Evals: `python -m evals.run` with an offline `matching` suite (35 cases, run in CI through
  pytest, baseline 71.4 %), live `policy` (14 scripted conversations, rule checks and an LLM
  judge) and `recognition` (12 plate specs) suites, `--model` for a model swap, reports and a
  baseline gate; `evals/make_plates.py` to generate the synthetic plate photos (none generated
  yet: the free-tier key has no image-model quota); `make eval-offline`, `make eval` and
  `make eval-plates` ([ADR 0011](docs/adr/0011-evals.md)).
- A live end-to-end smoke test in real Chrome with fake media devices (`e2e/live_smoke.mjs`,
  `make e2e`), which also takes the README screenshots (`make screenshots`, `docs/images/`).
- Documentation: architecture overview with diagrams (`docs/architecture.md`), architecture
  decision records (`docs/adr/`), `CONTRIBUTING.md`, `SECURITY.md`, this changelog, pull
  request and issue templates, and `CLAUDE.md` and `AGENTS.md` for coding agents.
- Developer tooling: ruff lint and format, coverage, a GitHub Actions workflow (lint, tests
  with an 85 % coverage gate, browser helper tests), a Makefile and an editorconfig.

### Changed

- The server builds a fresh tool set, agent and runner per live session, bound to the
  session's user; lookups expire after 30 minutes. The ADK session is deleted and the socket
  closed when the session ends.
- The agent's instruction adds onboarding, habit learning, camera behaviour, re-estimating,
  naming foods the way FoodData Central does ("white rice, cooked", "white bread, toasted"),
  saving before saying something was noted, and pricing food as soon as the user mentions it.
  ADK 2.16 builds it once, when the live connection opens.
- A user is "new" (and gets onboarding) while nothing has been learned about them: no
  memories, diet or allergies, whatever their name.
- Opening a Week 1 database migrates it in place; its rows belong to the user `demo-user`.
- `PROGRESS.md` became `docs/devlog.md`, rewritten as an engineering log.

### Fixed

- `log_meal` with no items is now an error instead of an empty meal.
- `lookup_nutrition` rejects grams outside 1 to 2000 and fallback kcal per 100 g outside
  0 to 900, and prices nothing in that case.
- The server closes the socket when a live session ends, and removes the session from ADK's
  session service.
- A failing live model (bad key, used-up quota, unknown model) no longer causes an endless
  reconnect loop: the server closes with 1011, which the web app never retries, and the retry
  counter resets only when the model is heard again.
- The meal-gap nudge's button ("Tell Forkcast") starts a voice session or focuses the text box.
- Nudges older than 3 hours are no longer shown or answerable.
- The first user of an upgraded Week 1 install inherits its log instead of leaving it
  unreachable; until then the legacy user is not nudged.
- Ids beyond SQLite's integer range are a 422 or a tool error, not a crash.
- Typed messages are checked for red flags too; guardrail cues are marked `[app]` and capped at
  4 per session.
- From policy evals v1 to v3: greetings and the price-and-offer reply fit the two-sentence rule,
  described food is priced even during onboarding, calorie questions start with "Let me check",
  and banned words are not used even to deny them.

### Security

- User ids are issued by the server and never derived from the name; only issued ids of
  existing users are accepted (REST 400 or 404, WebSocket close 1008), and a `hello` never
  creates a user. Logs, ADK sessions and telemetry show only a fingerprint of the id.
- No secrets in URLs: REST calls send `X-Forkcast-User` and `X-Forkcast-Token` headers; the
  WebSocket is plain `/ws/live` and its first message is the `hello` with the user id, the
  token and the resume flag; the access log redacts `token`, `user`, `key` and `api_key` query
  values ([ADR 0012](docs/adr/0012-server-issued-user-ids-and-no-secrets-in-urls.md)).
- Optional access token (`FORKCAST_ACCESS_TOKEN`), compared in constant time, for every API
  call except `/api/health` and for every live session; `python -m forkcast` refuses a
  non-loopback bind without one. The web app moves `?token=` from the address bar into local
  storage.
- Calls under `/api/` that change something are refused (HTTP 403) when they come from another
  origin; WebSocket messages over 1 MB close the socket (1009).
- The browser receives a generic error message instead of the raw exception text.
- Per-user deletion of one memory or of all of a user's data. Deleting closes the user's open
  live sessions and every later write for that user is refused; `PRAGMA secure_delete` is on,
  so deleted rows do not linger in the database file.
- Red flags are logged and summarised as a count only, never their kind.
- Food names stay out of the log at the default INFO level; FoodData Central matches and misses
  are logged at DEBUG only, and failures without the food.
- Guardrail patterns run in linear time and check the whole transcript, so a long or hostile
  transcript can neither stall them nor hide a red flag.

## [0.1.0] - 2026-12-04

Week 1: stand it up. Point a camera at a plate; Gemini 4 Live names the food unprompted,
speaks a calorie range grounded in FoodData Central, and logs the meal on "yes".

### Added

- Blueprint and a 20-slide deck (`docs/forkcast-blueprint.md`, `docs/Forkcast-Blueprint.pptx`).
- `Clock` with `SystemClock` and `FakeClock`; settings from the environment; a SQLite store
  with every table from the blueprint plus a nutrition cache.
- FoodData Central lookup with ±15 % ranges for matches and a ±30 % fallback to the model's
  own estimate, rounded to the nearest 10, with a cache.
- The live agent on `gemini-4-live` (v1beta) with proactive audio and video, and the tools
  `lookup_nutrition`, `log_meal` and `get_today_summary`; today's meals in its instruction.
- The WebSocket bridge between the browser and ADK's live session, and `GET /api/today`.
- The web app: camera frames at most once a second, 16 kHz mic and 24 kHz playback through
  AudioWorklets, live captions, tool activity, a typed-message box, and a Today panel.
- Mic diagnostics: the mic's name, a level meter and a silent-mic warning on the page; a
  per-session mic summary and transcript lengths in the server log.

### Fixed

- Final transcripts replace the partial ones instead of repeating them.
- Logged calories are recomputed from the lookups, never taken from the model; a food that was
  never looked up is refused.
- Camera frames reach the model: `forkcast/adk_compat.py` runs `gemini-4-live` on ADK's newer
  live protocol, and `google-adk` is pinned to 2.16.0
  ([ADR 0002](docs/adr/0002-adk-compat-shim-and-adk-pin.md)).
- Tools are BLOCKING, so the model announces a lookup once, after it returns
  ([ADR 0004](docs/adr/0004-blocking-tools-and-one-plate-lookup.md)).
- The whole plate is priced in one lookup, with the foods looked up concurrently, so Forkcast
  answers once per plate.
- FoodData Central gets a 2.5 s timeout and is skipped for 5 minutes after a failure.
- FoodData Central results must be the same food as the query: 25 results, first word and all
  query words must match, fewest extra words wins
  ([ADR 0005](docs/adr/0005-fooddata-central-matching-rule.md)).
- Meal and items are inserted in one transaction; meals carry a confidence, shown as an
  "estimate" tag on the Today panel.
- A stopped session's socket can no longer affect the next session.

### Security

- The FoodData Central key moved from the URL to the `X-Api-Key` header and out of logs.
- Untrusted `Host` headers are rejected, and the WebSocket accepts only the exact origin
  (host and port) that served the page.
- The configured Gemini key is passed to the client explicitly, so a stray `GOOGLE_API_KEY`
  cannot override it.
- Transcript text stays out of the log unless `FORKCAST_LOG_TRANSCRIPTS=1`.

[Unreleased]: docs/superpowers/plans/2026-12-04-uplift.md
[0.1.0]: docs/devlog.md#2026-12-04
