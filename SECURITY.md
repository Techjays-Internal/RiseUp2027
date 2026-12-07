# Security policy

Forkcast is a learning and showcase project. It handles personal health data (what someone
ate, their habits and allergies), live camera and microphone streams, and API keys that cost
money, so security reports are welcome and taken seriously. It is not a medical device and
gives no medical advice.

## Supported setup

Only the latest code on `main` is supported; there are no maintained release branches.

| Setup | Supported |
|---|---|
| One machine, server bound to `127.0.0.1` (the default), used from a browser on the same machine | Yes |
| Exposed to a phone through an HTTPS tunnel, with `FORKCAST_ACCESS_TOKEN` set and the tunnel's host name in `FORKCAST_ALLOWED_HOSTS` | Yes |
| Bound to a LAN or public address without an access token | No. `python -m forkcast` refuses to start this way. |
| A public, multi-person deployment | No. There are no user accounts or passwords; see "Limits" below. |

Python 3.12 or 3.13, dependencies as locked in `uv.lock`, `google-adk` pinned to `2.16.0`.

## Threat model in brief

**What we protect**

- The Gemini API key, which pays for every live session, and the FoodData Central key.
- Each person's food log, water log, profile and memories in `data/forkcast.db`, and the user
  id that gives access to them.
- Camera frames and microphone audio while a session is live.

**Who we defend against**

- Other web pages open in the same browser, which can try to reach the local server
  (cross-site WebSocket hijacking, DNS rebinding).
- Anyone who learns a tunnel URL, or tries to guess another person's user id.
- Content in front of the camera or in what is said that tries to steer the model (prompt
  injection), for example text on a label.
- Accidental leaks through logs, URLs and error messages.

**Out of scope:** an attacker with access to the machine running the server or to its files,
and Google's handling of data sent to the Gemini API.

## Defaults

Details and reasons are in [ADR 0006](docs/adr/0006-privacy-and-network-defaults.md) and
[ADR 0012](docs/adr/0012-server-issued-user-ids-and-no-secrets-in-urls.md).

- The server binds to `127.0.0.1:8000`.
- Only `localhost`, `127.0.0.1` and host names in `FORKCAST_ALLOWED_HOSTS` are answered.
- A WebSocket must come from a page with exactly the same host and port as the server;
  otherwise it is closed with code 1008. A REST call that changes something (any method but
  GET, HEAD or OPTIONS) from another origin is refused with HTTP 403.
- User ids are issued by the server (`POST /api/users`): `u-` and 24 random hex characters,
  never derived from the name. Only issued ids of existing users are accepted: HTTP 400 for a
  malformed id and 404 for an unknown user on REST, close code 1008 on the WebSocket. Opening a
  live session never creates a user.
- No secret goes in a URL. REST calls carry the user id in the `X-Forkcast-User` header and
  the access token in `X-Forkcast-Token`. The WebSocket URL is plain `/ws/live`; its first
  message, within 5 seconds, is a `hello` with the user id and the token, or it is closed with
  code 1008.
- With `FORKCAST_ACCESS_TOKEN` set, every call under `/api/` except `/api/health`, and every
  live session, must present it; it is compared in constant time.
- Logs show a short fingerprint of a user id, never the id. The server's access log replaces
  `token`, `user`, `key` and `api_key` query values with `REDACTED`.
- Camera frames and audio go straight to Gemini and are never stored or logged.
- Transcript text is never logged unless `FORKCAST_LOG_TRANSCRIPTS=1`, and food names stay
  out of the log at the default INFO level.
- API keys travel in headers, never in URLs; failures are logged without the request URL.
- The browser receives generic error messages, never raw exceptions.
- A WebSocket message over 1 MB closes the connection.
- The model cannot reach another user's data: tools are bound to the user of the session that
  created them, and calorie numbers are computed in code, not taken from the model.
- `DELETE /api/data` removes every row for the user in the `X-Forkcast-User` header.

## Limits you should know about

- **A user id is a bearer credential, not an account.** Ids are random, so they cannot be
  guessed from a name, but anyone who holds one (and the token, when one is set) can read and
  delete that person's data. The id is kept in the browser's `localStorage`, so anyone with
  access to that browser profile has it. One token protects the whole server; there are no
  passwords, and an id that is lost cannot be recovered.
- **A tunnel does not trip the bind check.** A tunnel usually forwards to a server bound to
  `127.0.0.1`, so `python -m forkcast` cannot tell it is exposed. Set `FORKCAST_ACCESS_TOKEN`
  yourself before you start a tunnel.
- **The access link carries the token once.** On a new device you open
  `https://<host>/?token=<token>`. The page moves the token into `localStorage` and removes it
  from the address bar, and the server's access log redacts it, but the link stays wherever
  you shared or saved it. Rotate the token if the link leaks.
- **The database is not encrypted.** `data/forkcast.db` is a plain SQLite file protected only
  by file permissions. It is git-ignored; keep it that way.
- **Guardrails catch slips after they are spoken.** Live audio cannot be checked before it
  plays; see [ADR 0010](docs/adr/0010-guardrails-in-code.md).
- **No rate limiting.** Anyone holding the token can create users, start sessions and spend
  the Gemini key.

## Reporting a vulnerability

Please report privately; do not open a public issue, pull request or discussion.

1. Use GitHub's private vulnerability reporting: the **Security** tab of this repository,
   then **Report a vulnerability**.
2. If that is not available, contact the maintainer privately through their GitHub profile
   and ask for a private channel before sending details.

Include what you found, how to reproduce it, which setup from the table above you used, and
what an attacker could do with it. Please do not include real personal data or working API
keys in the report.

You will get an acknowledgement and, once the issue is understood, either a fix or an
explanation of why it will not be fixed, in the same private thread. Please give us a
reasonable chance to fix the problem before you disclose it publicly. We are glad to credit
you in the changelog if you would like.
