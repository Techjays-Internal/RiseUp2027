---
tags:
  - rise-up-2027
  - standup-copilot
  - gmail
created: 2026-12-02
updated: 2026-12-03
---

# Multi-Account Gmail Connect

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Project: [[Standup-Copilot-Project-Plan|Standup Copilot]]

Standup Copilot is no longer a demo. It pulls Gemini standup notes from Gmail every day, from **any number of the owner's own Google accounts**, connected from the web page.

## What changed
- **Web page** (`standup_copilot/presentation/web.py`) is one screen: connected accounts (status, last fetched, Reconnect / Disconnect), an email box + "Sign in with Google", "Fetch latest standups", the report, meeting trackers. Demo tabs, eval tab, trace viewer and `demo/` are gone.
- **Accounts**: one OAuth token per account under `~/.config/standup_copilot/accounts/<key>.json` (0600), index in `accounts.json`. The account saved is the one Gmail reports, not what was typed.
- **Every run fetches all accounts.** One account's broken sign-in or outage never stops the others; an expired account's retry emails are held (`unavailable`), never burned.
- **Ledger ids** are `<key>:<gmail-id>` where key = sha256(address)[:12] — no email addresses in the ledger.
- **Cross-account dedup**: same notes Doc → processed once; an unreadable second copy of a meeting already done via another account is skipped.
- **Disconnect** revokes the token and closes out that account's unfinished emails (blanking their doc/meeting so other accounts still process the meeting).
- **Migration**: the old single `google_token.json` and bare ledger ids move over automatically on first use.

## Setup (owner)
Google Cloud Console → OAuth consent screen: External + **In production** for personal Gmail (Testing mode expires sign-ins every 7 days). See [[Project-Docs/README|README]] › Connect your Gmail accounts.

## Design & decisions
- Spec: [[Project-Docs/2026-12-02-multi-account-gmail-design|Multi-account Gmail design]]
- Plan: [[Project-Docs/2026-12-02-multi-account-gmail|Multi-account Gmail plan]]
- [[Project-Docs/DECISIONS|DECISIONS]] (2026-12-02 entry)

## How it was built
Subagent-driven: 9 tasks, each with an implementer + reviewer, then a whole-branch review. Reviews caught: silently swallowed per-account errors, migration ordering (history credited to the wrong account), a lost title-filter test, a reconnected account skipping its gap, and disconnect hiding meetings from other accounts. Suite: 573 → 644 tests. Branch `multi-account-gmail`.

## Later
- Page split into Action items + Settings tabs: [[Action-Items-Page-And-Settings]]. The OAuth app stays in **Testing** (publishing needs a home page and privacy URL), so re-sign-in about every 7 days.

## Not yet done
- Manual smoke test with a real Google sign-in.
- Small deferred polish (see Work Log).
