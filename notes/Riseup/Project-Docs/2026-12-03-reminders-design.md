---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/specs/2026-12-03-reminders-design.md"
updated: 2026-12-04
---

> [!info] Mirrored from `docs/superpowers/specs/2026-12-03-reminders-design.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Reminders: morning digest, due nudges, stuck items, pre-standup brief — design

Date: 2026-12-03 · Status: approved

## Intent
Make the tracker push work to the owner instead of waiting to be opened: a
daily email of *my* items that need attention, and a brief before each
standup so it starts with "what happened to X?".

## Decisions (owner)
- Delivery: **email to myself** for everything, sent from a connected Gmail
  account to a connected address only (never anyone else).
- Pre-standup brief: same channel (email), ~10 min before the meeting.

## Design
- **Digest** (weekdays, once a day at/after the configured time, default 09:30):
  my open items in sections Overdue / Due today / Due next working day (the
  day-before nudge) / Stuck / New since the last digest; grouped by project;
  an "all clear" line when empty. Overdue repeats daily until done, ignored or
  re-dated. "Mine" = owner text contains one of my names (Settings, else
  guessed from the address) — same rule as the page.
- **Stuck:** open, and the project has held ≥ 5 standups (done ledger meeting
  dates) after the item's `last_seen`. Shown on the page (column + "Stuck
  only") and in the digest.
- **Brief:** events on each connected account's primary calendar starting in
  the next 15 min (timed, not declined) whose title resolves (same alias
  rules as notes) to a meeting with a tracker → email that project's open
  items grouped by owner, mine first. Once per event occurrence.
- **Sent log** (SQLite, `data_store/reminders.db`): a key per send
  (`digest:<date>`, `brief:<event>:<start>`), so reruns never send twice.
- **Scheduling:** one launchd job runs `standup_copilot remind` every 5 min on
  weekdays 09:00–19:00; it sends the digest when due and any briefs.
  `standup_copilot remind --test-digest` (and a Settings button) sends a
  digest now (not logged).
- **Settings:** reminders to (a connected address), digest time, digest on/off,
  brief on/off, "Send test digest now".
- **Permissions:** connect now asks for `gmail.send` + `calendar.readonly` too.
  Fetching requires only the two read scopes (a token with more is fine), so
  existing tokens keep working; reminders need a Reconnect and say so.

## Architecture
- domain: `rules/reminders.py` (is_mine, stuck, digest sections, rendering),
  ports `Notifier`, `CalendarSource`, `ReminderLog`; use cases `SendDigest`,
  `SendBriefs`; recipient guard (own addresses only).
- data: `GmailNotifier`, `GoogleCalendarSource`, `SqliteReminderLog` (+ in-memory,
  shared contract); credentials accept superset scopes.
- presentation: di builders, `remind` CLI, page stuck column + Settings section.

## Approaches
Separate launchd jobs per reminder vs one `remind` job (chosen: one job, the
digest time lives in Settings so changing it needs no reinstall). Email vs
Mac notification vs Slack: owner chose email.
