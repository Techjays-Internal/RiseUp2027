# CLAUDE.md

Guidance for AI coding agents (Claude Code; other agents read [AGENTS.md](AGENTS.md), which
points here) working in this repository. Humans: start with [README.md](README.md) and
[CONTRIBUTING.md](CONTRIBUTING.md).

## What this is

Forkcast is a proactive personal health agent: a FastAPI server runs a Google ADK live agent on
Gemini 4 Live (`gemini-4-live`) behind a WebSocket, and a dependency-free web app streams the
user's voice (and, when they turn it on, camera frames) to it. Forkcast names the food it sees,
speaks a calorie range computed from USDA FoodData Central, logs meals and water, remembers the
user's eating habits, and sends nudges when a meal or water is overdue.

## Commands

```bash
make setup         # uv sync (Python 3.12–3.13, pinned deps)
make run           # server on http://localhost:8000 (open in Chrome)
make test          # all offline tests: pytest + node --test (no keys, no network)
make lint          # ruff check + ruff format --check
make format        # ruff --fix + ruff format
make cov           # pytest with coverage
make check         # everything CI runs (lint + tests)
make eval-offline  # FoodData Central matching golden set (offline)
uv run python -m evals.run agent           # agent golden set, offline; --live for Gemini
uv run python -m forkcast.cli "I just drank a glass of water."   # the agent as text, no key needed
make eval          # all evals incl. live-model suites (needs GEMINI_API_KEY)
make evals-week3-offline  # Week 3 suite with no key: gate, weakened agent, held-out, judge agreement
make eval-dev      # dev set x3 + LLM judge (live; about $0.80); make gate / swap / weaken likewise
make e2e           # live end-to-end test in real Chrome (needs the key; first: cd e2e && npm install)
make screenshots   # re-take docs/images from a live session
```

Single test: `uv run pytest tests/test_tools.py::test_log_meal_saves_and_returns_totals -q`.
Browser helpers: `node --test "tests/web/*.test.mjs"`.

## Map

| Path | Responsibility |
|---|---|
| `forkcast/server.py` | FastAPI app: REST API, `/ws/live`, host/origin/token checks, lifespan (nudge scheduler, cleanup) |
| `forkcast/live.py` | Browser ↔ ADK bridge: message protocol, `hello`/`ready`, mic meter, observer hooks |
| `forkcast/observer.py` | Per-session observer: guardrail checks with spoken corrections, red flags, memory-claim check, telemetry summary |
| `forkcast/ids.py` | Server-issued user ids and the fingerprints logs use instead |
| `forkcast/agent.py` | The ADK `Agent`: instruction (rules + profile + memories + today), blocking tools, start and camera cues |
| `forkcast/tools.py` | Per-session tools the model calls (`lookup_nutrition`, `log_meal`, `update_meal`, `log_water`, `remember`, …), each inside `guarded()` (loop guard, budget, exceptions) |
| `forkcast/budget.py`, `retry.py`, `pricing.py` | Run caps (ADR 0013), retries with backoff, published prices |
| `forkcast/cli.py`, `textmode.py`, `sandbox.py`, `offline_planner.py`, `trace.py` | The text harness: the agent as text, keyless with the stand-in, a costed per-step trace, `--fault` to break a tool |
| `forkcast/raw_loop.py` | The same loop written by hand, without a framework |
| `forkcast/otel.py` | Optional Langfuse export of ADK's spans, off by default (`uv sync --extra langfuse`) |
| `forkcast/nutrition.py` | FoodData Central search, result picking, calorie ranges, cache, failure backoff |
| `forkcast/store.py` | SQLite store: per-user meals, water, profile, memories, nudges; schema migration |
| `forkcast/nudges.py` | Proactive rules (meal gap, after-meal check-in, water pace) + governor + scheduler |
| `forkcast/guardrails.py` | Output checks (shaming, medical claims, unsupported calorie numbers) and red flags |
| `forkcast/telemetry.py` | Per-session stats and JSON logging |
| `forkcast/adk_compat.py` | Shim: runs `gemini-4-live` on ADK's newer live protocol (see ADR 0002) |
| `forkcast/web/` | The web app (ES modules, AudioWorklets, no build step); pure helpers in `ui.js` |
| `evals/` | Matching, policy and recognition eval suites, golden sets, reports |
| `evals/suite.py`, `judge.py`, `agreement.py`, `pass_bar.json` | Week 3: the golden set run 3 times per split, the LLM judge (`gemini-3.6-flash`, rubric in `CRITERIA`), the gate, the model swap, weakened agents, judge agreement with hand labels ([EVALS.md](EVALS.md)) |
| `docs/` | Architecture, ADRs, devlog, blueprint, plans |

