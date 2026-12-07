"""M12-T02 (unit): runtime selection, docker run arguments (caps, network, mounts), the local
runtime, and image tags. No Docker needed."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from telltale_core.backends import ComputeRuntime, SandboxSpec
from telltale_core.config import load_config
from telltale_server.sandbox import images, runtime
from telltale_server.sandbox.runtime import DockerRuntime, LocalRuntime, get_runtime


@pytest.fixture
def fake_docker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runtime, "_docker_bin", lambda: "/usr/bin/docker")


def test_M12_T02_extra_runtime_chosen_by_config(fake_docker: None) -> None:
    rt = get_runtime(load_config(overrides={"compute": {"runtime": "docker", "cpus": 1.5}}))
    assert isinstance(rt, DockerRuntime) and rt.default_cpus == 1.5
    assert isinstance(rt, ComputeRuntime)
    local = get_runtime(load_config(overrides={"compute": {"runtime": "local"}}))
    assert isinstance(local, LocalRuntime) and isinstance(local, ComputeRuntime)


def test_M12_T02_extra_run_args_apply_caps_network_and_readonly_mounts(fake_docker, tmp_path):
    rt = DockerRuntime("tt", default_cpus=2.0, default_memory_mb=4096, default_timeout_s=600)
    spec = SandboxSpec(
        name="target",
        image="img:1",
        command=["python", "x.py"],
        env={"A": "1"},
        workdir="/workspace",
        mounts={str(tmp_path): "/scenario:ro", str(tmp_path / "w"): "/workspace"},
        network="tt-sandbox",
        network_aliases=["search"],
        memory_mb=256,
    )
    args = rt.run_args(spec)
    joined = " ".join(args)
    assert args[:2] == ["run", "-d"] and "--name tt-target" in joined
    assert "--label telltale.sandbox=tt" in joined
    assert "--network tt-sandbox" in joined and "--network-alias search" in joined
    assert "--cpus 2.0" in joined  # default cap
    assert "--memory 256m --memory-swap 256m" in joined  # spec cap, no swap past it
    assert "--pids-limit 512" in joined and "no-new-privileges" in joined
    assert f"{tmp_path.resolve()}:/scenario:ro" in joined
    assert f"{(tmp_path / 'w').resolve()}:/workspace" in joined
    assert args[-3:] == ["img:1", "python", "x.py"]


def test_M12_T02_extra_local_runtime_runs_and_times_out(tmp_path: Path) -> None:
    rt = LocalRuntime(default_timeout_s=30)
    h = rt.start(
        SandboxSpec(
            name="ok",
            image="-",
            command=[sys.executable, "-c", "print('hi')"],
            workdir=str(tmp_path),
        )
    )
    res = rt.wait(h)
    assert res.exit_code == 0 and "hi" in res.logs_tail
    slow = rt.start(
        SandboxSpec(
            name="slow",
            image="-",
            command=[sys.executable, "-c", "import time; time.sleep(30)"],
            timeout_s=1,
        )
    )
    res = rt.wait(slow)
    assert res.timed_out and res.exit_code is None
    rt.cleanup()


def test_M12_T02_extra_kubernetes_is_a_stub() -> None:
    with pytest.raises(NotImplementedError):
        runtime.KubernetesRuntime()


def test_M12_T02_extra_mocks_image_tag_follows_mocks_source() -> None:
    tag = images.mocks_tag()
    assert tag.startswith(images.MOCKS_REPO + ":") and len(tag.split(":")[1]) == 12
    assert images.base_tag("3.12", True) == "telltale-sandbox-base:py3.12"


def test_M12_T02_extra_stack_caps_and_timeout_come_from_config(
    fake_docker: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from telltale_server.sandbox.stack import SandboxStack

    monkeypatch.setenv("TELLTALE__COMPUTE__MEMORY_MB", "1536")
    st = SandboxStack("tt", data=tmp_path / "d", pages=tmp_path / "p")
    assert st.rt.default_memory_mb == 1536
    assert st.rt.default_timeout_s == 600  # the 10-minute default
    assert st.rt.default_cpus == load_config().compute.cpus
