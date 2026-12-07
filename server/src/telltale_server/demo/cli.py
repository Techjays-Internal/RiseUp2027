"""``telltale demo …`` (M12 + M13): M12's target/scenario commands plus M13's one-command demo.

- ``telltale demo all --mode replay --headless``: evaluator scorecard, no browser (exit 0 when
  every target fired its expected sensors). Without ``--headless`` the run all is started on
  the running server (the Demo page shows it).
- ``telltale demo start``: the server on the host + decision service + Demo page (``make demo``).
- ``telltale demo check-docker``: exit 1 with a clear message when Docker isn't running.
- ``telltale demo models``: ``make models`` (decision model files).
"""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any

import typer

from telltale_core.config import ConfigError, load_config, overrides_from_pairs
from telltale_server.scenarios.cli import app

__all__ = ["app"]

_CONFIG = typer.Option(None, "--config", help="Path to telltale.config.yaml")
_SET = typer.Option([], "--set", help="Override a setting: section.key=value (repeatable)")


def _load(config: str | None, set_: list[str]) -> Any:
    try:
        return load_config(config, overrides_from_pairs(set_))
    except ConfigError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from None


@app.command("all")
def demo_all(
    mode: str = typer.Option("replay", "--mode", help="replay (default, offline) or live"),
    headless: bool = typer.Option(
        False, "--headless", help="Run in-process and print the scorecard (no browser)"
    ),
    runtime: str | None = typer.Option(
        None, "--runtime", help="auto | docker | local (default: demo.runtime)"
    ),
    targets: list[str] = typer.Option(  # noqa: B008
        [], "--target", help="Only these targets, in this order (repeatable)"
    ),
    as_json: bool = typer.Option(False, "--json", help="Print the scorecard as JSON"),
    keep: Path | None = typer.Option(  # noqa: B008
        None, "--keep", help="Keep the run's storage and sandboxes in this folder"
    ),
    quiet: bool = typer.Option(False, "--quiet", help="No step-by-step progress"),
    verbose: bool = typer.Option(False, "--verbose", help="Show the server's logs (stderr)"),
    no_fetch: bool = typer.Option(
        False, "--no-fetch", help="Don't fetch missing target sources first"
    ),
    config: str | None = _CONFIG,
    set_: list[str] = _SET,  # noqa: B008
) -> None:
    """Instrument, then run every demo target; print the findings scorecard."""
    if mode not in ("replay", "live"):
        typer.echo("error: --mode must be replay or live", err=True)
        raise typer.Exit(2)
    if runtime not in (None, "auto", "docker", "local"):
        typer.echo("error: --runtime must be auto, docker or local", err=True)
        raise typer.Exit(2)
    settings = _load(config, set_)
    from telltale_server.demo.service import registry_for

    registry = registry_for(settings)
    if targets:
        known = registry.ids()
        unknown = [t for t in targets if t not in known]
        if unknown:
            typer.echo(f"error: unknown target(s) {', '.join(unknown)}; known: {', '.join(known)}")
            raise typer.Exit(2)
    if not headless:
        raise typer.Exit(_on_server(settings, mode))
    from telltale_server.demo.headless import format_scorecard, quiet_logs, run_headless

    def progress(line: str) -> None:
        if not quiet and not as_json:
            typer.echo(line, err=True)

    if not no_fetch:
        from telltale_server.demo.launcher import fetch_missing_sources

        def said(line: str) -> None:
            typer.echo(line, err=True)

        fetch_missing_sources(said, registry, targets or None)

    with contextlib.nullcontext() if verbose else quiet_logs():
        card = run_headless(
            settings,
            mode=mode,
            runtime=runtime,
            targets=targets or None,
            keep=keep,
            progress=progress,
        )
    if as_json:
        typer.echo(json.dumps(card.to_dict(), indent=2))
    else:
        typer.echo(format_scorecard(card))
    raise typer.Exit(0 if card.ok else 1)


def _on_server(settings: Any, mode: str) -> int:
    import httpx

    from telltale_server.demo.launcher import server_url

    base = server_url(settings)
    try:
        resp = httpx.post(
            f"{base}/api/demo/jobs",
            json={"target": "all", "action": "all", "mode": mode},
            timeout=10,
        )
    except httpx.HTTPError:
        typer.echo(
            f"no Telltale server at {base}: start it with `make demo`, or add --headless",
            err=True,
        )
        return 1
    if resp.status_code != 202:
        typer.echo(f"error: {resp.status_code} {resp.text[:300]}", err=True)
        return 1
    typer.echo(f"run all started ({resp.json()['job_id']}): watch it at {base}/demo")
    return 0


@app.command("start")
def demo_start(
    no_fetch: bool = typer.Option(False, "--no-fetch", help="Don't fetch missing target sources"),
    config: str | None = _CONFIG,
    set_: list[str] = _SET,  # noqa: B008
) -> None:
    """Run the server on the host and open the Demo page (after `make up`)."""
    from telltale_server.demo.launcher import start

    raise typer.Exit(start(_load(config, set_), fetch=not no_fetch))


@app.command("check-docker")
def check_docker() -> None:
    """Exit 1 with a clear message when the Docker daemon isn't running."""
    from telltale_server.demo.launcher import docker_problem

    problem = docker_problem()
    if problem:
        typer.echo(f"make demo: {problem}", err=True)
        raise typer.Exit(1)
    typer.echo("docker: running")


@app.command("models")
def models(
    no_base: bool = typer.Option(
        False, "--no-base", help="Skip the Hugging Face base models (release asset only)"
    ),
    config: str | None = _CONFIG,
    set_: list[str] = _SET,  # noqa: B008
) -> None:
    """Download the decision model files (ModernBERT-base, interim classifier, trained model)."""
    from telltale_server.demo.model_files import fetch_models

    result = fetch_models(_load(config, set_), root=Path.cwd(), base=not no_base)
    for line in result.lines:
        typer.echo(line)
    raise typer.Exit(1 if result.failed else 0)
