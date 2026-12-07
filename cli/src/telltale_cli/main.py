"""``telltale`` command line entry point.

Command groups are placeholders until their module plugs in a real Typer app through the
``telltale.cli`` entry-point group, e.g. in ``scanner/pyproject.toml``::

    [project.entry-points."telltale.cli"]
    scan = "telltale_scanner.cli:app"

so modules extend the CLI without editing ``cli/`` (DECISIONS.md M00-C10).
"""

from __future__ import annotations

import sys
from importlib.metadata import entry_points

import typer

from telltale_cli import __version__

PLACEHOLDERS: dict[str, tuple[str, str]] = {
    "scan": ("Scan a repo: discover, name, patch and verify", "M07/M08"),
    "run": ("Run an instrumented agent", "M13"),
    "report": ("Export session or scan reports", "M09"),
    "demo": ("Demo targets, scenarios and the one-click demo", "M12/M13"),
    "claude-code": ("Install or remove Claude Code capture", "M11"),
    "install-hook": ("Install the git post-commit diff-scan hook", "M08"),
    "sensors": ("Run sensors on fixtures", "M04"),
}

NOT_IMPLEMENTED_EXIT = 2

app = typer.Typer(
    name="telltale",
    help="Telltale: safety and telemetry for agentic systems.",
    no_args_is_help=True,
    add_completion=False,
)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"telltale {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", callback=_version, is_eager=True, help="Show the version and exit."
    ),
) -> None:
    """Telltale: safety and telemetry for agentic systems."""


config_app = typer.Typer(help="Show the effective configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")


@config_app.command("show")
def config_show(
    config: str | None = typer.Option(None, "--config", help="Path to telltale.config.yaml"),
    set_: list[str] = typer.Option(  # noqa: B008
        [], "--set", help="Override a setting: section.key=value (repeatable)"
    ),
) -> None:
    """Print the effective config (file → env → flags) with secrets masked."""
    import yaml

    from telltale_core.config import ConfigError, load_config, masked_dump, overrides_from_pairs

    try:
        settings = load_config(config, overrides_from_pairs(set_))
    except ConfigError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    typer.echo(yaml.safe_dump(masked_dump(settings), sort_keys=False, allow_unicode=True), nl=False)


def _placeholder(name: str, help_text: str, owner: str) -> None:
    @app.command(
        name=name,
        help=f"{help_text} (not implemented in this build; module {owner}).",
        context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
    )
    def _cmd(ctx: typer.Context) -> None:
        typer.echo(f"telltale {name}: not implemented in this build (module {owner})", err=True)
        raise typer.Exit(NOT_IMPLEMENTED_EXIT)


def _load_plugins() -> set[str]:
    """Attach Typer apps registered under the ``telltale.cli`` entry-point group."""
    loaded: set[str] = set()
    for ep in entry_points(group="telltale.cli"):
        try:
            plugin = ep.load()
        except Exception as exc:  # a broken plugin must not break the whole CLI
            typer.echo(f"warning: could not load CLI plugin {ep.name!r}: {exc}", err=True)
            continue
        if isinstance(plugin, typer.Typer):
            app.add_typer(plugin, name=ep.name)
        else:
            app.command(name=ep.name)(plugin)
        loaded.add(ep.name)
    return loaded


def build() -> typer.Typer:
    loaded = _load_plugins()
    for name, (help_text, owner) in PLACEHOLDERS.items():
        if name not in loaded:
            _placeholder(name, help_text, owner)
    return app


def run() -> None:
    build()
    app(prog_name="telltale")


if __name__ == "__main__":
    sys.exit(run())
