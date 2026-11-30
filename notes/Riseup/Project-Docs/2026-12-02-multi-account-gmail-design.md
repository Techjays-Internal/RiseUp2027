---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/specs/2026-12-02-multi-account-gmail-design.md"
updated: 2026-12-04
---

> [!info] Mirrored from `docs/superpowers/specs/2026-12-02-multi-account-gmail-design.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Multi-account Gmail connect (and retiring the demo) — design

Date: 2026-12-02 · Status: draft for approval

## Intent

Standup Copilot stops being a demo and becomes a daily tool: it pulls Gemini
"Notes by Gemini" standup emails from Gmail and keeps the per-meeting trackers
current. Today it reads exactly one Google account, signed in once from the
terminal (`credentials.json` → `~/.config/standup_copilot/google_token.json`).
The owner has several Google accounts of their own (e.g. work + personal) and
wants to connect any of them from the web page — type an address, click
"Sign in with Google" — and have every connected account pulled daily.

**Users:** the owner only, on their own Mac. Not teammates, not the public.

## Goals

1. Connect any number of the owner's Google accounts from the Streamlit page:
   an email box (pre-fills Google's account chooser) + "Sign in with Google".
2. List connected accounts with status (OK / needs re-sign-in / last fetch),
   and disconnect any of them.
3. "Fetch latest standups" and the scheduled `ingest` job pull from **every**
   connected account in one run.
4. The same meeting arriving in two accounts is processed once.
5. The demo is gone from the web page; the page is the standups app.

## Non-goals

- Other people's accounts, hosting, a multi-user login, Google app
  verification.
- Non-Gmail providers (Outlook, IMAP).
- Changing the extraction/agent pipeline, trackers, ledger semantics, or the
  title filter (`INGEST_TITLE_FILTER`, default `standup`).
- Changing the schedule mechanism (launchd sample in `docs/ingest-launchd.md`
  stays; it just covers all accounts now).

## Anti-goals (fail even if it "works")

- One account's broken sign-in stops the other accounts from being pulled.
- A meeting gets processed twice because it was in two mailboxes (duplicate
  tracker inserts).
- A token is stored readable by others, or tokens/emails end up in traces,
  notes or git. (The owner's own addresses may appear in the local web page,
  the CLI output and the local `ingest.log`; ledger ids use an opaque key.)
- An expired sign-in silently burns retry attempts so meetings are dropped
  for good.
- Existing ledger history is lost or re-processed after the upgrade.

## Constraints

- Clean Architecture per `CLAUDE.md`: domain has no Google/I-O imports; only
  `presentation/di.py` builds data classes; `tests/test_architecture.py`
  stays green; new behaviour via new classes behind interfaces with contract
  tests.
- Scopes unchanged: `gmail.readonly` + `documents.readonly`.
- OAuth client: the existing Desktop client in `credentials.json`. Personal
  Gmail accounts need the consent screen "External"; the owner should set it to
  **In production** (unverified) to avoid the 7-day token expiry of Testing
  mode. That is a Google Console step, documented in README, not code.
- The app runs locally, so the browser OAuth flow (`InstalledAppFlow`
  loopback redirect) can be started from the Streamlit process.

## Approaches considered

- **A. Connect accounts in the web page (chosen).** Email box + sign-in
  button, per-account tokens, every run iterates all accounts. Matches the
  "box or social sign-in" ask.
- B. Connect from the terminal (`standup_copilot connect <email>`), page only
  lists accounts. Slightly less work; rejected because adding an account means
  leaving the page.
- C. Forward all accounts' Gemini notes into one Gmail. No code; rejected
  because it isn't "connect an account".
- Streamlit `st.login` (OIDC) was ruled out: it gives identity only, no Gmail
  or Docs API access.

## Design

### Accounts and tokens (data layer)

- Tokens live at `~/.config/standup_copilot/accounts/<email>.json` (dir 0700,
  files 0600, atomic write — reuse `_write_token`). The account's identity is
  the address Gmail reports (`users.getProfile` → `emailAddress`), **not** what
  was typed: if the owner picks a different account in Google's chooser, that
  account is what gets connected.
- New domain abstraction for the account list (e.g. `AccountStore`: list,
  add/replace, remove, record status) with a file-backed implementation in
  `data/google/`. Status per account: `ok` / `needs_sign_in` + last error +
  last successful fetch time (kept in a small JSON alongside the tokens).
- Connect flow (data-layer class, e.g. `GoogleAccountConnector`): run
  `InstalledAppFlow.run_local_server(port=0, login_hint=<typed email>,
  timeout_seconds=…)`, read the profile email, save the token under that
  email. Reconnecting an existing account replaces its token.
- Disconnect: revoke the token at Google (best effort; offline must not block)
  then delete the file and its status.
- The connector refuses to run in non-interactive contexts (scheduled job).

### Fetching from many accounts

- New `TranscriptSource` implementation (e.g. `MultiAccountTranscriptSource`)
  composing one `GmailGeminiNotesSource` per connected account (each with its
  own Gmail + Docs clients, since the Doc must be read as that account).
- **Source ids are namespaced** `<account-key>:<gmail-message-id>` (Gmail ids
  are only unique per mailbox). The account key is opaque and stable: the
  first 12 hex chars of sha256 of the lower-cased address, stored with the
  account (decision, settled during review), so addresses never land in the
  ledger. `fetch_ids` routes each id to its account by prefix.
- **Retry ids of an account needing sign-in** come back as `FetchProblem`s of
  kind `unavailable` (reason "sign-in expired for <account>"), so they keep
  their status and never count an attempt; they resume when the owner
  reconnects (decision, settled during review).
- **Disconnecting an account** settles its `pending`/`failed` ledger rows as
  `done` with detail "account disconnected" (deliberate act; otherwise they
  would hold back newer transcripts of the same meeting from other accounts
  via the ordering rule). Reconnecting later does not revive them;
  `--retry-failed` is not needed for this case (decision).
- **Per-account auth failure is isolated:** a `GoogleAuthError` from one
  account marks it `needs_sign_in` in the account store and that account is
  skipped for this run; others continue. The run raises `SourceAuthError` only
  when no account could be read (incl. zero accounts connected, with a message
  "connect a Gmail account in the web page").
- **Dedup across accounts** uses what already exists: the ingest use case
  skips a transcript whose Google Doc id is already done (`SAME_DOC`). Gemini
  sends attendees links to the same notes Doc, so the second mailbox's copy is
  skipped. Within a single run, if two accounts return the same Doc, only the
  first (by meeting date, email time) is processed — the use case already adds
  processed doc ids to `done_docs` during the run.
- **Dedup for problems too** (decision, settled during review): when the
  second mailbox's copy can't be read (`no_access`, `no_transcript`,
  unparseable with a parsed title), it is `skipped` with "already processed
  via another account" if the ledger already has a `done` entry with the same
  meeting slug and meeting date from a different account key. This needs a
  ledger query for done (slug, date) pairs per account key — a new method on
  `IngestLedger`, with contract tests, and a rule in `IngestTranscripts`.
  Problems with no parsed title/date are not deduped.
- **Backfill for a newly connected account:** an account with no ledger
  history is fetched from today − 7 days (`DEFAULT_BACKFILL`), not from the
  global `latest_done_date`. How `since` becomes per-account is the builder's
  call (e.g. the composite computes it per prefix, or the use case passes a
  floor); the domain must stay free of Google types.

### Migration (one-time, automatic)

- If `google_token.json` exists and `accounts/` is empty: read its profile
  email, move it to `accounts/<email>.json`.
- Existing ledger rows with bare (un-prefixed) ids are rewritten to
  `<that account's key>:<id>` in the same step, so history isn't re-processed. If the
  legacy token is unusable (expired/revoked), leave the ledger alone and show
  "re-connect your account"; the migration completes on the first successful
  connect of an account whose address the owner confirms was the legacy one —
  **builder's call** to simplify (acceptable: migrate legacy rows to the first
  account connected after upgrade).
