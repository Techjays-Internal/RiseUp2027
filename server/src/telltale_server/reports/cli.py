"""``telltale report --session <id> | --scan <id> [--format md|pdf] [--out FILE]`` (M09-T05).

Asks the running server first (it owns the DuckDB file); if no server answers, opens the
storage file read-only. Writes to ``server.reports_dir`` unless ``--out`` is given.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import typer

from telltale_core.config import ConfigError, Settings, load_config, overrides_from_pairs

EXIT_USAGE = 2


def _from_server(settings: Settings, kind: str, ident: str, fmt: str) -> bytes | None:
    host = settings.server.host
    host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{host}:{settings.server.port}/api/reports/{kind}/{ident}"
    try:
        resp = httpx.get(url, params={"format": fmt}, timeout=10.0)
    except httpx.HTTPError:
        return None
    if resp.status_code == 404:
        raise LookupError(f"{kind} {ident} not found")
    if resp.status_code != 200:
        return None
    return resp.content


def _from_storage(settings: Settings, kind: str, ident: str, fmt: str) -> bytes:
    from telltale_server.reports.render import markdown_to_pdf, scan_report, session_report
    from telltale_server.storage.factory import create_storage

    storage = create_storage(settings, read_only=True)
    try:
        text = (session_report if kind == "session" else scan_report)(storage, ident)
    finally:
        storage.close()
    if text is None:
        raise LookupError(f"{kind} {ident} not found")
    return markdown_to_pdf(text, f"{kind}-{ident}") if fmt == "pdf" else text.encode()


def build_report(
    settings: Settings, kind: str, ident: str, fmt: str = "md", *, use_server: bool = True
) -> bytes:
    """Report bytes; raises ``LookupError`` when the session/scan doesn't exist."""
    if use_server:
        data = _from_server(settings, kind, ident, fmt)
        if data is not None:
            return data
    return _from_storage(settings, kind, ident, fmt)


# A Typer app with one callback (no sub-commands): lets stray arguments through so a wrong
# call gets a clear message and exit 2 instead of a parser error.
report = typer.Typer(
    name="report",
    help="Export session or scan reports (Markdown or PDF).",
    invoke_without_command=True,
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)


@report.callback()
def report_cmd(
    ctx: typer.Context,
    args: list[str] = typer.Argument(None, hidden=True),  # noqa: B008
    session: str | None = typer.Option(None, "--session", help="Session ID"),
    scan: str | None = typer.Option(None, "--scan", help="Scan ID"),
    fmt: str = typer.Option("md", "--format", help="md or pdf"),
    out: Path | None = typer.Option(None, "--out", help="Output file (default: reports dir)"),  # noqa: B008
    no_server: bool = typer.Option(False, "--no-server", help="Read storage directly"),
    config: str | None = typer.Option(None, "--config", help="Path to telltale.config.yaml"),
    set_: list[str] = typer.Option(  # noqa: B008
        [], "--set", help="Override a setting: section.key=value (repeatable)"
    ),
) -> None:
    """Export a session or scan report as Markdown or PDF (redacted evidence only)."""
    stray = [*(args or []), *ctx.args]
    if stray or (session is None) == (scan is None):
        extra = f" (got: {' '.join(stray)})" if stray else ""
        typer.echo(
            "telltale report: give exactly one of --session <id> or --scan <id>"
            f"{extra}; other report forms are not implemented in this build",
            err=True,
        )
        raise typer.Exit(EXIT_USAGE)
    if fmt not in ("md", "pdf"):
        typer.echo("telltale report: --format must be md or pdf", err=True)
        raise typer.Exit(EXIT_USAGE)
    try:
        settings = load_config(config, overrides_from_pairs(set_))
    except ConfigError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    kind, ident = ("session", session) if session is not None else ("scan", scan)
    assert ident is not None
    try:
        data = build_report(settings, kind, ident, fmt, use_server=not no_server)
    except LookupError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    except Exception as exc:  # storage locked/missing, etc.
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    path = out or Path(settings.server.reports_dir) / f"{kind}-{ident}.{fmt}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    typer.echo(str(path))
