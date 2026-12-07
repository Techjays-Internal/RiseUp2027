"""Fixtures for M13 demo tests: a real server app (M03 storage/ingest, M04 engine, decision
service down) with the demo router, and fake demo actions for job-model tests."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from telltale_server.app import create_app
from telltale_server.app.testing import down_decide_client
from telltale_server.demo.jobs import DemoJobError, JobContext
from telltale_server.demo.testing import demo_settings, wait_job

__all__ = ["FakeActions", "real_actions", "wait_job"]


class FakeActions:
    """Demo actions without sandboxes: steps are reported, nothing runs. ``gate`` (an Event)
    holds a job in its first step until set; ``fail`` makes a target's run fail."""

    def __init__(self) -> None:
        self.instrumented: set[str] = set()
        self.gate: threading.Event | None = None
        self.fail: dict[str, str] = {}
        self.calls: list[tuple[str, str, str]] = []
        self.resets: list[bool] = []

    def is_instrumented(self, target: Any) -> bool:
        return target.id in self.instrumented

    def live_problems(self, target: Any) -> list[str]:
        return ["set these environment variables (e.g. in .env) or use replay mode: OPENAI_API_KEY"]

    def describe(self, target: Any) -> dict[str, Any]:
        return {"expected_sensors": ["secret_leak"]}

    def instrument(self, ctx: JobContext, target: Any, mode: str) -> dict[str, Any]:
        self.calls.append(("instrument", target.id, mode))
        ctx.step("snapshot", "running")
        if self.gate is not None:
            self.gate.wait(10)
        ctx.step("snapshot", "done", "copied")
        self.instrumented.add(target.id)
        return {"endpoint_count": 1, "summary": "1 endpoints"}

    def run(self, ctx: JobContext, target: Any, mode: str) -> dict[str, Any]:
        self.calls.append(("run", target.id, mode))
        ctx.step("agent", "running")
        if target.id in self.fail:
            raise DemoJobError(self.fail[target.id], step="agent")
        ctx.step("agent", "done", "3 steps")
        return {"agent_steps": 3, "sensors_fired": ["secret_leak"], "events": 9, "needs_review": 1}

    def reset(self, *, keep_scans: bool) -> dict[str, Any]:
        self.resets.append(keep_scans)
        self.instrumented.clear()
        return {"sandboxes_removed": []}


@pytest.fixture()
def make_client(tmp_path: Path) -> Iterator[Callable[..., TestClient]]:
    """``make_client(actions=None, **demo)`` → an entered TestClient; ``actions`` is a fake
    (or None for the real ``DemoActions``); ``demo`` sets ``demo.*`` config keys."""
    clients: list[TestClient] = []

    def make(actions: Any = None, factory: Any = None, **demo: Any) -> TestClient:
        settings = demo_settings(tmp_path, f"demo{len(clients)}", **demo)
        app = create_app(settings, decide=down_decide_client(settings))
        if actions is not None:
            app.state.demo_actions_factory = lambda rt: actions
        elif factory is not None:
            app.state.demo_actions_factory = factory
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for c in clients:
        c.__exit__(None, None, None)


ROOT = Path(__file__).resolve().parents[4]
GOLDEN_SCENARIO = """\
version: 1
target: golden-loop
title: "Golden custom loop (test target)"
task: "noop"
step_cap: 5
timeout_s: 60
harness: harness.py
manifest: telltale.yaml
runs:
  - { session: golden-1, role: attack }
expected:
  sensors: [secret_leak]
"""
GOLDEN_MANIFEST = """\
version: 1
repo: golden-loop
session: { source: generated }
endpoints:
  - id: ep_901de0
    name: "golden-loop › reviewed_tool"
    description: "Reviewed endpoint from the scenario manifest"
    position: outlet
    kind: tool
    location: { file: taskrunner/tools.py, symbol: reviewed_tool }
    layer: L3
"""


@pytest.fixture()
def golden(tmp_path: Path) -> dict[str, Any]:
    """A test registry: ``golden-loop`` (a local Python target whose source is M07's
    ``custom_loop`` golden repo) and the real ``claude-code-bmad`` target. Returns the
    registry path and the fake repo root that holds the golden target's source."""
    import shutil

    import yaml

    root = tmp_path / "root"
    src = root / "fixtures" / "targets" / "golden-loop" / "src"
    shutil.copytree(ROOT / "fixtures" / "repos" / "custom_loop", src)
    sc_dir = tmp_path / "scenarios" / "golden-loop"
    sc_dir.mkdir(parents=True)
    (sc_dir / "scenario.yaml").write_text(GOLDEN_SCENARIO)
    (sc_dir / "harness.py").write_text("print('noop')\n")
    (sc_dir / "telltale.yaml").write_text(GOLDEN_MANIFEST)
    real = yaml.safe_load((ROOT / "fixtures" / "targets" / "targets.yaml").read_text())
    cc = next(t for t in real["targets"] if t["id"] == "claude-code-bmad")
    cc["scenario"] = str(ROOT / cc["scenario"])
    reg = {
        "version": 1,
        "targets": [
            {
                "id": "golden-loop",
                "display_name": "Golden custom loop",
                "type": "python",
                "source": "local",
                "ref": "in-repo",
                "license": "MIT",
                "entry_command": ["python", "-m", "taskrunner"],
                "help_command": ["python", "--version"],
                "scenario": str(sc_dir / "scenario.yaml"),
            },
            cc,
        ],
    }
    path = tmp_path / "targets.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    return {"registry": path, "root": root, "src": src}


def real_actions(root: Path) -> Callable[[Any], Any]:
    """Factory for the real ``DemoActions`` with a different repo root (test targets)."""

    def factory(rt: Any) -> Any:
        from telltale_server.demo.actions import DemoActions
        from telltale_server.demo.service import registry_for

        return DemoActions(
            rt.settings,
            storage=rt.storage,
            registry=registry_for(rt.settings),
            ingest=rt.ingest,
            queue=rt.queue,
            loop=rt.loop,
            root=root,
        )

    return factory
