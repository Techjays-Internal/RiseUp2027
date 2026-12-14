# 0001. Google ADK behind a FastAPI server, with a web app

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** 0.1.0

## Context

Forkcast is the individual engineering-track project for Techjays Rise Up 2027: one agent,
stood up on a framework (week 1), given context, tools, memory and guardrails (week 2), then
measured with evals (week 3). It is built around Gemini 4 Live (`gemini-4-live`), whose
proactive audio and video let the model watch a camera feed and speak when the scene changes.

Requirements that shaped the choice:

- Live, two-way audio plus camera frames from a phone or laptop browser.
- Tools (nutrition lookup, meal logging), memory and guardrails that can be unit-tested
  offline and evaluated, not buried in a browser.
- The Gemini API key must not reach the browser.
- About an hour of build time a day, so as little glue code as possible.

## Decision

Approach A from the blueprint (`docs/forkcast-blueprint.md`, section 4):

- A Python **FastAPI** server (`forkcast/server.py`) serves the web app and holds the Gemini
  session. The browser never talks to Gemini directly.
- **Google ADK** (`google-adk`, pinned to 2.16.0, see [ADR 0002](0002-adk-compat-shim-and-adk-pin.md))
  runs the live agent: `Runner.run_live()` with a `LiveRequestQueue`, an
  `InMemorySessionService`, and `FunctionTool`s for the agent's tools.
- One browser WebSocket (`/ws/live`) maps to one ADK live session. `forkcast/live.py` bridges
  the two: mic audio (PCM16, 16 kHz) and camera frames (JPEG, at most 1 per second) go up;
  agent audio (PCM16, 24 kHz), transcripts and tool activity come back.
- The **web app** (`forkcast/web/`) is plain HTML and JavaScript with two AudioWorklets (one
  records 100 ms PCM chunks at 16 kHz, one plays 24 kHz PCM from a ring buffer). No build step.
- **SQLite** (`forkcast/store.py`) holds the food log; it is the only module that runs SQL.
- The live model ID comes from configuration (`FORKCAST_LIVE_MODEL`, default `gemini-4-live`)
  and is reached on the `v1beta` API (`GEMINI_V1BETA` in `forkcast/agent.py`).
- All time comes from a `Clock` (`forkcast/clock.py`); only `SystemClock` reads the wall clock.

## Consequences

- Tools, memory, the nudge rules and the guardrails run in the server, where they are covered
  by offline tests with fakes (`FakeClock`, `httpx.MockTransport`, stub runners).
- The Gemini key stays server-side. The flip side is that the server pays for every session,
  so it must decide who may open one (origin, host and token checks, see
  [ADR 0006](0006-privacy-and-network-defaults.md)).
- Every byte of audio and video takes an extra hop through the server, which adds some latency.
- ADK can lag a model released days earlier. It did: ADK 2.16 drove `gemini-4-live` on its old
  live protocol, which needed a shim ([ADR 0002](0002-adk-compat-shim-and-adk-pin.md)).
- A phone browser only grants camera access on HTTPS, so phone use needs an HTTPS tunnel or a
  deployment.

## Alternatives considered

| Option | Why not |
|---|---|
| B. LangGraph for the agent logic plus a direct Gemini Live connection | Good graph control for nudge logic, but no live streaming support; two systems to glue together. |
| C. Native mobile app | Best camera experience, but app builds and store tooling would eat the time; a mobile web page reaches the same camera. |
| Browser connects straight to Gemini with an ephemeral token | Lowest latency, but tools, memory and guardrails would run in the browser, out of reach of tests and evals. |
| `google-genai` live API directly, without ADK | Kept as the fallback if ADK cannot be made to work with the model; it would mean writing the tool-call loop and session handling ourselves. |

## Revisit when

ADK stops keeping up with the live model (the shim in ADR 0002 grows beyond one flag), or
latency through the server becomes the main complaint in live runs.
