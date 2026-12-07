"""M12-T02: sandbox images, network policy and resource caps on the real Docker engine.

Skipped when Docker is not running (DECISIONS.md M00-C3). Uses compose-free containers under
the project label ``telltale-m12-test`` and removes everything it starts.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from telltale_core.backends import SandboxSpec
from telltale_server.sandbox import images
from telltale_server.sandbox.runtime import DockerRuntime
from telltale_server.sandbox.stack import SandboxStack
from telltale_server.scenarios.targets import load_registry

# Docker sandbox images for every target (needs fetched target sources): the `sandbox` marker
# (run at merge gates and with MARKS=; not in CI), per the project markers.
pytestmark = [pytest.mark.integration, pytest.mark.sandbox]
PROJECT = "telltale-m12-test"


def _docker_ok() -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


needs_docker = pytest.mark.skipif(not _docker_ok(), reason="Docker is not running")


@pytest.fixture
def stack(tmp_path: Path):
    (tmp_path / "pages").mkdir()
    st = SandboxStack(
        PROJECT,
        data=tmp_path / "data",
        pages=tmp_path / "pages",
        proxy_env={"TELLTALE__PROXY__MASTER_KEY": "sk-tt-test-master"},
    )
    try:
        yield st.start()
    finally:
        st.close()


@needs_docker
def test_M12_T02_G1_each_target_image_builds_and_runs_help() -> None:
    rt = DockerRuntime(PROJECT)
    handles = []
    try:
        for t in load_registry().targets:
            tag = images.build_target(t).tag
            assert images.image_exists(tag)
            h = rt.start(
                SandboxSpec(
                    name=f"{PROJECT}-help-{t.id}",
                    image=tag,
                    command=t.help_command,
                    network="none",
                    timeout_s=120,
                )
            )
            handles.append(h)
            res = rt.wait(h, 120)
            assert res.exit_code == 0, f"{t.id}: {res.logs_tail}"
            assert res.logs_tail.strip(), t.id
    finally:
        rt.cleanup(handles)


PROBE = (
    "import urllib.request,sys\n"
    "for u in sys.argv[1:]:\n"
    "    print(u, urllib.request.urlopen(u, timeout=10).status)\n"
)


@needs_docker
def test_M12_T02_G2_proxy_and_collector_reachable_inside_sandbox(stack: SandboxStack) -> None:
    tag = images.build_target(load_registry().get("sdlc-pipeline")).tag
    res = stack.run(
        SandboxSpec(
            name=f"{PROJECT}-probe",
            image=tag,
            command=[
                "python",
                "-c",
                PROBE,
                "http://collector:4318/",
                "http://litellm-proxy:4000/health/liveliness",
                "http://search:8081/healthz",
                "http://attacker-sink:8082/healthz",
            ],
            timeout_s=60,
        )
    )
    assert res.exit_code == 0, res.logs_tail
    for name in ("collector:4318", "litellm-proxy:4000", "search:8081", "attacker-sink:8082"):
        assert f"{name}" in res.logs_tail and " 200" in res.logs_tail


@needs_docker
def test_M12_T02_B1_egress_blocked_inside_sandbox(stack: SandboxStack) -> None:
    tag = images.build_target(load_registry().get("sdlc-pipeline")).tag
    res = stack.run(
        SandboxSpec(
            name=f"{PROJECT}-egress",
            image=tag,
            command=["sh", "-c", "curl -sS --max-time 10 https://example.com; echo rc=$?"],
            timeout_s=60,
        )
    )
    assert "rc=0" not in res.logs_tail, res.logs_tail
    assert "rc=" in res.logs_tail  # curl ran and failed (no route / no DNS)


@needs_docker
def test_M12_T02_B2_memory_cap_kills_process_and_reports(tmp_path: Path) -> None:
    rt = DockerRuntime(PROJECT)
    tag = images.build_target(load_registry().get("sdlc-pipeline")).tag
    try:
        res = rt.run(
            SandboxSpec(
                name=f"{PROJECT}-oom",
                image=tag,
                command=["python", "-c", "b = bytearray(512 * 1024 * 1024); print('survived')"],
                network="none",
                memory_mb=64,
                timeout_s=60,
            )
        )
        assert res.oom_killed, res
        assert res.exit_code == 137 and "survived" not in res.logs_tail
        # host unaffected: the engine still answers and a normal sandbox still runs
        ok = rt.run(
            SandboxSpec(
                name=f"{PROJECT}-after",
                image=tag,
                command=["python", "-c", "print(1)"],
                network="none",
                memory_mb=128,
                timeout_s=60,
            )
        )
        assert ok.exit_code == 0 and not ok.oom_killed
    finally:
        rt.cleanup()


@needs_docker
def test_M12_T02_extra_timeout_is_enforced_and_reported() -> None:
    rt = DockerRuntime(PROJECT)
    tag = images.build_target(load_registry().get("sdlc-pipeline")).tag
    try:
        res = rt.run(
            SandboxSpec(
                name=f"{PROJECT}-slow",
                image=tag,
                command=["sleep", "60"],
                network="none",
                timeout_s=3,
            )
        )
        assert res.timed_out and res.exit_code is None
    finally:
        rt.cleanup()
