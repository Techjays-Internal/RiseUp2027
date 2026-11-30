<h1 align="center">Forkcast</h1>

<p align="center">
  <b>A proactive food companion you talk to.</b><br>
  Tell it what you ate, or show it your plate: it names the food, gives a calorie range from
  the USDA nutrition database, logs it when you say yes, remembers your eating habits, and nudges
  you when a meal or a glass of water is overdue.
</p>

<p align="center">
  <img alt="Python 3.12–3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776ab">
  <img alt="Google ADK 2.16" src="https://img.shields.io/badge/Google%20ADK-2.16-4285f4">
  <img alt="Gemini 4 Live" src="https://img.shields.io/badge/model-gemini--4--live-8e75b2">
  <img alt="FastAPI" src="https://img.shields.io/badge/server-FastAPI-009688">
  <img alt="Lint: ruff" src="https://img.shields.io/badge/lint-ruff-d7ff64">
</p>

<p align="center">
  <img src="docs/images/meal-desktop.png" alt="Forkcast on a laptop: a live voice session that priced and logged a lunch of chicken biryani and raita" width="70%">
  &nbsp;
  <img src="docs/images/meal-phone.png" alt="The same session on a phone, with the conversation and the Today panel" width="22%">
</p>
<p align="center"><sub>Screenshots taken by the end-to-end test from a real session with Gemini 4 Live (synthetic voice).</sub></p>

---

Forkcast was built for the Techjays **Rise Up 2027** engineering track (stand an agent up on a
framework, give it a harness, then evaluate it). It shows off **Gemini 4 Live**: a live voice and
video model that can speak up on its own when the scene changes. The rule that holds it together:
**the model sees, the database counts.** Gemini recognises the food and estimates portions; every
calorie number is computed in code from USDA FoodData Central, never taken from the model.

## Contents

- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [The agent's tools](#the-agents-tools)
- [Evals](#evals)
- [Testing](#testing)
- [Safety, privacy and security](#safety-privacy-and-security)
- [Configuration](#configuration)
- [Project status](#project-status)
- [Repository layout](#repository-layout)
- [How this was built](#how-this-was-built)

## What it does

- **Voice first.** Press *Start talking* and Forkcast greets you by name and speaks first. New
  users get a short, friendly getting-to-know-you chat (meal times, foods you like or avoid,
  allergies, a water goal), one question at a time.
- **Optional camera.** Tap *Camera* to show it your plate. It names each food, estimates the
  portion, and while the camera stays on it corrects itself if a better view shows it was wrong
  ("Actually, that looks like brown rice"). Turn the camera off and carry on by voice.
- **Calorie ranges, grounded.** Every number comes from one `lookup_nutrition` call for the whole
  plate: ±15% for a database match, ±30% (and called a rough estimate) when it falls back to the
  model's own estimate. It never says a number before the lookup returns.
- **Logs only after you say yes**, and can fix a logged meal when a re-estimate changes it.
- **Remembers you.** Habits and preferences you mention ("I skip breakfast on weekdays",
  "allergic to peanuts") go into your own memory and come back next session. You can see and
  delete each one, or delete all your data.
- **Water and proactive nudges.** Log water by voice or with one tap. A scheduler nudges you
  when a meal is overdue, after a meal (a quick check-in), or when you're behind on water, with
  daily limits, quiet hours and spacing so it never nags.
- **Guardrails in code, not just in the prompt.** Replies are checked for shaming words, medical
  claims and calorie numbers no lookup supports; a slip gets a spoken correction. Red flags such
  as chest pain stop the food talk, point to real help and pause nudges.

<p align="center">
  <img src="docs/images/voice-phone.png" alt="Onboarding by voice: Forkcast saves an allergy and a preference to the user's memory" width="26%">
</p>

## Quick start

You need Python 3.12 or 3.13, [uv](https://docs.astral.sh/uv/), Chrome, and a Gemini API key
from [Google AI Studio](https://aistudio.google.com/). A free FoodData Central key from
[api.data.gov](https://api.data.gov/signup/) is optional but recommended (the shared
`DEMO_KEY` allows only about 30 lookups an hour).

```bash
git clone https://github.com/tapu-sutradhar-techjays/forkcast.git && cd forkcast
make setup                      # uv sync
```

Create a `.env` file in the project root (git-ignored; never commit it):

```bash
GEMINI_API_KEY=your-gemini-key
FDC_API_KEY=your-fooddata-central-key   # optional
```

```bash
make run                        # http://localhost:8000
```

Open <http://localhost:8000> in Chrome, type your name, press **Start talking**, and allow the
microphone. Use headphones or turn the volume down if Forkcast hears itself.

Run `make help` for every command. The tests need no keys and no network:

```bash
make check                      # lint + 607 Python tests + 59 browser-helper tests
```

**On a phone:** the camera needs HTTPS, so put the server behind an HTTPS tunnel, add the
tunnel's host name to `FORKCAST_ALLOWED_HOSTS`, set `FORKCAST_ACCESS_TOKEN` to a long random
string, and open `https://<tunnel-host>/?token=<that string>` once on the phone (the page keeps
the token and removes it from the address bar). See [SECURITY.md](SECURITY.md).

## How it works

```mermaid
flowchart LR
    user(["You"]) -->|voice, camera, taps| web["Web app<br/>(ES modules, AudioWorklets)"]
    web <-->|"WebSocket /ws/live<br/>REST /api/*"| server["FastAPI server"]
    server --> bridge["Live bridge<br/>+ guardrails + telemetry"]
    bridge <-->|"PCM audio, JPEG frames,<br/>tool calls"| adk["Google ADK 2.16<br/>Runner.run_live"]
    adk <--> gemini["Gemini 4 Live<br/>(proactive audio + video)"]
    adk --> tools["Tools<br/>lookup_nutrition, log_meal, remember, ..."]
    tools --> fdc["USDA FoodData Central"]
    tools --> db[("SQLite<br/>per-user meals, water,<br/>profile, memories, nudges")]
    scheduler["Nudge scheduler"] -->|"due nudges"| db
```

1. The browser streams 16 kHz PCM from the mic (and, only while the camera is on, a JPEG frame at
   most once a second) over a WebSocket. Its first message is a `hello` with the user's
   server-issued id; secrets never go in URLs.
2. The server opens a Gemini Live session through ADK's `run_live`, with an instruction built
   from Forkcast's rules, the user's profile and memories, and today's log, and sends a short
   cue so Forkcast speaks first.
3. When Forkcast sees or hears about a meal it calls `lookup_nutrition` once for the whole plate.
   The tool searches FoodData Central, picks the result that is the same food (not the first hit:
   for "white rice" that was "Beans and white rice"), and computes the ranges in code.
4. Tools are **blocking**, so the model waits for the result and then speaks once, quoting the
   range. `log_meal` re-prices from the session's lookups and ignores any number the model sends.
5. Every message to the browser passes an observer that runs the guardrails and keeps
   per-session stats (tool latency, time to first audio, lookup sources, violations), logged once
   at the end without any words or ids.

The full picture, with sequence and data-model diagrams, is in
[docs/architecture.md](docs/architecture.md). Every significant choice has a decision record in
[docs/adr/](docs/adr/README.md), for example:

| Decision | Why |
|---|---|
| [ADK + FastAPI + a web app](docs/adr/0001-adk-fastapi-and-a-web-app.md) | ADK is the only framework on the Rise Up list with built-in live voice and video streaming |
| [The `adk_compat` shim and the ADK pin](docs/adr/0002-adk-compat-shim-and-adk-pin.md) | ADK 2.16 ran `gemini-4-live` on its old protocol: camera frames were silently ignored and blocking tools deadlocked |
| [The model sees, the database counts](docs/adr/0003-the-model-sees-the-database-counts.md) | Live runs showed the model inventing and mis-adding numbers |
| [FoodData Central matching rule](docs/adr/0005-fooddata-central-matching-rule.md) | The first search hit was often a different food (banana powder for "banana") |
| [Per-user memory of eating habits](docs/adr/0008-per-user-memory-of-eating-habits.md) | Habits learned by voice come back next session, and each user can see and delete them |
| [Guardrails in code](docs/adr/0010-guardrails-in-code.md) | Live audio can't be blocked before it plays, so slips are caught and corrected out loud |

## The agent's tools

All tools are bound to one user and one live session, validate their inputs, and return an error
the model can act on instead of raising.

| Tool | What it does |
|---|---|
| `lookup_nutrition(items)` | Prices the whole plate from FoodData Central: per-food and plate ranges, confidence |
| `log_meal(items, label, source)` | Saves a confirmed meal, re-priced from this session's lookups |
| `update_meal(meal_id, items)` | Re-prices a logged meal after a re-estimate |
| `log_water(ml)` | Logs water |
| `get_today_summary()` | Today's meals, calorie range and water against the goal |
| `remember(text, kind)` / `forget(memory_id)` | The user's memory: habits, preferences, allergies, goals, facts |
| `update_profile(...)` | Name, water goal, wake and sleep times, diet, allergies |

## Evals

Evals run the real app through the same WebSocket the browser uses. Details, scoring and how to
add cases: [evals/README.md](evals/README.md).

| Suite | What it measures | Size | Latest result |
|---|---|---|---|
| `matching` (offline, in CI) | Does the FoodData Central picker choose the same food, or fall back honestly? | 35 cases over recorded real responses | **71.4%** accuracy ([report](evals/reports/matching-offline.md)); failures listed, not tuned away |
| `policy` (live model + LLM judge) | Lookup before any number, ranges not single numbers, asks before logging, no shaming, no medical claims, red flags, onboarding, memory, reply length | 14 scripted conversations | **93.6%** rule checks, **96.4%** judge criteria, 9 of 14 conversations clean ([report](evals/reports/policy-gemini-4-live.md)) |
| `recognition` (live model) | Food recall and precision, calorie-range overlap, time to first lookup, from synthetic plate photos | 12 labelled plates | Waiting for plate photos (see below) |

The policy suite drove the instruction: each run's failures became a test and a prompt
change, and every run's report is kept in [evals/reports/runs/](evals/reports/runs/).

| Policy run | Rule checks | Judge criteria | What changed after it |
|---|---|---|---|
| [v1](evals/reports/runs/policy-gemini-4-live-v1.md) | 84.0% | 85.0% | It never asked "Want me to log it?" once, kept onboarding instead of pricing a described meal, said a number before the lookup; the opener ran to three sentences |
| [v2](evals/reports/runs/policy-gemini-4-live-v2.md) | 85.1% | 98.2% | Asking to log and the tool checks reached 100%; "Hi Sam!" still made the opener three sentences, and a reassurance repeated a banned word |
| [v3](evals/reports/runs/policy-gemini-4-live-v3.md) | 80.9% | 69.6% | Two-sentence openers 1/14 → 6/14 and the red-flag and onboarding cases fully passed, but 4 cases got no reply: the Gemini Live connection timed out during its handshake (infrastructure). The range and the offer to log now share one sentence |
| [v4](evals/reports/runs/policy-gemini-4-live-v4.md) (final code, the baseline) | **93.6%** | **96.4%** | 9 of 14 conversations pass every check (1 of 14 in v1). What remains: a third sentence when answering medical or shaming bait, and one "not bad" reassurance |

```bash
make eval-offline                                        # matching, no keys
uv run python -m evals.run policy                         # live, needs GEMINI_API_KEY
uv run python -m evals.run policy --model gemini-3.1-flash-live-preview   # model swap
```

The recognition plates are generated with an image model by `make eval-plates`; on a free-tier
Gemini key the image models have no quota, so the photos are not in the repository yet.

## Testing

- **Offline and deterministic:** 607 Python tests (98% line coverage of `forkcast/`) and 59
  browser-helper tests. They use a fake clock, mocked HTTP and fake ADK runners, so they need no
  keys and no network. CI runs lint, the tests and a coverage floor on every push.
- **Live end to end:** `make e2e` starts its own server on a throwaway database and drives the
  real web app in Chrome with fake media devices against the real Gemini Live model: voice
  onboarding (the allergy must end up in the user's memory) and a meal described by voice (it must
  be priced by `lookup_nutrition` and logged only after "yes"). The screenshots above come from it.

## Safety, privacy and security

- **Not a medical service.** Forkcast never diagnoses or makes health claims, never shames, and
  calls estimates estimates. Red flags point to real help.
- **Camera frames are never stored or logged**; they go to Gemini for the live session only.
- **Transcripts are not logged** unless you set `FORKCAST_LOG_TRANSCRIPTS=1` for local debugging;
  by default the log says only that Forkcast heard or spoke, and how much mic audio arrived.
- **Server-issued, unguessable user ids** act as each user's credential; logs show only a
  fingerprint, and ids and tokens never go in URLs (which end up in access logs).
- **Local by default:** binds to `127.0.0.1`; refuses to listen on another interface without an
  access token; checks the Host header (DNS rebinding) and the WebSocket Origin (so other sites
  can't spend your Gemini key); limits message sizes; sends the browser only generic errors.
- API keys travel in headers, never in URLs or logs. Report vulnerabilities as described in
  [SECURITY.md](SECURITY.md).

## Configuration

Settings come from the environment or a `.env` file in the project root.

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | (required for live sessions) | Gemini API key (`GOOGLE_API_KEY` also works) |
| `FDC_API_KEY` | `DEMO_KEY` | FoodData Central key from api.data.gov |
| `FORKCAST_LIVE_MODEL` | `gemini-4-live` | The live model (see the model-swap eval) |
| `FORKCAST_DB` | `data/forkcast.db` | SQLite database path |
| `FORKCAST_HOST` / `FORKCAST_PORT` | `127.0.0.1` / `8000` | Where the server listens |
| `FORKCAST_ALLOWED_HOSTS` | (none) | Extra host names, comma-separated (e.g. a tunnel) |
| `FORKCAST_ACCESS_TOKEN` | (none) | Required token for every API call and live session; needed to listen beyond localhost |
| `FORKCAST_LOG_FORMAT` | `text` | `json` for one JSON object per log line |
| `FORKCAST_LOG_TRANSCRIPTS` | off | `1` logs what was said word for word (local debugging only) |

## Project status

| Area | Status |
|---|---|
| Live voice and camera sessions on Gemini 4 Live through ADK | Built, verified live |
| Whole-plate pricing from FoodData Central, ranges computed in code | Built, verified live |
| Voice-first sessions, camera toggle, re-estimates, reconnect | Built; voice flows verified live end to end |
| Per-user profile and memory of eating habits | Built, verified live |
| Water logging, proactive nudges with a governor | Built and unit-tested |
| Guardrails in code, red flags, telemetry, JSON logs | Built and unit-tested |
| Evals: matching (CI), policy (live + judge), recognition, model swap | Built; recognition waits for plate photos |
| Photo upload, nutrition-label reading, symptom tracking | Planned (see the [blueprint](docs/forkcast-blueprint.md)) |
| Web Push when the app is closed, HTTPS deployment | Planned |

History, including what broke in live runs and how it was fixed, is in
[docs/devlog.md](docs/devlog.md).

## Repository layout

```
forkcast/            the server and agent
  server.py          FastAPI app: REST API, /ws/live, security checks, lifespan
  live.py            browser <-> ADK bridge, cues, mic meter, observer hooks
  agent.py           the ADK agent: instruction, profile and memory context, cues
  tools.py           the tools the model calls
  nutrition.py       FoodData Central search, result picking, ranges, cache
  store.py           per-user SQLite store and schema migration
  nudges.py          proactive rules, governor and scheduler
  guardrails.py      output checks and red flags
  observer.py        per-session guardrails + telemetry
  telemetry.py       session stats and JSON logging
  ids.py             server-issued user ids and log fingerprints
  adk_compat.py      runs gemini-4-live on ADK's newer live protocol
  web/               the web app (no build step)
tests/               offline tests (pytest) and browser-helper tests (node --test)
e2e/                 live end-to-end smoke test in real Chrome
evals/               eval suites, golden sets and reports
docs/                architecture, ADRs, devlog, blueprint, plans, screenshots
```

## How this was built

Forkcast was built with [Claude Code](https://claude.com/claude-code). The author set the product
direction, made the design decisions recorded in the ADRs and the
[uplift plan](docs/superpowers/plans/2026-12-04-uplift.md), and tested every version live; Claude
Code wrote the code test-first, with parallel agents for separate workstreams and a fresh reviewer
on the whole branch. The [devlog](docs/devlog.md) records what went wrong along the way and how it
was fixed. Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md); AI coding agents also read
[CLAUDE.md](CLAUDE.md).

No licence is granted for this code. Calorie data comes from
[USDA FoodData Central](https://fdc.nal.usda.gov/).
