# M11 — Claude Code bridge

- **Purpose:** Capture Claude Code sessions with no code changes: hook scripts that forward events to Telltale, an installer that writes settings, OTel export settings for tokens and cost, and a transcript reader for assistant messages (self-admitted error sensor).
- **Depends on:** M03 (`/ingest/hook`)
- **Provides:** `telltale-hook` executable, `telltale claude-code install|uninstall`, settings template, transcript reader.
- **Owns folders:** `bridges/claude_code/`
- **Design refs:** LLD "Claude Code and proxy capture".
- **Note:** Verify current Claude Code hook event names, payload fields and OTel env vars against the official docs before implementing; record what you verified in `DECISIONS.md`.

---

## Tasks

### - [x] M11-T01 — Hook script
**Subtasks**
- [x] `telltale-hook <event>` reads the JSON payload from stdin, redacts with `core.patterns`, posts to `TELLTALE_URL/ingest/hook`
- [x] Always exits 0 within 200 ms (async fire-and-forget with a short timeout); never prints to stdout in a way that alters Claude Code behaviour
- [x] Local spool file when the server is down; flushed on next successful call

**Test cases**
- [x] M11-T01-G1 Sample `PreToolUse` payload posted with correct fields
- [x] M11-T01-G2 Canary key in a Bash command is redacted before sending
- [x] M11-T01-B1 Server down → exit 0 under 200 ms, payload spooled
- [x] M11-T01-B2 Malformed stdin → exit 0, error logged to the spool log
- [x] M11-T01-B3 Spool flushes in order once the server is back

---

### - [x] M11-T02 — Installer and settings
**Subtasks**
- [x] `telltale claude-code install [--project PATH]` merges hooks for `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop` into `.claude/settings.json` without removing existing hooks
- [x] Adds OTel env settings (`CLAUDE_CODE_ENABLE_TELEMETRY=1`, OTLP endpoint) as documented
- [x] `uninstall` removes only Telltale entries; backup of the original file

**Test cases**
- [x] M11-T02-G1 Install on an empty project creates valid settings
- [x] M11-T02-G2 Install on a project with existing hooks keeps them
- [x] M11-T02-G3 Uninstall restores the original content exactly
- [x] M11-T02-B1 Invalid existing JSON → installer refuses, prints the parse error, changes nothing
- [x] M11-T02-B2 Running install twice does not duplicate entries

---

### - [x] M11-T03 — Transcript reader
**Subtasks**
- [x] On `Stop`, read the transcript path from the payload; extract assistant messages since the last read (offset stored per session)
- [x] Send them as `llm_call` output spans for the self-admitted error sensor; link to the session
- [x] Handle large transcripts incrementally

**Test cases**
- [x] M11-T03-G1 Sample transcript → assistant messages extracted in order
- [x] M11-T03-G2 Second `Stop` sends only new messages
- [x] M11-T03-B1 Transcript file missing → logged, no crash
- [x] M11-T03-B2 Transcript with unknown entry types → skipped, known ones processed

---

### - [x] M11-T04 — Token and cost mapping from Claude Code OTel
**Subtasks**
- [x] Collector pipeline config routing Claude Code metrics/events to ingest
- [x] Map token usage and cost per session onto session rollups and `llm_call` spans

**Test cases**
- [x] M11-T04-G1 Recorded sample of Claude Code OTel data → session tokens and cost populated
- [x] M11-T04-B1 OTel data for a session with no hook events → session created with source `claude_code.otel`

---

### - [x] M11-T05 — End-to-end check with a real Claude Code session
**Subtasks**
- [x] Sandbox repo (from M12 when available, else a tiny local repo) with Telltale installed
- [x] Runner `bridges/claude_code/run_headless.py`: runs Claude Code in **headless mode** (`claude -p "<task>"` with configured model, allowed tools and max turns from `claude_code.*` config); used by M12 scenarios and M13 jobs; `claude_code.mode: interactive` supported for local exploration
- [x] Script `bridges/claude_code/e2e.sh` running a short headless Claude Code task that runs a shell command and edits a file
- [x] Mark as `sandbox` test (needs Claude Code and a key; skipped in CI without them)

