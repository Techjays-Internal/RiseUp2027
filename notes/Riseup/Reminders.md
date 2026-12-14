---
tags:
  - rise-up-2027
  - standup-copilot
  - reminders
created: 2026-12-03
updated: 2026-12-03
---

# Reminders

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Project: [[Standup-Copilot-Project-Plan|Standup Copilot]]

The tracker now pushes work to its owner by email (to yourself only).

## What is sent
- **Morning digest** (weekdays, default 09:30): your open items, in sections Overdue / Due today / Due by next working day (the day-before nudge) / Stuck / New since last digest, grouped by project. "All clear" when empty. Overdue repeats daily until done, ignored or re-dated.
- **Stuck:** open, and its project held 5+ standups since the item was last mentioned. Also a column and a "Stuck only" switch on the page. On real data: 37 of 142 items.
- **Pre-standup brief:** ~10 min before a calendar meeting that maps to a tracked meeting: that project's open items by owner, yours first. Once per meeting, even if it is on two calendars.

## How
- `standup_copilot remind`, every 5 min (launchd sample in `docs/ingest-launchd.md`); sent log in `data_store/reminders.db`, so reruns never double-send.
- Settings › Reminders: send-to address (must be a connected account), digest time, digest/brief switches, "Send test digest now".
- New Google permissions `gmail.send` + `calendar.readonly`: each account needs one Reconnect. Fetching accepts older sign-ins (a token may hold more of *our* scopes, never unknown ones).
- Clean Architecture: domain rules (`rules/reminders.py`), ports `Notifier` / `CalendarSource` / `ReminderLog`, use cases `SendDigest` / `SendBriefs` with a recipient guard; data `GmailNotifier`, `GoogleCalendarSource` + `MultiCalendarSource`, `SqliteReminderLog`.

Design: [[Project-Docs/2026-12-03-reminders-design|Reminders design]]