Architecture and contracts: [docs/architecture.md](docs/architecture.md). Decisions and their
reasons: [docs/adr/](docs/adr/README.md). Status and history: [docs/devlog.md](docs/devlog.md).

## Rules that must always hold

1. **The model sees, the database counts.** Calorie numbers come only from `lookup_nutrition`
   results computed in code (ranges: ±15% for a database match, ±30% for the model's fallback
   estimate). Never store or show a number the model produced. `log_meal`/`update_meal`
   re-price from the session's lookups.
2. **Privacy by default.** Camera frames are never stored or logged. Transcript text is never
   logged unless `FORKCAST_LOG_TRANSCRIPTS=1`. User ids are bearer ids and, like the access
   token and API keys, never go in URLs or logs (log a fingerprint). Keep `127.0.0.1` as the
   default bind.
3. **`google-adk` is pinned to 2.16.0** because `adk_compat.py` patches an ADK internal. Do not
   upgrade it without re-checking the shim (its tests) and a live session.
4. **Tools are BLOCKING** and their docstrings are the declarations the model sees. Change
   them deliberately and keep `tests/test_tools.py` and `tests/test_agent.py` in step.
5. **Tests are offline and deterministic**: `FakeClock` (never read the wall clock outside
   `SystemClock`), `httpx.MockTransport`, fake runners. No real network or keys in pytest.
6. **Test-driven**: write the failing test first, watch it fail, then implement.
7. **Copy**: warm and short; never shaming ("bad", "cheat", "junk", "guilty") and never
   medical advice.

## How to extend

- **A tool**: add it in `forkcast/tools.py` (validated inputs, error dict instead of raising),
  register it in `make_tools`, mention it in the instruction in `agent.py`, add tests, and add an
  activity label in `forkcast/web/ui.js` if the user should see it.
- **A nudge rule**: `forkcast/nudges.py` (`due_nudges`), respect the governor, test the edges
  with `FakeClock`.
- **A guardrail pattern**: `forkcast/guardrails.py`; keep regexes linear (no overlapping
  quantified parts) and add positive and negative cases to `tests/test_guardrails.py`.
- **An eval case**: add it to the JSON under `evals/data/`; see [evals/README.md](evals/README.md).
  New golden cases go in the dev file (`agent_cases.json`) and must pass offline; never tune a
  prompt on `agent_cases_heldout.json`, and never edit it without recording why in EVALS.md.
- Behaviour changes update the docs in the same change: README, `docs/architecture.md`, an ADR
  when a decision changes, and `CHANGELOG.md`.

## Gotchas

- `.env` files are protected by a local hook: do not try to read, create or edit them. The
  settings are listed in [docs/architecture.md](docs/architecture.md#9-configuration).
- ADK 2.16 builds the agent instruction once, when the live connection opens; changes during a
  session reach the model only through tool results.
- Without `adk_compat`, `gemini-4-live` silently ignores camera frames and BLOCKING tools
  deadlock.
- FoodData Central's shared `DEMO_KEY` returns HTTP 429 after about 30 lookups an hour; after a
  failure the client skips the API for 5 minutes and falls back to the model's estimate.
- The Claude desktop app's built-in browser blocks the camera. For real sessions use Chrome; for
  automated checks use Playwright with Chrome's fake media devices.

## Done means

`make check` is green, new behaviour has tests, docs are updated, no secrets are added, and the
commit message is conventional (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) with no
`Co-Authored-By` lines.