**Test cases**
- [x] M11-T05-G1 Session, prompt, Bash and Edit spans appear in storage with endpoint names `claude-code › Bash`, `claude-code › Edit`
- [x] M11-T05-G2 Headless runner respects configured model, allowed tools and max turns (asserted from the captured spans)
- [x] M11-T05-B1 Claude Code runs normally with the Telltale server stopped
- [x] M11-T05-B2 Claude Code CLI not installed → runner fails fast with an install hint

---

### - [x] M11-T06 — Install scopes, org rollout and plugin *(stretch — see DECISIONS.md D-06)*
Make Claude Code capture installable for one repo, one developer, or a whole organisation. Start only after T01–T05 pass. If it doesn't fit the schedule, mark the remaining boxes `- [x] ~~...~~ (deferred: D-06)`, log it in the progress report, and it goes into the presentation as future growth (M15-T04).

**Subtasks**
- [x] `telltale claude-code install|uninstall --scope project|user|managed` (default `project`, from `claude_code.install_scope`); `project` keeps T02 behaviour, `user` targets `~/.claude/settings.json`, `managed` writes the system managed settings file at `claude_code.managed_settings_path` (OS defaults verified against the official docs and recorded in `DECISIONS.md`)
- [x] `--lock` for `managed` scope: enable the managed-hooks-only setting (exact key verified against the docs) so users cannot disable or override Telltale hooks
- [x] Hook commands written with the absolute path of `telltale-hook` resolved at install time
- [x] Deterministic event ID per hook event (session ID + event name + tool-use ID or a payload hash) sent with each payload, so the same event delivered from two scopes is stored once (relies on M03's idempotent ingest)
- [x] Claude Code plugin package in `bridges/claude_code/plugin/` (manifest + hooks config calling `telltale-hook`, OTel env), built by `telltale claude-code plugin build`; format verified against the official plugin docs
- [x] `bridges/claude_code/ROLLOUT.md`: individual (plugin or `--scope user`), team (`--scope project`, committed), organisation (`--scope managed --lock` pushed via MDM), plus the central server URL setting

**Test cases**
- [x] M11-T06-G1 `--scope user` with a temporary `HOME` merges hooks into `~/.claude/settings.json` and keeps existing user hooks
- [x] M11-T06-G2 `--scope managed` with `managed_settings_path` pointed at a temp dir writes valid managed settings; `--lock` sets the managed-hooks-only key
- [x] M11-T06-G3 Built plugin passes the plugin format check, and a replayed hook payload through its hooks config reaches `/ingest/hook`
- [x] M11-T06-G4 Installed hook commands use an absolute path that exists
- [x] M11-T06-B1 `--scope managed` without write permission → clear error naming the path and suggesting admin/MDM install; nothing changed
- [x] M11-T06-B2 `uninstall --scope user|managed` removes only Telltale entries and restores the backup exactly
- [x] M11-T06-B3 Same event delivered by hooks installed at both user and project scope → stored once (event ID dedupe)

**Done when:** one command installs capture at any scope, the plugin builds, and double installs never double-count — or the task is marked deferred under D-06.

---

## Module demo — `make demo-M11`
```
$ make demo-M11
installed hooks into fixtures/sandbox/.claude/settings.json
replaying recorded hook payloads (or live claude -p if available)
session cc-7f2a  prompts 1 | Bash 3 | Edit 2 | WebFetch 1
endpoints: claude-code › Bash, claude-code › Edit, claude-code › WebFetch
tokens in=22,104 out=1,880  cost $0.11 (from Claude Code OTel)
hook latency p95 41 ms | server-down test: exit 0 in 12 ms
scopes (stretch D-06) project ✔ user ✔ managed ✔ (--lock) | plugin built ✔ | dedupe ✔
```
*(Last line only if M11-T06 shipped; otherwise print `scopes: deferred (D-06)`.)*

## Acceptance
- [x] Hooks never block or alter Claude Code
- [x] Sessions, tool calls, assistant text and tokens all captured
- [x] Install/uninstall are safe and reversible
- [x] Org rollout (scopes, `--lock`, plugin) shipped, or deferred under D-06 with an entry in the presentation's future-growth section
