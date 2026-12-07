"""``telltale claude-code ...`` commands (M11-T02, T05, T06).

- ``install`` / ``uninstall``: merge or remove Telltale's hooks in Claude Code settings
  (``--scope project|user|managed``, ``--lock`` for managed, ``--transport command|http``).
- ``env``: the OTel environment Claude Code needs (for the ``project`` scope, where Claude
  Code ignores OTel exporter variables in settings), as ``export`` lines.
- ``status``: which events have a Telltale hook in the settings file.

All defaults come from ``core.config`` (``claude_code.*``); flags override them.
"""

from __future__ import annotations

import shlex
from pathlib import Path

import typer
from typer.core import TyperGroup

from telltale_core.config import ConfigError, Settings, load_config, overrides_from_pairs


class _Group(TyperGroup):
    """Unknown subcommands exit 2 with "not implemented in this build" (M00-T07-B1)."""

    def resolve_command(self, ctx, args):  # type: ignore[override]
        name = args[0] if args else None
        if name is not None and not name.startswith("-") and self.get_command(ctx, name) is None:
            known = ", ".join(sorted(self.list_commands(ctx))) or "none"
            typer.echo(
                f"telltale claude-code {name}: not implemented in this build (available: {known})",
                err=True,
            )
            ctx.exit(2)
        return super().resolve_command(ctx, args)


app = typer.Typer(cls=_Group, help="Install or remove Claude Code capture.", no_args_is_help=True)

SCOPES = ("project", "user", "managed")
TRANSPORTS = ("command", "http")
_CONFIG = typer.Option(None, "--config", help="Path to telltale.config.yaml")
_SET = typer.Option([], "--set", help="Override a setting: section.key=value")
_PROJECT = typer.Option(None, "--project", help="Project root (scope project); default: cwd")
_SCOPE = typer.Option(None, "--scope", help="project | user | managed (claude_code.install_scope)")


def _settings(config: str | None, set_: list[str]) -> Settings:
    try:
        return load_config(config, overrides_from_pairs(set_))
    except ConfigError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None


def server_url(settings: Settings) -> str:
    """Where hooks post: ``claude_code.server_url``, else ``http://server.host:server.port``."""
    cc = settings.claude_code
    return (cc.server_url or f"http://{settings.server.host}:{settings.server.port}").rstrip("/")


def otel_endpoint(settings: Settings) -> str:
    """Claude Code OTLP/HTTP base: ``claude_code.otel_endpoint``, else the collector."""
    return (settings.claude_code.otel_endpoint or settings.collector.otlp_http).rstrip("/")


def install_options(
    settings: Settings,
    *,
    project: Path | None = None,
    scope: str | None = None,
    transport: str | None = None,
    lock: bool = False,
):  # noqa: ANN201 - InstallOptions (imported lazily)
    """``InstallOptions`` from config, with CLI flags taking precedence."""
    from telltale_claude_code.settings import InstallOptions

    cc = settings.claude_code
    return InstallOptions(
        scope=(scope or cc.install_scope),  # type: ignore[arg-type]
        project=(project or Path.cwd()),
        url=server_url(settings),
        spool_dir=cc.spool_dir,
        timeout_ms=cc.hook_timeout_ms,
        transport=(transport or cc.hook_transport),  # type: ignore[arg-type]
        otel_endpoint=otel_endpoint(settings),
        lock=lock,
        managed_path=cc.managed_settings_path,
    )


def _check_choice(value: str | None, choices: tuple[str, ...], flag: str) -> None:
    if value is not None and value not in choices:
        typer.echo(f"error: {flag} must be one of {', '.join(choices)} (got {value!r})", err=True)
        raise typer.Exit(1)


