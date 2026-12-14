# 0006. Privacy and network defaults

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** 0.1.0 (commits `e65d47a`, `2e5608d`, `52896ef`, `4f623f6`, `b0a0a6a`);
  access token, user checks and per-user data controls in the uplift
- **Amended by:** [ADR 0012](0012-server-issued-user-ids-and-no-secrets-in-urls.md), before the
  uplift merged: the access token and the user id travel in headers and in the WebSocket
  `hello`, never in a URL. The section below describes what was built.

## Context

Forkcast handles three kinds of sensitive material:

- **Personal health data:** what someone ate, when, how much water, their allergies and habits.
- **Live camera and microphone streams** from someone's kitchen or table.
- **API keys that cost money:** the Gemini key pays for every live session; the FoodData
  Central key is rate-limited per key.

The server runs on a laptop and may be exposed to a phone through an HTTPS tunnel. Any web
page open in the same browser could try to reach `localhost:8000`, and a public tunnel URL
can be reached by anyone who learns it. The anti-goals in the blueprint include "keeping
video".

## Decision

Defaults that hold without any configuration:

| Area | Default | Where |
|---|---|---|
| Camera frames | Passed straight to Gemini for the live session; never written to disk, the database or logs. | `forkcast/live.py` |
| Microphone audio | Same as frames. The server keeps only counters (seconds received, seconds at speech level, peak) for a per-session mic summary. | `MicMeter` in `forkcast/live.py` |
| Transcripts | The log shows `heard: N chars` and `said: N chars`, not the words. `FORKCAST_LOG_TRANSCRIPTS=1` logs the words, for local debugging only. | `_log_message` in `forkcast/live.py`, `Settings.log_transcripts` |
| FoodData Central key | Sent in the `X-Api-Key` header, never the URL. Failures log the exception class or HTTP status, not the exception text, which can contain the URL. | `forkcast/nutrition.py` |
| Gemini key | Passed explicitly to the client, so a stray `GOOGLE_API_KEY` in the environment cannot override the configured one. Never sent to the browser. | `build_agent` in `forkcast/agent.py` |
| Bind address | `127.0.0.1:8000`. | `forkcast/__main__.py` |
| Host header | Only `localhost`, `127.0.0.1` and names listed in `FORKCAST_ALLOWED_HOSTS` are answered (blocks DNS rebinding). | `TrustedHostMiddleware` in `forkcast/server.py` |
| WebSocket origin | The `Origin` must be `http` or `https` with exactly the same host and port as the `Host` header; a missing origin is rejected. Otherwise close code 1008. | `origin_allowed` in `forkcast/server.py` |

Added in the uplift:

- **Access token.** When `FORKCAST_ACCESS_TOKEN` is set, every REST call under `/api/` except
  `/api/health` needs it in the `X-Forkcast-Token` header, and the WebSocket needs it in the
  `token` field of its first message, the `hello`. Both are compared in constant time
  (`token_ok` in `forkcast/server.py`); otherwise HTTP 401 or close code 1008. `/`, `/static/*`
  and `/api/health` stay open so the page can load.
- **No exposed server without a token.** `python -m forkcast` refuses to bind a non-loopback
  host when no access token is set.
- **The token leaves the address bar.** The web app reads `?token=` from its own URL once,
  stores it in `localStorage` (`forkcast.token`), removes it from the URL, and sends it on every
  request. The server's access log shows `token`, `user`, `key` and `api_key` query values as
  `REDACTED`.
- **Server-issued user ids.** A user id is an unguessable bearer id issued by
  `POST /api/users`, sent in the `X-Forkcast-User` header or the `hello`, and shown in logs
  only as a fingerprint ([ADR 0012](0012-server-issued-user-ids-and-no-secrets-in-urls.md)).
- **Cross-origin REST calls.** A call under `/api/` with a method other than GET, HEAD or
  OPTIONS and an `Origin` for another host or port is refused with HTTP 403 (`ApiGuard` in
  `forkcast/server.py`).
- **Message size.** A WebSocket message over 1 MB closes the socket with code 1009.
- **Generic errors.** The browser gets a user-safe message, never a raw exception.
- **No food names in the default log.** What someone eats is health data: FoodData Central
  lookups log food names only at DEBUG level, below the INFO level the server logs at.
- **Per-user data controls.** Every user table has a `user_id`. `DELETE /api/memories/{id}`
  removes one memory, `DELETE /api/data` removes every row for the user, profile included.
- **Structured logs** (`FORKCAST_LOG_FORMAT=json`, one JSON object per line, for Forkcast's and
  uvicorn's logs) follow the same rules: no frames, no audio, no transcript text unless opted
  in, and no user ids.

## Consequences

- A default install is reachable only from the same machine, and only from pages it served.
- Debugging a conversation needs an explicit opt-in that leaves the words in the log; the
  opt-in is per run, through the environment.
- The data in `data/forkcast.db` is not encrypted at rest. It is protected by the file
  system and by not being committed (the root `data/` folder is git-ignored).
- Audio and frames still go to Google's Gemini API for the live session, under the terms of
  the key's owner. Forkcast does not keep them; Google's handling is outside this project.
- A user id is a bearer credential, not an account. Ids are random, so they cannot be guessed
  from a name, but anyone who holds one (and the token, when one is set) can read and delete
  that user's data. One shared token per server is the gate; there are no passwords.
- The token is in a URL only in the access link opened on a new device (`/?token=...`). The
  server's access log redacts it, but the link can still sit wherever it was shared. Rotate the
  token if it leaks.

## Alternatives considered

| Option | Why not |
|---|---|
| Store frames to improve recognition later | An anti-goal: keeping video of people's homes is not worth the data. Evals use synthetic plates instead ([ADR 0011](0011-evals.md)). |
| Log transcripts by default for debugging | Health data in plain-text logs by default. The length-only log plus the mic summary already shows whether Forkcast heard anything, which is what a silent-mic investigation needs. |
| Real user accounts with passwords or OAuth | A non-goal for this project; a shared token covers the tunnel case. |
| CORS headers instead of an origin check | CORS does not apply to WebSocket upgrades; the origin check does. |
| Token in a cookie | Would need CSRF protection on REST; a header and the WebSocket `hello` are explicit. |
| Token and user id as URL query parameters | The first contract; URLs end up in access logs, browser history and tunnel logs ([ADR 0012](0012-server-issued-user-ids-and-no-secrets-in-urls.md)). |

## Revisit when

Forkcast is deployed for more than one person at a time, which needs real accounts and
encryption at rest, or a log sink outside the laptop is added.
