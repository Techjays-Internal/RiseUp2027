---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/ingest-launchd.md"
updated: 2026-12-04
---

> [!info] Mirrored from `docs/ingest-launchd.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Scheduling `ingest` with launchd (sample)

This is a sample only. **The app does not install, load or modify any launchd job.** Copy and adapt it yourself if you want `ingest` to run on a schedule on macOS. Complete the README "Connect your Gmail accounts" first: connect each account from the web page (a scheduled job cannot open a browser, and `ingest` never does). Every run fetches **all connected accounts**. The sample passes `--non-interactive`, which is accepted for compatibility and is a no-op. An account whose sign-in is missing, expired or revoked is skipped with a "needs sign-in" line in the log while the other accounts still run; the run exits with code 2 only when no account could be read at all. To fix it, reconnect that account from the web page, not the terminal.

The job runs on weekdays at :00 and :30 from 10:00 to 19:00 (local time). Repeated runs are safe: processed emails are recorded in the ledger and skipped. Only one ingest runs at a time: if a run is still going (or the UI's "Fetch latest notes" is running) when the next one fires, the new run logs `another ingest is running; nothing to do` and exits 0.

**Weekly sign-in with a Testing consent screen.** Google expires refresh tokens after 7 days only for OAuth apps whose consent screen is External and in **Testing** status; the job then logs "needs sign-in" for each account about once a week. Set the publishing status to **In production** (unverified is fine for your own accounts) or use an Internal consent screen to avoid it, or reconnect from the web page when it happens.

Save as `~/Library/LaunchAgents/com.example.standup-copilot-ingest.plist`, replacing `/path/to/StandupCopilot` with your checkout:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.example.standup-copilot-ingest</string>
  <key>WorkingDirectory</key>
  <string>/path/to/StandupCopilot</string>
  <key>ProgramArguments</key>
  <array>
    <string>/path/to/StandupCopilot/.venv/bin/python</string>
    <string>-m</string>
    <string>standup_copilot</string>
    <string>ingest</string>
    <string>--non-interactive</string>
  </array>
  <key>StandardOutPath</key>
  <string>/path/to/StandupCopilot/data_store/ingest.log</string>
  <key>StandardErrorPath</key>
  <string>/path/to/StandupCopilot/data_store/ingest.log</string>
  <key>StartCalendarInterval</key>
  <array>
    <!-- Weekday 1 = Monday ... 5 = Friday. One entry per weekday and time:
         10:00, 10:30, ... 18:30, 19:00. The first two are shown. -->
    <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>10</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>10</integer><key>Minute</key><integer>30</integer></dict>
    <!-- ... -->
  </array>
</dict>
</plist>
```

`launchd` has no "every 30 minutes within a window" setting, so the schedule is an explicit list. To generate all the entries instead of typing them:

```bash
.venv/bin/python - <<'PY'
for day in range(1, 6):
    for hour in range(10, 20):
        for minute in (0, 30):
            if hour == 19 and minute == 30:
                continue
            print(f"<dict><key>Weekday</key><integer>{day}</integer>"
                  f"<key>Hour</key><integer>{hour}</integer>"
                  f"<key>Minute</key><integer>{minute}</integer></dict>")
PY
```

Paste the output inside the `StartCalendarInterval` array.

## Manage it yourself

```bash
launchctl bootstrap gui/$UID ~/Library/LaunchAgents/com.example.standup-copilot-ingest.plist
launchctl bootout   gui/$UID/com.example.standup-copilot-ingest
launchctl kickstart gui/$UID/com.example.standup-copilot-ingest   # run once now
tail -f /path/to/StandupCopilot/data_store/ingest.log
```

(`launchctl load`/`unload` still work but are deprecated; `bootstrap`/`bootout` are the current commands.)

**Log rotation.** launchd appends to `StandardOutPath` forever. Every 30 minutes on weekdays, that is about 100 runs a week, each writing a few lines. Either truncate it now and then (`: > /path/to/StandupCopilot/data_store/ingest.log`), or let macOS rotate it with `newsyslog`. For example, save as `/etc/newsyslog.d/standup-copilot.conf` (needs `sudo`; replace the user and path):

```text
# logfile                                          owner:group  mode count size(KB) when flags
/path/to/StandupCopilot/data_store/ingest.log      you:staff    600  5     1024     *    N
```

This keeps 5 old logs and rotates at 1 MB (`N`: no signal to send).

The log holds the same rows the CLI prints (date, meeting, outcome, writes or error) and never transcript text. `data_store/` is gitignored.

**Outages.** Outages do not use up attempts; the next scheduled run retries them.
- Gmail/Docs unreachable (offline, timeouts, HTTP 429/5xx): the affected emails keep their state (new ones are `pending`), and their stored meeting and date are kept.
- Model gateway (`OPENAI_BASE_URL`) unreachable or overloaded (`model unavailable: …`): the email is logged as failed, using an outage retry instead of an attempt. After 10 outage retries for one email, further ones count as attempts.

Genuine per-email failures stop after 3 attempts and then show as `skipped`; run `ingest --retry-failed` once to reset them. These are `model error: …` (e.g. HTTP 400/401), validation errors, no access to the Doc, unparseable notes, and a transcript still missing after 24 h. A revoked or expired sign-in skips that account (its emails are retried as unavailable without using attempts); the run exits with code 2 only when no account could be read.

## Reminders job (`remind`)

`standup_copilot remind` sends the morning digest when it is due (weekdays, at or after the time set in Settings, once a day) and a brief for each tracked meeting starting in the next 15 minutes. It keeps a sent log (`data_store/reminders.db`), so running it often is safe and never sends twice. Run it every 5 minutes; when the Mac sleeps, launchd runs it again on wake. Reconnect each account once in Settings first (reminders need permission to send email and read your calendar); until then the job logs a warning and sends nothing.

Save as `~/Library/LaunchAgents/com.example.standup-copilot-remind.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.example.standup-copilot-remind</string>
  <key>WorkingDirectory</key>
  <string>/path/to/StandupCopilot</string>
  <key>ProgramArguments</key>
  <array>
    <string>/path/to/StandupCopilot/.venv/bin/python</string>
    <string>-m</string>
    <string>standup_copilot</string>
    <string>remind</string>
  </array>
  <key>StandardOutPath</key>
  <string>/path/to/StandupCopilot/data_store/remind.log</string>
  <key>StandardErrorPath</key>
  <string>/path/to/StandupCopilot/data_store/remind.log</string>
  <key>StartInterval</key>
  <integer>300</integer>
</dict>
</plist>
```

Load it with `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.standup-copilot-remind.plist`. The digest uses the trackers as they are, so keep the `ingest` job above running too (its first run is 10:00; set the digest time after it, or add an earlier ingest time, if you want that morning's notes in the digest).