@app.command("install")
def install_cmd(
    project: Path | None = _PROJECT,
    scope: str | None = _SCOPE,
    lock: bool = typer.Option(False, "--lock", help="managed only: allowManagedHooksOnly"),
    transport: str | None = typer.Option(None, "--transport", help="command | http"),
    config: str | None = _CONFIG,
    set_: list[str] = _SET,
) -> None:
    """Merge Telltale's hooks into Claude Code settings (existing hooks are kept)."""
    from telltale_claude_code.settings import InstallError, install

    _check_choice(scope, SCOPES, "--scope")
    _check_choice(transport, TRANSPORTS, "--transport")
    opts = install_options(
        _settings(config, set_), project=project, scope=scope, transport=transport, lock=lock
    )
    try:
        report = install(opts)
    except InstallError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    verb = "installed" if report.changed else "already installed"
    typer.echo(f"{verb} hooks into {report.path} ({', '.join(report.events)})")
    if report.locked:
        typer.echo("locked: allowManagedHooksOnly = true (user/project hooks are ignored)")
    if report.env:
        typer.echo(f"OTel env written to settings ({len(report.env)} variables)")
    elif opts.scope == "project":
        typer.echo(
            "OTel: Claude Code ignores OTel variables in project settings; launch it with "
            '`eval "$(telltale claude-code env)"` or the headless runner'
        )


@app.command("uninstall")
def uninstall_cmd(
    project: Path | None = _PROJECT,
    scope: str | None = _SCOPE,
    config: str | None = _CONFIG,
    set_: list[str] = _SET,
) -> None:
    """Remove only Telltale's entries; restores the original file when nothing else changed."""
    from telltale_claude_code.settings import InstallError, uninstall

    _check_choice(scope, SCOPES, "--scope")
    opts = install_options(_settings(config, set_), project=project, scope=scope)
    try:
        report = uninstall(opts)
    except InstallError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"removed Telltale hooks from {report.path}")


@app.command("env")
def env_cmd(config: str | None = _CONFIG, set_: list[str] = _SET) -> None:
    """Print ``export`` lines for Claude Code's OTel export to Telltale."""
    from telltale_claude_code.settings import otel_env

    for key, value in otel_env(otel_endpoint(_settings(config, set_))).items():
        typer.echo(f"export {key}={shlex.quote(value)}")


@app.command("status")
def status_cmd(
    project: Path | None = _PROJECT,
    scope: str | None = _SCOPE,
    config: str | None = _CONFIG,
    set_: list[str] = _SET,
) -> None:
    """Show which events have a Telltale hook in the chosen settings file."""
    from telltale_claude_code.settings import InstallError, installed_events, settings_path

    _check_choice(scope, SCOPES, "--scope")
    opts = install_options(_settings(config, set_), project=project, scope=scope)
    path = settings_path(opts)
    try:
        events = installed_events(path)
    except InstallError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    if events:
        typer.echo(f"installed in {path}: {', '.join(events)}")
    else:
        typer.echo(f"not installed in {path}")


plugin_app = typer.Typer(cls=_Group, help="Claude Code plugin package.", no_args_is_help=True)
app.add_typer(plugin_app, name="plugin")


@plugin_app.command("build")
def plugin_build_cmd(
    out: Path | None = typer.Option(  # noqa: B008
        None, "--out", help="Output folder (default: <claude_code.spool_dir>/plugin)"
    ),
    config: str | None = _CONFIG,
    set_: list[str] = _SET,
) -> None:
    """Build the Telltale plugin with absolute hook paths and the configured server URL."""
    import os

    from telltale_claude_code.plugin import build_plugin
    from telltale_claude_code.settings import InstallError, resolve_hook_exe

    settings = _settings(config, set_)
    cc = settings.claude_code
    target = out or Path(os.path.expanduser(cc.spool_dir)) / "plugin"
    try:
        exe = resolve_hook_exe()
    except InstallError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    build = build_plugin(
        target,
        exe=exe,
        url=server_url(settings),
        spool_dir=cc.spool_dir,
        timeout_ms=cc.hook_timeout_ms,
    )
    typer.echo(f"plugin built: {build.out} ({build.manifest['name']} {build.manifest['version']})")
    typer.echo(f"try it: claude --plugin-dir {shlex.quote(str(build.out))}")
