#!/usr/bin/env python3
"""Package the four BOS source snapshots as one release bundle the host can build (D58). No AWS call.

    python scripts/release.py              build .release/<id>/ and print the id (last line)
    python scripts/release.py --list       show the source folders it would use, and stop

A release is content-addressed: r-<UTC date>-<first 8 hex of the SHA-256 of its checksums>. The same source gives
the same id, so a redeploy of unchanged code is recognisable. Output (gitignored):
    .release/<id>/<repo>.tar.gz     bos-v1.5, BOS-SalesOps, bos-brain-v1.5, bos-memory-v1.5
    .release/<id>/SHA256SUMS        what the host checks before unpacking
    .release/<id>/manifest.json     versions (from VERSIONS.txt), file counts, sizes, checksums: no source, safe to commit

Source folders, each overridable in .env: BOS_V15_DIR (default: the bos-v1.5 repo this project sits in),
BOS_SALESOPS_DIR, BOS_BRAIN_DIR, BOS_MEMORY_DIR (default: the read-only snapshots three levels up, beside
VERSIONS.txt). Left out of every bundle: git data, caches, virtualenvs, node_modules, .env files, keys. bos-v1.5 ships
only the original repo's top-level entries (an allowlist), never this project, evidence, documents or anything else
copied into the folder.
The bundles hold internal TechJays source: they go only to your sandbox's private, encrypted artifacts bucket.
Standard library only.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
BOS_REPO = PROJECT.parent
SNAPSHOTS = BOS_REPO.parents[1]  # Program Plan/: the folder holding the snapshots and VERSIONS.txt

REPOS = {  # repo -> (env var, default folder, a file that must exist: the build context compose uses)
    "bos-v1.5": ("BOS_V15_DIR", BOS_REPO, "docker-compose.server.yml"),
    "BOS-SalesOps": ("BOS_SALESOPS_DIR", SNAPSHOTS / "BOS-SalesOps", "src/Dockerfile"),
    "bos-brain-v1.5": ("BOS_BRAIN_DIR", SNAPSHOTS / "bos-brain-v1.5", "engines/Dockerfile"),
    "bos-memory-v1.5": ("BOS_MEMORY_DIR", SNAPSHOTS / "bos-memory-v1.5", "Dockerfile"),
}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
             ".terraform", ".plans", ".release", ".idea", ".vscode", ".claude"}
# bos-v1.5 ships only BOS's own top-level entries (the original repo's), an allowlist: anything else that lands in the
# repo folder (this project, evidence, documents, other projects copied in) can never reach a bundle by accident.
BOS_REPO_INCLUDE = {"BOOTCAMP.md", "CLAUDE.md", "MORNING-SUMMARY.md", "NEEDS-APPROVAL.md", "README.md", ".env.example",
                    ".gitignore", ".gitleaksignore", ".python-version", "deploy", "docker", "docker-compose.server.yml",
                    "docker-compose.yml", "docs", "env", "fixtures", "overnight", "policy", "pyproject.toml", "reps.yaml",
                    "scripts", "tests", "uv.lock"}
SKIP_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".docx", ".pyc", ".tfstate", ".tfplan"}
FIXED_MTIME = 946684800  # 1 Jan 2000: reproducible archives, and after 1980 so Python wheel builds accept the files
AWS_KEY = re.compile(rb"\b(AKIA|ASIA)[0-9A-Z]{16}\b")


def source_dir(repo: str) -> Path:
    var, default, _ = REPOS[repo]
    value = os.environ.get(var)
    return (PROJECT / value).resolve() if value and not Path(value).is_absolute() else Path(value or default).resolve()


def skipped(rel: Path, repo: str) -> bool:
    parts = rel.parts
    if any(p in SKIP_DIRS for p in parts):
        return True
    if repo == "bos-v1.5" and parts[0] not in BOS_REPO_INCLUDE:
        return True
    name = rel.name
    if name == ".env" or (name.startswith(".env.") and not name.endswith(".example")):
        return True
    if repo == "bos-v1.5" and len(parts) == 2 and parts[0] == "env" and name.endswith(".env"):
        return True  # env/<service>.env: written on the host by env-from-ssm.py, never shipped
    return rel.suffix in SKIP_SUFFIXES


def versions() -> dict[str, dict[str, str]]:
    path = SNAPSHOTS / "VERSIONS.txt"
    found: dict[str, dict[str, str]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[0] in REPOS and re.fullmatch(r"[0-9a-f]{7,40}", parts[2]):
                found[parts[0]] = {"branch": parts[1], "commit": parts[2]}
    return found


def bundle(repo: str, src: Path, out: Path) -> dict[str, object]:
    files = sorted(p for p in src.rglob("*") if p.is_file() and not skipped(p.relative_to(src), repo))
    leaks = [str(p.relative_to(src)) for p in files if p.stat().st_size < 2_000_000 and AWS_KEY.search(p.read_bytes())]
    if leaks:
        raise SystemExit(f"{repo}: AWS access key pattern in {len(leaks)} file(s), e.g. {leaks[0]}: not packaged")
    raw = io.BytesIO()
    with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz, tarfile.open(fileobj=gz, mode="w") as tar:
        for path in files:
            info = tar.gettarinfo(str(path), arcname=path.relative_to(src).as_posix())
            info.mtime, info.uid, info.gid, info.uname, info.gname = FIXED_MTIME, 0, 0, "", ""
            info.mode = 0o755 if os.access(path, os.X_OK) and path.suffix in {".sh", ""} else 0o644
            with path.open("rb") as fh:
                tar.addfile(info, fh)
    data = raw.getvalue()
    (out / f"{repo}.tar.gz").write_bytes(data)
    return {"files": len(files), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main(argv: list[str]) -> int:
    dirs = {repo: source_dir(repo) for repo in REPOS}
    missing = [f"{repo} ({d})" for repo, d in dirs.items() if not (d / REPOS[repo][2]).is_file()]
    for repo, d in dirs.items():
        print(f"  {repo:<16} {d}")
    if missing:
        print(f"missing or incomplete source: {', '.join(missing)}. Set {', '.join(REPOS[r.split()[0]][0] for r in missing)} in .env",
              file=sys.stderr)
        return 1
    if "--list" in argv:
        return 0

    stage = PROJECT / ".release" / "_building"
    stage.mkdir(parents=True, exist_ok=True)
    for old in stage.iterdir():
        old.unlink()
    known = versions()
    repos = {}
    for repo, d in dirs.items():
        repos[repo] = {**known.get(repo, {}), **bundle(repo, d, stage)}
        print(f"  packed {repo:<16} {repos[repo]['files']:>5} files  {int(repos[repo]['bytes']) / 1e6:6.1f} MB")
    sums = "".join(f"{repos[r]['sha256']}  {r}.tar.gz\n" for r in REPOS)
    release = f"r-{datetime.now(UTC):%Y%m%d}-{hashlib.sha256(sums.encode()).hexdigest()[:8]}"
    (stage / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
    manifest = {"release": release, "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "repos": repos}
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    final = PROJECT / ".release" / release
    if final.exists():
        for old in final.iterdir():
            old.unlink()
        final.rmdir()
    stage.rename(final)
    print(f"release {release} in .release/{release}/")
    print(release)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
