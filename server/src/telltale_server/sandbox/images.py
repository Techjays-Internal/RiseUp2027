"""Build sandbox images from ``targets.yaml`` (M12-T02). Everything a target needs comes from
its registry entry, so adding a target needs no code here.

- ``telltale-sandbox-base:py<ver>[-nosdk]``: ``deploy/sandbox/Dockerfile.base``
- ``telltale-target-<id>:<commit12>``: ``deploy/sandbox/Dockerfile.<image>`` over the base
- ``telltale-sandbox-mocks:<sha12 of mocks.py>``: mock services
- ``telltale-proxy:dev``: the M02 proxy (same tag as docker compose)
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import structlog

from telltale_server.scenarios.paths import repo_root
from telltale_server.scenarios.targets import Target

log = structlog.get_logger(__name__)

MOCKS_REPO = "telltale-sandbox-mocks"
PROXY_IMAGE = "telltale-proxy:dev"
BUILD_TIMEOUT_S = 3600


class ImageBuildError(RuntimeError):
    pass


@dataclass
class BuiltImage:
    tag: str
    built: bool  # False = already present


def _docker() -> str:
    d = shutil.which("docker")
    if not d:
        raise ImageBuildError("docker CLI not found on PATH")
    return d


def image_exists(tag: str) -> bool:
    proc = subprocess.run(  # noqa: S603
        [_docker(), "image", "inspect", tag], capture_output=True, text=True
    )
    return proc.returncode == 0


def _build(tag: str, dockerfile: Path, context: Path, args: dict[str, str], force: bool) -> bool:
    if not force and image_exists(tag):
        return False
    cmd = [_docker(), "build", "-q", "-f", str(dockerfile), "-t", tag]
    for k, v in args.items():
        cmd += ["--build-arg", f"{k}={v}"]
    cmd.append(str(context))
    log.info("image.build", tag=tag, dockerfile=str(dockerfile))
    try:
        proc = subprocess.run(  # noqa: S603
            cmd, capture_output=True, text=True, timeout=BUILD_TIMEOUT_S
        )
    except subprocess.TimeoutExpired:
        raise ImageBuildError(f"{tag}: build timed out after {BUILD_TIMEOUT_S}s") from None
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout).strip().splitlines()[-30:])
        raise ImageBuildError(f"{tag}: docker build failed:\n{tail}")
    return True


def base_tag(python_version: str, sdk: bool) -> str:
    return f"telltale-sandbox-base:py{python_version}{'' if sdk else '-nosdk'}"


def build_base(python_version: str = "3.12", sdk: bool = True, force: bool = False) -> BuiltImage:
    root = repo_root()
    tag = base_tag(python_version, sdk)
    built = _build(
        tag,
        root / "deploy/sandbox/Dockerfile.base",
        root,
        {"PYTHON_VERSION": python_version, "WITH_SDK": "1" if sdk else "0"},
        force,
    )
    return BuiltImage(tag, built)


def build_target(target: Target, force: bool = False) -> BuiltImage:
    root = repo_root()
    if not (target.src_dir(root) / ".git").exists() and not target.src_dir(root).exists():
        raise ImageBuildError(
            f"{target.id}: source not fetched; run `uv run python scripts/fetch_targets.py "
            f"{target.id}`"
        )
    base = build_base(target.python_version, target.sdk, force=False)
    tag = target.image_tag(root)
    built = _build(
        tag,
        root / f"deploy/sandbox/Dockerfile.{target.image}",
        target.src_dir(root).parent,
        {
            "BASE": base.tag,
            "INSTALL": " ".join(target.install),
            "EXTRA_DEPS": " ".join(target.extra_deps),
        },
        force,
    )
    return BuiltImage(tag, built)


def mocks_tag() -> str:
    """Tag keyed by the content of ``mocks.py``, so an edited mock is never run stale."""
    import hashlib

    src = repo_root() / "server/src/telltale_server/sandbox/mocks.py"
    return f"{MOCKS_REPO}:{hashlib.sha256(src.read_bytes()).hexdigest()[:12]}"


def build_mocks(force: bool = False) -> BuiltImage:
    root = repo_root()
    ctx = root / "server/src/telltale_server/sandbox"
    tag = mocks_tag()
    return BuiltImage(tag, _build(tag, root / "deploy/sandbox/Dockerfile.mocks", ctx, {}, force))


def build_proxy(force: bool = False) -> BuiltImage:
    root = repo_root()
    return BuiltImage(
        PROXY_IMAGE, _build(PROXY_IMAGE, root / "bridges/proxy/Dockerfile", root, {}, force)
    )
