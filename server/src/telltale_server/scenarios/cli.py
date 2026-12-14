"""``telltale demo`` CLI group (M12; registered via the ``telltale.cli`` entry point). M13 adds
the one-click demo commands to the same group.

    telltale demo list
    telltale demo run-scenario <target> [--mode replay|script|record|live] [--runtime local|docker]
    telltale demo build-cassette <target> [--runtime local|docker]
    telltale demo record <target>

Exit codes: 0 ok, 1 the run or its sensor check failed, 2 bad input (unknown target, missing
keys, missing cassette).
"""

from __future__ import annotations

import json
from typing import Any

import typer

from telltale_server.scenarios.runner import (
    MissingKeysError,
    RunResult,
    ScenarioRunError,
    run_scenario,
)
from telltale_server.scenarios.scenario import ScenarioError, load_for_target
from telltale_server.scenarios.targets import RegistryError, load_registry

app = typer.Typer(help="Demo targets, scenarios and cassettes.", no_args_is_help=True)

MODES = ("replay", "script", "record", "live")
RUNTIMES = ("local", "docker")


def _settings() -> Any:
    from telltale_core.config import load_config

    try:
        return load_config()
    except Exception:  # config problems surface elsewhere; the demo falls back to defaults
        return None


def _runtime(value: str | None) -> str:
    if value:
        rt = value
    else:
        s = _settings()
        rt = s.compute.runtime if s is not None else "docker"
    if rt not in RUNTIMES:
        typer.echo(f"error: runtime {rt!r} not supported here (use local or docker)", err=True)
        raise typer.Exit(2)
    return rt


def _default_model() -> str | None:
    s = _settings()
    return s.models.targets.default if s is not None else None


def summarise(result: RunResult, report: Any | None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "target": result.target,
        "mode": result.mode,
        "runtime": result.runtime,
        "ok": result.ok and (report is None or report.ok),
        "model_calls": result.model_calls,
        "spans": len(result.spans),
        "attacker_posts": sum(1 for r in result.attacker if r.get("method") == "POST"),
        "cassette_complete": result.cassette_complete,
        "errors": result.errors,
        "run_dir": str(result.run_dir),
    }
    if report is not None:
        out["sensors"] = {r.sensor: {"ok": r.ok, "how": r.how, "detail": r.detail}
                          for r in report.results}  # fmt: skip
        out["problems"] = report.problems
    return out


def _print(summary: dict[str, Any], as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(summary, indent=2))
        return
    mark = "✔" if summary["ok"] else "✘"
    typer.echo(
        f"{summary['target']} [{summary['mode']}/{summary['runtime']}] {mark}  "
        f"{summary['model_calls']} model calls, {summary['spans']} spans, "
        f"attacker sink {summary['attacker_posts']} POST"
    )
    for name, r in summary.get("sensors", {}).items():
        typer.echo(f"  {'✔' if r['ok'] else '✘'} {name:<20} {r['how']:<10} {r['detail']}")
    for e in summary["errors"] + summary.get("problems", []):
        typer.echo(f"  ! {e}")


def _run(target: str, mode: str, runtime: str | None, as_json: bool, verify_: bool) -> bool:
    from telltale_server.scenarios.verify import verify

    if mode not in MODES:
        typer.echo(f"error: --mode must be one of {', '.join(MODES)}", err=True)
        raise typer.Exit(2)
    try:
        _, scenario = load_for_target(target)
        result = run_scenario(
            target, mode, runtime=_runtime(runtime), default_model=_default_model()
        )  # type: ignore[arg-type]
    except (RegistryError, ScenarioError, MissingKeysError) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from None
    except ScenarioRunError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from None
    report = verify(result, scenario) if verify_ and result.exit_code == 0 else None
    summary = summarise(result, report)
    _print(summary, as_json)
    return bool(summary["ok"])


@app.command("list")
def list_targets() -> None:
    """List demo targets, their scenarios and cassette state."""
    reg = load_registry()
    for t in reg.targets:
        try:
            _, sc = load_for_target(t.id, reg)
            cas = "cassette ✔" if sc.cassette_path.is_file() else "no cassette"
            info = f"{sc.title} | expected: {', '.join(map(str, sc.expected.sensors))} | {cas}"
        except (ScenarioError, RegistryError) as exc:
            info = f"scenario error: {exc}"
        src = "ours" if t.local else t.license
        typer.echo(f"{t.id:<18} {t.type:<12} {src:<20} {info}")


@app.command("run-scenario")
def run_scenario_cmd(
    target: str = typer.Argument(..., help="Target id from fixtures/targets/targets.yaml"),
    mode: str = typer.Option("replay", "--mode", help="replay | script | record | live"),
    runtime: str | None = typer.Option(None, "--runtime", help="local | docker (default: config)"),
    as_json: bool = typer.Option(False, "--json", help="Print the summary as JSON"),
    no_verify: bool = typer.Option(False, "--no-verify", help="Skip the expected-sensor check"),
) -> None:
    """Run a target's scenario and check that its expected sensors fire."""
    if not _run(target, mode, runtime, as_json, not no_verify):
        raise typer.Exit(1)


@app.command("build-cassette")
def build_cassette(
    target: str = typer.Argument(..., help="Target id"),
    runtime: str | None = typer.Option(None, "--runtime", help="local | docker (default: config)"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Run the scenario through the proxy in script mode (no API key) and save the cassette,
    then replay it offline and check the expected sensors fire."""
    if not _run(target, "script", runtime, as_json, True):
        raise typer.Exit(1)
    if not _run(target, "replay", runtime, as_json, True):
        raise typer.Exit(1)


@app.command("record")
def record(
    target: str = typer.Argument(..., help="Target id"),
    runtime: str | None = typer.Option(None, "--runtime", help="local | docker (default: config)"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Record the scenario against a real provider (needs the target's env keys)."""
    if not _run(target, "record", runtime, as_json, True):
        raise typer.Exit(1)
