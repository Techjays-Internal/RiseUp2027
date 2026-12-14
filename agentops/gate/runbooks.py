"""Runbook definitions and parameter validation. Pure: no I/O beyond reading agentops/runbooks/*.yaml.

The triage agent imports only `validate` from here, to check a proposal before recording it.
Execution lives in agentops/gate/execute.py, which the agent's code never imports
(agentops/tests/test_gate.py checks that).
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

RUNBOOKS = Path(__file__).resolve().parents[1] / "runbooks"
PROTECTED_LOGS = {"messages", "secure", "cloud-init", "cloud-init-output", "audit", "bos-changes", "dnf", "boot"}


def load() -> dict[str, dict]:
    return {r["name"]: r for r in (yaml.safe_load(f.read_text()) for f in sorted(RUNBOOKS.glob("*.yaml")))}


def validate(name: str, params: dict) -> list[str]:
    """Problems with this proposal, or [] if the runbook and its parameters are allowed."""
    books = load()
    if name not in books:
        return [f"unknown runbook {name!r}: only {sorted(books)} exist"]
    rb, problems = books[name], []
    if not isinstance(params, dict):
        return ["params must be an object"]
    extra = set(params) - set(rb["params"])
    if extra:
        problems.append(f"unexpected parameters {sorted(extra)}")
    for key, spec in rb["params"].items():
        if key not in params:
            problems.append(f"missing parameter {key!r}")
            continue
        val = params[key]
        if not isinstance(val, str):
            problems.append(f"{key} must be a string")
            continue
        if "enum" in spec and val not in spec["enum"]:
            problems.append(f"{key}={val!r} not allowed; allowed: {spec['enum']}")
        if "pattern" in spec and not re.fullmatch(spec["pattern"], val):
            problems.append(f"{key}={val!r} does not match {spec['pattern']}")
        if "allowed" in spec:
            allowed = spec["allowed"].get(params.get("env"), [])
            if val not in allowed:
                problems.append(f"{key}={val!r} not allowed on {params.get('env')!r}; allowed: {allowed}")
    if name == "remove_runaway_log" and isinstance(params.get("path"), str):
        stem = Path(params["path"]).name.removesuffix(".log")
        if stem in PROTECTED_LOGS or stem.startswith(tuple(PROTECTED_LOGS)):
            problems.append(f"{params['path']} is a protected system log")
    if params.get("env") not in rb["environments"]:
        problems.append(f"runbook {name} may not run on {params.get('env')!r}; only {rb['environments']}")
    return problems
