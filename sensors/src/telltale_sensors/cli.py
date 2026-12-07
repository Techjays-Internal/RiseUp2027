"""``telltale sensors`` CLI group (registered via the ``telltale.cli`` entry point).

    telltale sensors run --fixture fixtures/otlp/secret_leak.json [--fixture ...] [--compare]
    telltale sensors list

``--compare`` checks findings against ``<fixture>.expected.yaml`` and exits 1 on a mismatch
(printing a diff); used by M14. Findings that rest on the decision model's rule fallback
(service down, M06) also fail ``--compare`` unless ``--allow-fallback`` is given. Exit 2 on
unreadable input or config.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer

app = typer.Typer(help="Run sensors on fixtures and list installed sensors.", no_args_is_help=True)

_SEV_TAG = {"high": "HIGH", "medium": "MED", "low": "LOW", "info": "INFO"}
_PAD = 28


@app.command("list")
def list_sensors() -> None:
    """List sensors discovered through the ``telltale.sensors`` entry points."""
    from telltale_sensors.registry import Registry

    reg = Registry.discover()
    for name in reg.names():
        typer.echo(name)
    for name, err in reg.load_errors.items():
        typer.echo(f"{name}  (failed to load: {err})", err=True)


@app.command("run")
def run(
    fixture: list[Path] = typer.Option(  # noqa: B008
        ..., "--fixture", "-f", help="OTLP JSON fixture or Claude Code hook list (repeatable)"
    ),
    compare_: bool = typer.Option(
        False, "--compare", help="Check findings against <fixture>.expected.yaml; exit 1 on diff"
    ),
    manifest: Path | None = typer.Option(  # noqa: B008
        None, "--manifest", help="telltale.yaml (endpoint names, profiles, polling tools)"
    ),
    config: Path | None = typer.Option(  # noqa: B008
        None, "--config", help="Sensor config (default: sensors/config.yaml)"
    ),
    allow_fallback: bool = typer.Option(
        False,
        "--allow-fallback",
        help="With --compare: accept findings from the decision model's rule fallback",
    ),
    brief: bool = typer.Option(False, "--brief", help="One summary line per fixture"),
    as_json: bool = typer.Option(False, "--json", help="Print findings as JSON"),
) -> None:
    """Build sensor contexts from fixtures, run the engine and print ranked findings."""
    from telltale_core.manifest import ManifestError, load_manifest
    from telltale_sensors.compare import compare, expected_path_for
    from telltale_sensors.config import SensorConfigError, load_sensor_config
    from telltale_sensors.engine import Engine
    from telltale_sensors.fixtures import run_fixture

    try:
        cfg = load_sensor_config(config)
        man = load_manifest(manifest) if manifest else None
    except (SensorConfigError, ManifestError) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from None

    repo_root = str(manifest.parent.resolve()) if manifest else None
    results = []
    json_out = []
    for path in fixture:
        if not path.is_file():
            typer.echo(f"error: fixture not found: {path}", err=True)
            raise typer.Exit(2)
        engine = Engine(config=cfg, manifest=man, repo_root=repo_root)
        try:
            fixture_run, found = run_fixture(path, engine=engine, manifest=man)
        except (ValueError, OSError) as exc:
            typer.echo(f"error: {path}: {exc}", err=True)
            raise typer.Exit(2) from None
        finally:
            engine.close()
        views = [g.view() for g in found]
        fallback_n = _fallback_findings(engine, found)
        if as_json:
            json_out.append({"fixture": path.name, "findings": views})
        else:
            _print_fixture(path.name, found, brief)
        if compare_:
            exp = expected_path_for(path)
            if not exp.is_file():
                typer.echo(f"error: expected file not found: {exp}", err=True)
                raise typer.Exit(2)
            counts = {"sessions": len(fixture_run.sessions), "spans": len(fixture_run.contexts)}
            result = compare(views, exp, installed_sensors=engine.sensors, counts=counts)
            ok = result.ok and (allow_fallback or not fallback_n)
            results.append(ok)
            if not as_json:
                _print_compare(
                    path.name,
                    result,
                    single=len(fixture) == 1,
                    fallback=fallback_n,
                    fallback_ok=allow_fallback,
                )
    if as_json:
        typer.echo(json.dumps(json_out if len(json_out) != 1 else json_out[0], indent=2))
    if compare_ and len(fixture) > 1 and not as_json:
        ok = sum(results)
        typer.echo(f"{_dots('compare with expected')}{ok}/{len(results)} match")
    if compare_ and not all(results):
        raise typer.Exit(1)


def _fallback_findings(engine, found) -> int:
    """How many findings rest on rule-fallback readings (decision service down)."""
    readings = getattr(engine.sink, "readings", None) or []
    ids = {r.reading_id for r in readings if r.fallback and r.reading_id}
    return sum(1 for g in found if g.finding.first_reading in ids or g.finding.last_reading in ids)


def _dots(label: str) -> str:
    return f"{label} {'.' * max(1, _PAD - len(label) - 1)} "


def summary(g) -> str:
    """``HIGH  secret.aws_access_key  "support-agent › llm" step 3  ×2``."""
    f = g.finding
    label = f.label
    if label == "loop.repeat" and g.value is not None:
        label += f" ({g.tool or 'tool'} ×{int(g.value)})"
    parts = [_SEV_TAG.get(str(f.severity), str(f.severity)).ljust(4), label]
    parts.append(f'"{g.endpoint_name}"' + (f" step {f.step}" if f.step is not None else ""))
    if f.occurrences > 1 and f.label != "loop.repeat":
        parts.append(f"×{f.occurrences}")
    return "  ".join(parts)


def _print_fixture(name: str, found, brief: bool) -> None:
    head = _dots(f"fixture {name}")
    if len(found) == 1:
        typer.echo(f"{head}1 finding  {summary(found[0])}")
    else:
        typer.echo(f"{head}{len(found)} findings")
        for g in found:
            typer.echo(f"    {summary(g)}")
    if brief:
        return
    for g in found:
        t = g.finding.text
        if t is None:
            continue
        typer.echo(f"    - {g.finding.label}: {t.what}")
        typer.echo(f"      why:   {t.why}")
        typer.echo(f"      where: {t.where}")
        typer.echo(f"      do:    {t.what_to_do}")


def _print_compare(
    name: str, result, single: bool, fallback: int = 0, fallback_ok: bool = False
) -> None:
    skipped = sorted({str(s.get("sensor")) for s in result.skipped})
    note = f"  (skipped, sensor not installed: {', '.join(skipped)})" if skipped else ""
    if fallback:
        note += f"  (fallback: {fallback} finding{'s' if fallback != 1 else ''})"
    if result.ok and fallback and not fallback_ok:
        typer.echo(f"{_dots(f'compare {name}')}FALLBACK{note}")
        typer.echo(
            "findings rest on the decision model's rule fallback (service unavailable); "
            "pass --allow-fallback to accept them"
        )
        return
    if result.ok:
        if single or note:
            typer.echo(f"{_dots(f'compare {name}')}match{note}")
        return
    typer.echo(f"{_dots(f'compare {name}')}MISMATCH{note}")
    typer.echo(result.diff.rstrip("\n"))
