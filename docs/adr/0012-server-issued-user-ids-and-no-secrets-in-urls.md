# 0012. Server-issued user ids, and no secrets in URLs

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** the uplift (`forkcast/ids.py`, `forkcast/server.py`, `forkcast/__main__.py`,
  `forkcast/web/`; commits `4f597b9`, `f9b2211`, `0dc2816`)
- **Amends:** [ADR 0006](0006-privacy-and-network-defaults.md) (how the access token travels)
  and [ADR 0008](0008-per-user-memory-of-eating-habits.md) (what a user id is)

## Context

The first uplift contracts, which the first drafts of ADR 0006 and ADR 0008 followed, made a
user id a slug that the web app derived from the typed name (`^[a-z0-9][a-z0-9-]{0,31}$`). It
travelled as `?user=` on every REST call and on `/ws/live`, and the access token travelled as
`?token=` on the WebSocket, because browsers cannot set headers on a WebSocket upgrade.

A security review of those contracts, before the code merged, found two problems:

- **A name-derived id is guessable.** Anyone who typed the same name, or guessed a common one,
  got the same id, and with it that person's food log, memories and allergies, including the
  right to delete them. With one shared access token per server, the id was the only thing
  that kept users apart.
- **URLs are recorded in places the app does not control:** uvicorn's access log, browser
  history, a tunnel provider's logs, proxies. An id or a token in a query string ends up there.

## Decision

**Ids are issued by the server.**

- `POST /api/users` with `{"name": ...}` creates the user's profile row and returns
  `{"id": "u-<24 hex>", "name": ...}`. `new_user_id()` in `forkcast/ids.py` draws the id from
  `secrets.token_hex(12)` (96 random bits); it is never derived from the name.
- The id is the user's bearer credential. Only issued ids of existing users are accepted: on
  REST a malformed id is HTTP 400 and an unknown user 404 (`require_user` in
  `forkcast/server.py`); on the WebSocket both close the socket with code 1008. A `hello` never
  creates a user.
- Logs show `user_ref(user_id)`, the first 8 hex characters of the id's SHA-256, never the id.
  The ADK session is keyed by the same fingerprint, so ADK's logs and traces do not hold the id
  either; the session summary and the nudge log lines carry only the fingerprint.
- The web app keeps the current user (`{"id", "name"}`) in `localStorage` under
  `forkcast.user`, and every user created on that device under `forkcast.users`, so a
  returning person picks their entry from the user menu. Stored ids that are not in the issued
  format are dropped. "Delete my data" also removes the user from the device.

**No secrets in URLs.**

- REST calls send the user id in the `X-Forkcast-User` header and the access token in
  `X-Forkcast-Token`.
- The WebSocket URL is plain `/ws/live`. Its first message, within 5 seconds and before
  anything else, is `{"type": "hello", "user": ..., "token": ..., "resume": ...}`; otherwise the
  server closes it with 1008. `"resume": true` replaces the earlier `resume=1` parameter.
- The one URL that can carry a secret is the access link someone opens on a new device,
  `/?token=...`. The page reads the token once, keeps it in `localStorage` under
  `forkcast.token`, and removes it from the address bar (`history.replaceState`).
  `python -m forkcast` installs a filter (`RedactQueryFilter` in `forkcast/__main__.py`) that
  replaces the values of `token`, `user`, `key` and `api_key` query parameters with `REDACTED`
  in uvicorn's access log.

Tests pin this: `tests/test_ids.py`; in `tests/test_server.py` among others
`test_unknown_users_are_refused`, `test_ws_needs_a_valid_hello_first`,
`test_a_hello_from_an_unknown_user_is_refused` and
`test_logs_show_a_fingerprint_of_the_user_id_never_the_id`;
`test_access_log_filter_redacts_secret_query_values` in `tests/test_config.py`; and
`tests/web/user.test.mjs` and `tests/web/session.test.mjs` for the web app.

## Consequences

- An id cannot be guessed from a name, and two people with the same name get different ids.
- Whoever holds an id (and the token, when one is set) can read and delete that user's data.
  The id sits in the browser's `localStorage`, so anyone with access to that browser profile
  has it. This is a bearer id, not an account: there is still no password and no login.
- Someone who clears their browser storage or moves to another device loses their id, and with
  it the way back to their data. There is no recovery.
- The live socket has one more step before it starts, and nothing reaches the model before a
  valid `hello`, so a page that never sends one costs no Gemini time.
- The access link can still sit wherever it was shared or recorded before the page loaded.
  Rotate the token if it leaks.

## Alternatives considered

| Option | Why not |
|---|---|
| Name-derived slug (the first contract) | Guessable; the problem the review found. |
| Keep `?user=` and `?token=`, and redact the access log | Tunnels, proxies and browser history record URLs too; every one of them would have to be redacted. |
| Token in the `Sec-WebSocket-Protocol` header | Browsers can set it, but it is meant for protocol names, the server must echo it back, and some proxies log it. A first message is simpler and easy to test. |
| A session cookie | Needs CSRF protection on REST and cookie settings that work through a tunnel; a header and the `hello` are explicit. |
| Real accounts with passwords or OAuth | Still a non-goal (blueprint section 2). |

## Revisit when

People need to move between devices or recover their data (that needs accounts), or a proxy
that logs request headers is put in front of the server.
