# Rolling out Telltale capture for Claude Code

Telltale captures Claude Code sessions with no code changes, through two channels:

- **Hooks:** `telltale-hook` runs on `SessionStart`, `UserPromptSubmit`, `PreToolUse`,
  `PostToolUse` and `Stop`. It redacts each event, posts it to `<server>/ingest/hook` and
  always exits 0. When the server is down it spools the event and sends it later.
- **OpenTelemetry:** Claude Code's own telemetry supplies tokens and cost per API request.
  It goes to the collector, which forwards it to `<server>/ingest/claude-code/v1/{logs,metrics}`.

Each event carries a deterministic event ID, so installing at more than one scope never
double-counts. All values come from `telltale.config.yaml` (`claude_code.*`, `server.*`,
`collector.*`) or `--set section.key=value`.

## Central server URL

Every developer machine must reach one Telltale server.

- Hooks: set `claude_code.server_url` (for example `https://telltale.internal:8080`) before
  you install or build the plugin. The URL is written into each hook command. At run time,
  `TELLTALE_URL` overrides it.
- OTel: set `claude_code.otel_endpoint` to your collector's OTLP/HTTP base, or leave it
  null to use `collector.otlp_http`.

## Individual developer

Use either the plugin or the user scope.

**Plugin** (self-serve, hooks only):

```bash
telltale claude-code plugin build --out ~/telltale-plugin
claude --plugin-dir ~/telltale-plugin        # try it for one session
```

The plugin's `server_url` option overrides the built-in URL. Claude Code exports it to hooks
as `CLAUDE_PLUGIN_OPTION_SERVER_URL`. Plugins can't set environment variables, so for
tokens and cost also run `eval "$(telltale claude-code env)"` in your shell profile, or
use the user scope.

**User scope** (hooks and OTel for every project):

```bash
telltale claude-code install --scope user      # ~/.claude/settings.json (or $CLAUDE_CONFIG_DIR)
telltale claude-code uninstall --scope user    # removes only Telltale's entries
```

## Team (one repository)

```bash
telltale claude-code install --project .       # .claude/settings.json, commit it
```

Claude Code ignores OTel exporter variables in project settings. Developers either launch
Claude Code with `eval "$(telltale claude-code env)"` or use the headless runner
(`bridges/claude_code/run_headless.py`), which sets them. Hook commands use the absolute
path of `telltale-hook` on the machine that ran the install. On other machines, either
re-run the install (it is idempotent and never duplicates entries) or install Telltale at
the same path.

## Organisation (managed, tamper-resistant)

```bash
sudo telltale claude-code install --scope managed --lock \
  --set claude_code.server_url=https://telltale.internal:8080
```

- This writes the managed settings file. The default location depends on the OS:
  - macOS: `/Library/Application Support/ClaudeCode/managed-settings.json`
  - Linux/WSL: `/etc/claude-code/managed-settings.json`
  - Windows: `C:\Program Files\ClaudeCode\managed-settings.json`

  Set `claude_code.managed_settings_path` to change it.
- `--lock` sets `allowManagedHooksOnly: true`. Claude Code then ignores user, project,
  local and plugin hooks, and developers can't disable Telltale's managed hooks.
- The managed file also carries the OTel env, which Claude Code honours from managed settings.
- With MDM, run the install once on a reference machine (or with
  `managed_settings_path` pointed at a staging folder) and push the resulting file. Put
  `telltale-hook` at the same absolute path on every machine.
- Without admin rights the install stops with a clear error naming the path and changes
  nothing.
- `telltale claude-code uninstall --scope managed` removes only Telltale's entries. When
  nothing else changed, it restores the original file byte for byte.

## Check an install

```bash
telltale claude-code status [--scope user|managed] [--project PATH]
```

The hook log and spool are in `claude_code.spool_dir` (default `~/.telltale/claude-code`):
`hook.log`, `pending/` and `dead/`.
