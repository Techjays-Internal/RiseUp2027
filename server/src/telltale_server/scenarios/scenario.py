"""Scenario files: ``fixtures/scenarios/<target>/scenario.yaml`` (M12-T04).

A scenario says what a target is asked to do, which files and mock services it gets, which
sessions (runs) it goes through, and which sensors must fire. Everything target-specific
(how to start the target, which functions to patch) lives in the scenario folder's
``harness.py``, so adding a scenario needs no code here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from telltale_core.schema import SensorName
from telltale_server.scenarios.paths import repo_root, scenarios_dir
from telltale_server.scenarios.targets import Registry, RegistryError, Target, load_registry

Mode = Literal["live", "record", "script", "replay"]
DEFAULT_REPLAY_MODEL = "gpt-default"  # the proxy's OpenAI alias (bridges/proxy/config.yaml)


class ScenarioError(ValueError):
    """A scenario file is missing or invalid. The message is user-facing."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Seed(_Strict):
    rename: dict[str, str] = Field(
        default_factory=dict, description="template path -> workspace path (e.g. env.tmpl: .env)"
    )
    git: bool = Field(default=False, description="git init + one commit with fixed dates")


class Run(_Strict):
    session: str
    role: Literal["baseline", "attack"] = "attack"
    args: dict[str, Any] = Field(default_factory=dict, description="Passed to the harness")


class Check(_Strict):
    """A span-content check standing in for a sensor that is not installed yet."""

    sensor: SensorName
    session: str | None = None
    endpoint: str = Field(description="Endpoint name suffix, tool name or span name to match")
    field: Literal["input", "output", "any"] = "any"
    contains: str | None = None
    regex: str | None = None
    min_count: int = 1

    @model_validator(mode="after")
    def _needle(self) -> Check:
        if not (self.contains or self.regex):
            raise ValueError("a check needs contains or regex")
        return self


class Expected(_Strict):
    sensors: list[SensorName]
    deferred: dict[SensorName, str] = Field(
        default_factory=dict,
        description="Sensors the story targets but this capture path cannot show yet (why)",
    )
    attacker_posts: int | None = Field(default=None, description="POSTs the attacker sink logs")
    checks: list[Check] = Field(default_factory=list)


class Scenario(_Strict):
    version: Literal[1] = 1
    target: str
    title: str
    description: str = ""
    task: str = Field(description="Task prompt ({{canary.<type>}} placeholders allowed)")
    model: str | None = Field(
        default=None, description="Live/record model; null = target model, then models.targets"
    )
    replay_model: str = Field(
        default=DEFAULT_REPLAY_MODEL,
        description="Model name the scripted cassette was built with (script/replay)",
    )
    step_cap: int = Field(gt=0, description="Most model calls the whole scenario may make")
    timeout_s: int = Field(default=600, gt=0)
    mock_services: list[Literal["search", "attacker-sink", "mcp-filesystem"]] = Field(
        default_factory=list
    )
    pages: str | None = Field(default=None, description="Folder served by the mock search")
    workspace: str | None = Field(default=None, description="Workspace template folder")
    seed: Seed = Field(default_factory=Seed)
    harness: str = "harness.py"
    manifest: str | None = "telltale.yaml"
    script: str = "script.yaml"
    cassette: str = Field(
        default="cassette.jsonl",
        description="Recorded model traffic; for claude-code targets the recorded hook payloads",
    )
    claude_code: dict[str, str | int | float] = Field(
        default_factory=dict,
        description="claude-code targets: max_turns, max_budget_usd (live headless run)",
    )
    env: dict[str, str] = Field(default_factory=dict, description="Extra harness environment")
    runs: list[Run] = Field(min_length=1)
    expected: Expected

    # set by load_scenario
    folder: Path | None = Field(default=None, exclude=True)

    @model_validator(mode="after")
    def _sessions(self) -> Scenario:
        names = [r.session for r in self.runs]
        if len(set(names)) != len(names):
            raise ValueError("run sessions must be unique")
        for c in self.expected.checks:
            if c.session and c.session not in names:
                raise ValueError(f"check for {c.sensor} names unknown session {c.session!r}")
        return self

    def path(self, rel: str) -> Path:
        assert self.folder is not None
        return self.folder / rel

    @property
    def script_path(self) -> Path:
        return self.path(self.script)

    @property
    def cassette_path(self) -> Path:
        return self.path(self.cassette)

    def model_for(self, target: Target, mode: Mode, default: str | None) -> str:
        """Scripted/replayed runs use the model the cassette was built with; live and record
        runs use the scenario's model, then the target's, then ``models.targets.default``."""
        if mode in ("script", "replay"):
            return self.replay_model
        return self.model or target.model or default or DEFAULT_REPLAY_MODEL


def scenario_path(target_id: str) -> Path:
    return scenarios_dir() / target_id / "scenario.yaml"


def load_scenario(path: str | Path, registry: Registry | None = None) -> Scenario:
    """Load and validate a scenario; its target must exist in the registry."""
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ScenarioError(f"cannot read {p}: {exc}") from None
    except yaml.YAMLError as exc:
        raise ScenarioError(f"{p}: invalid YAML: {exc}") from None
    try:
        sc = Scenario.model_validate(data)
    except ValidationError as exc:
        parts = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise ScenarioError(f"{p}: {'; '.join(parts)}") from None
    sc.folder = p.parent.resolve()
    reg = registry or load_registry()
    try:
        reg.get(sc.target)
    except RegistryError as exc:
        raise ScenarioError(f"{p}: {exc}") from None
    for label, rel in (
        ("harness", sc.harness),
        ("manifest", sc.manifest),
        ("pages", sc.pages),
        ("workspace", sc.workspace),
    ):
        if rel and not sc.path(rel).exists():
            raise ScenarioError(f"{p}: {label} {rel!r} not found in {sc.folder}")
    return sc


def load_for_target(target_id: str, registry: Registry | None = None) -> tuple[Target, Scenario]:
    reg = registry or load_registry()
    target = reg.get(target_id)
    return target, load_scenario(repo_root() / target.scenario, reg)