- `GOOGLE_TOKEN_FILE` env var is retired (README updated);
  `GOOGLE_CREDENTIALS_FILE` stays.

### Web page (presentation)

Demo tabs, eval tab, trace viewer and demo tracker are removed. One page:

```
Standup Copilot
Gmail accounts
  ✓ you@work.com     OK · last fetched 2026-12-02 09:30   [Disconnect]
  ⚠ you@gmail.com    Sign-in expired                      [Reconnect] [Disconnect]
  [ email address           ] [Sign in with Google]

[Fetch latest standups]
  <ingest report table: account, meeting, date, outcome, writes, email link>

Meeting trackers
  [meeting ▾]  [ ] open items only
  <tracker table>
```

- Email links open the right mailbox:
  `https://mail.google.com/mail/?authuser=<email>#all/<id>`.
- While sign-in is in progress the page shows "Finish signing in in the
  browser tab that just opened" with a spinner; a timeout or cancel shows a
  plain error and leaves accounts unchanged.
- The existing single-run ingest lock still applies.

### CLI and scheduled job

- `ingest` iterates all accounts (no flag change). `--non-interactive` stays
  meaningful: it never opens a browser; an account needing sign-in is reported
  in the output and the exit code is 2 only when **no** account could be read.
- `run`, `tracker list`, `eval` CLI commands stay (evals remain engineering
  tooling; only the demo UI goes).
- Optional, builder's call: `standup_copilot accounts` to list accounts and
  status from the terminal.

### Removal list

`presentation/web.py` demo/eval/trace sections, demo-only helpers in
`web_helpers.py` (`DEMO_DB`, `DEMO_DAYS`, `reset_demo_db`, settings for demo
paths, results/trace helpers used only by the page; keep anything the CLI
still imports, e.g. `ingest_summary`, `writes_text`, `meeting_label`), the `demo/` folder, and
their tests. `docs/superpowers/specs/2026-12-01-demo-ui-design.md` stays as
history. README "demo" sections replaced by "Connect your Gmail accounts".

## Testing

- Contract test suite for the account store; fake + file implementations
  pass it.
- Multi-account source: id prefixing/routing, one account's auth failure
  isolated, all-fail raises, per-account backfill, expired-account retry ids
  come back `unavailable` (no attempt burned).
- Disconnect settles that account's pending/failed rows.
- Problem dedup: second mailbox's `no_access` copy of a done meeting →
  `skipped`, no attempt.
- Use case: same Doc from two accounts in one run → processed once; across
  runs → `SAME_DOC` skip (existing test extended).
- Migration: legacy token + bare ledger ids → prefixed, no reprocessing.
- Web page: AppTest for connect (connector faked), disconnect, status
  rendering, fetch; no real Google calls in tests.

## Left to the builder

Class/file names, the exact shape of per-account `since`, the status file
format, the sign-in timeout value, whether to add the `accounts` CLI command,
and the migration simplification noted above.
