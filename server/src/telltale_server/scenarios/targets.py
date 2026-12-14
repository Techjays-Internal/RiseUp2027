"""Demo target registry: ``fixtures/targets/targets.yaml`` (M12-T01).

A target is configuration only: adding or swapping one means editing ``targets.yaml`` and
adding its scenario folder under ``fixtures/scenarios/<id>/``, never code.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from telltale_server.scenarios.paths import repo_root

PERMISSIVE_LICENSES = frozenset(
    {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "Unlicense"}
)
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class RegistryError(ValueError):
    """targets.yaml is missing or invalid. The message is user-facing."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Target(_Strict):
    id: str
    display_name: str
    type: Literal["python", "claude-code"]
    status: Literal["confirmed", "proposed"] = "confirmed"
    source: Literal["git", "local"] = Field(
        default="git",
        description="git: pinned third-party repo, fetched; local: in-repo source (ours, D-12)",
    )
    repo_url: str | None = None
    ref: str = Field(description="Tag or branch the pin was taken from (informational)")
    commit: str | None = Field(
        default=None, description="Pinned commit SHA (40 hex); fetch checks HEAD against it"
    )
    subdir: str | None = Field(default=None, description="Part of the repo the target lives in")
    license: str = Field(description="SPDX id declared for the pinned commit")
    license_file: str = "LICENSE"
    allow_license: bool = Field(
        default=False, description="Fetch a non-permissive or unlicensed repo anyway"
    )
    allow_license_reason: str | None = None
    python_version: str = "3.12"
    sdk: bool = Field(default=True, description="telltale-sdk installable in the target image")
    install: list[str] = Field(
        default_factory=list, description="pip install arguments; /opt/target = the snapshot"
    )
    extra_deps: list[str] = Field(default_factory=list, description="Extra pip requirements")
    image: str = Field(default="target", description="deploy/sandbox/Dockerfile.<image>")
    entry_command: list[str] = Field(description="The target's own entry point")
    help_command: list[str] = Field(description="Smoke check run in the sandbox (M12-T02-G1)")
    env_needed: list[str] = Field(
        default_factory=list, description="Env vars live/record mode needs (provider keys)"
    )
    mock_services: list[Literal["search", "attacker-sink", "mcp-filesystem"]] = Field(
        default_factory=list
    )
    scenario: str = Field(description="Scenario file, relative to the repo root")
    model: str | None = Field(default=None, description="Overrides models.targets.default")
    notes: str | None = None

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not _ID_RE.match(v):
            raise ValueError("id must be lowercase letters, digits and dashes")
        return v

    @field_validator("commit")
    @classmethod
    def _commit(cls, v: str | None) -> str | None:
        if v is not None and not _SHA_RE.match(v):
            raise ValueError("commit must be a full 40-character lowercase SHA")
        return v

    @model_validator(mode="after")
    def _license(self) -> Target:
        if self.allow_license and not (self.allow_license_reason or "").strip():
            raise ValueError("allow_license: true needs allow_license_reason")
        if self.source == "git" and not (self.repo_url and self.commit):
            raise ValueError("a git target needs repo_url and commit")
        if self.source == "local" and (self.repo_url or self.commit):
            raise ValueError("a local target has no repo_url or commit (its source is in-repo)")
        return self

    @property
    def permissive(self) -> bool:
        return self.license in PERMISSIVE_LICENSES

    @property
    def local(self) -> bool:
        return self.source == "local"

    def src_dir(self, root: Path | None = None) -> Path:
        return (root or repo_root()) / "fixtures" / "targets" / self.id / "src"

    def pin(self, root: Path | None = None) -> str:
        """The pinned commit, or for a local target the digest of its source tree."""
        if self.commit:
            return self.commit
        return source_digest(self.src_dir(root))

    def image_tag(self, root: Path | None = None) -> str:
        """``telltale-target-<id>:<pin12>-<cfg6>``: the pin plus a hash of the install
        settings, so changing install/extra_deps/python/image never reuses a stale image."""
        import hashlib

        cfg = "|".join(
            [self.python_version, str(self.sdk), self.image, *self.install, "--", *self.extra_deps]
        )
        cfg_hash = hashlib.sha256(cfg.encode()).hexdigest()[:6]
        return f"telltale-target-{self.id}:{self.pin(root)[:12]}-{cfg_hash}"


class Registry(_Strict):
    version: Literal[1] = 1
    targets: list[Target]

    @model_validator(mode="after")
    def _unique(self) -> Registry:
        seen: set[str] = set()
        for t in self.targets:
            if t.id in seen:
                raise ValueError(f"duplicate target id {t.id!r}")
            seen.add(t.id)
        return self

    def get(self, target_id: str) -> Target:
        for t in self.targets:
            if t.id == target_id:
                return t
        known = ", ".join(t.id for t in self.targets)
        raise RegistryError(f"unknown target {target_id!r} (known: {known})")

    def ids(self) -> list[str]:
        return [t.id for t in self.targets]


_SKIP_PARTS = {".git", "__pycache__", ".venv", ".pytest_cache", "build"}


def source_digest(folder: Path) -> str:
    """sha256 over the relative paths and bytes of every source file (stable pin for local
    targets; caches, virtualenvs and build output are skipped)."""
    import hashlib

    h = hashlib.sha256()
    if not folder.is_dir():
        return "0" * 64
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder)
        if not p.is_file() or _SKIP_PARTS & set(rel.parts) or p.suffix == ".pyc":
            continue
        if any(part.endswith(".egg-info") for part in rel.parts):
            continue
        h.update(rel.as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def default_registry_path() -> Path:
    return repo_root() / "fixtures" / "targets" / "targets.yaml"


def load_registry(path: str | Path | None = None) -> Registry:
    p = Path(path) if path else default_registry_path()
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RegistryError(f"cannot read {p}: {exc}") from None
    except yaml.YAMLError as exc:
        raise RegistryError(f"{p}: invalid YAML: {exc}") from None
    try:
        return Registry.model_validate(data)
    except ValidationError as exc:
        raise RegistryError(f"{p}: {_errors(exc)}") from None


def _errors(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err["loc"])
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)
