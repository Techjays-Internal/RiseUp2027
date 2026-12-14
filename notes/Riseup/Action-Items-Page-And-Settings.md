---
tags:
  - rise-up-2027
  - standup-copilot
  - ui
created: 2026-12-03
updated: 2026-12-03
---

# Action Items Page and Settings

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Project: [[Standup-Copilot-Project-Plan|Standup Copilot]]

The web page now opens on results only; everything set once lives in a Settings tab.

## Action items tab
- **Fetch latest notes** + one-line result; failed/pending emails in an expander with Gmail links.
- One table of every action / blocker / decision / risk across all meetings: date (last meeting it came up in), meeting, type, owner, item, due, state, first seen.
- Newest first (toggle to oldest), filters: owner (multi; "unknown" counts as "(no owner)"), meeting, date range (default last 14 days), open only.

### Update (same day): project view and my tasks
- **Project** picker replaces the meeting filter: defaults to the most recently active meeting, its name as the heading and no meeting column; "All projects" (last option) shows everything with the meeting column.
- **My tasks only** toggle (on by default once your name is known): keeps items whose owner text contains your name. The name comes from Settings → "Your name in meeting notes" (`STANDUP_MY_NAMES`, comma-separated spellings), else it is guessed from the connected Gmail address (`first.last@` → "First Last").
- **Owner filter lists individuals:** shared owners ("Hari, Sam and Leo") are split into people, and spelling variants merge ("Mathumithaa V P" = "Mathumithaa VP", "Muhammad Hossain (Hussain)" = "Muhammad Hossain"). Picking a person shows their solo and shared items. Choices (filter and owners cell) come only from the selected project's people.
- **Edit in the table:** owners (add/remove people, or type a new name), due date (date picker; clear it for none) and state (**open / done / ignored**), then **Save changes**. Done = the existing resolved state; *ignored* is new: dropped from open lists and from what the agent sees as open, and a later mention keeps it ignored. Edits go through a new `EditItem` use case.
- **How it was closed:** done/ignored items show *closed* (date), *closed by* (agent = a meeting said it was finished; you = set by hand) and *said* (the meeting's words that closed it). Reopening clears them. Existing trackers were upgraded in place. Of the 12 items already done, the traces show the agent closed 2 (with their quotes); the other 10 were closed by hand on 2026-12-03 and are credited to you.
- **Today only** toggle: just items from today's meetings (greys out the date range).

## Settings tab
- Gmail accounts (Reconnect / Disconnect; email box + "Sign in with Google" now in a form, so the first click is no longer lost).
- Model gateway (SubAPI): URL, API key (write-only, blank keeps it), model, engine, title filter. Save writes the project `.env` (0600) and applies it to the running page; **Test connection** sends one short request.

## Capture change
- The title filter default is now **none**: every Gemini "Notes" email is captured, not only standups (`INGEST_TITLE_FILTER` still narrows it).

## Learned
- The SubAPI CLI gateway rejects `max_tokens` (400), so the connection test omits it.

Design: [[Project-Docs/2026-12-03-action-items-and-settings-design|Action items + Settings design]]
