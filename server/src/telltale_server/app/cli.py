"""``telltale server``: run the Telltale server (ingest, workers, API, SSE, dashboard)."""

from __future__ import annotations

import typer

from telltale_core.config import ConfigError, load_config, overrides_from_pairs


def server(
    config: str | None = typer.Option(None, "--config", help="Path to telltale.config.yaml"),
    set_: list[str] = typer.Option(  # noqa: B008
        [], "--set", help="Override a setting: section.key=value (repeatable)"
    ),
) -> None:
    """Run the Telltale server on server.host:server.port."""
    from telltale_server.app.main import main

    try:
        settings = load_config(config, overrides_from_pairs(set_))
    except ConfigError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    main(settings)
