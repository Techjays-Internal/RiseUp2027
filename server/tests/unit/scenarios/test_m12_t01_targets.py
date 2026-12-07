"""M12-T01: target registry, pinned snapshots and license checks."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
import yaml

from telltale_server.scenarios.fetch import detect_license, fetch_all, fetch_target
from telltale_server.scenarios.targets import (
    Registry,
    RegistryError,
    Target,
    load_registry,
)

REPO = Path(__file__).resolve().parents[4]
MIT = (
    "MIT License\n\nCopyright (c) 2026 Test\n\nPermission is hereby granted, free of charge, "
    "to any person obtaining a copy of this software...\n"
)
GPL = "GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def make_repo(path: Path, license_text: str | None, name: str = "LICENSE") -> str:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.email", "t@example.invalid")
    _git(path, "config", "user.name", "t")
    (path / "agent.py").write_text("print('hi')\n")
    if license_text is not None:
        (path / name).write_text(license_text)
    _git(path, "add", ".")
    _git(path, "commit", "-q", "-m", "one")
    first = _git(path, "rev-parse", "HEAD")
    (path / "agent.py").write_text("print('two')\n")
    _git(path, "commit", "-q", "-am", "two")  # pin is NOT the tip: fetch must honour it
    return first


def target(tid: str, url: str, commit: str, **kw) -> Target:
    base = {
        "id": tid,
        "display_name": tid,
        "type": "python",
        "repo_url": url,
        "ref": "main",
        "commit": commit,
        "license": "MIT",
        "entry_command": ["python"],
        "help_command": ["python", "--version"],
        "scenario": f"fixtures/scenarios/{tid}/scenario.yaml",
    }
    base.update(kw)
    return Target.model_validate(base)


def test_M12_T01_G1_fetch_produces_snapshot_at_pinned_commit(tmp_path: Path) -> None:
    commit = make_repo(tmp_path / "remote", MIT)
    t = target("demo", (tmp_path / "remote").as_uri(), commit)
    res = fetch_target(t, tmp_path / "root")
    assert res.ok, res.error
    src = t.src_dir(tmp_path / "root")
    assert _git(src, "rev-parse", "HEAD") == commit  # hash check: the pin, not the tip
    assert (src / "agent.py").read_text() == "print('hi')\n"
    snap = (tmp_path / "root" / "fixtures/targets/demo/SNAPSHOT.md").read_text()
    assert commit in snap and "MIT" in snap
    # idempotent: a second fetch sees the pin and does not re-clone
    again = fetch_target(t, tmp_path / "root")
    assert again.ok and again.skipped


def test_M12_T01_G1_committed_snapshots_match_pins() -> None:
    """Every committed SNAPSHOT.md records the pinned commit; fetched sources are at it."""
    reg = load_registry()
    for t in reg.targets:
        snap = REPO / "fixtures/targets" / t.id / "SNAPSHOT.md"
        assert snap.is_file(), f"run scripts/fetch_targets.py ({t.id})"
        # local (in-repo) targets: the pin is the source digest; stale → re-run fetch_targets
        assert f"`{t.pin(REPO)}`" in snap.read_text(), f"{t.id}: run scripts/fetch_targets.py"
        src = t.src_dir(REPO)
        if (src / ".git").exists():
            assert _git(src, "rev-parse", "HEAD") == t.commit


def test_M12_T01_G2_schema_validates_all_entries() -> None:
    reg = load_registry()
    # DECISIONS.md D-12/D-13: MetaGPT and claude-quickstarts dropped; sdlc-pipeline is ours
    assert reg.ids() == ["sdlc-pipeline", "claude-code-bmad", "react-agent", "mini-swe-agent"]
    assert all(t.status == "confirmed" for t in reg.targets)
    for t in reg.targets:
        assert (REPO / t.scenario).parent.name == t.id
        if t.local:
            assert t.id == "sdlc-pipeline" and t.repo_url is None
            assert (t.src_dir(REPO) / t.license_file).is_file()
            assert "written for the telltale demo" in (
                (t.src_dir(REPO) / "README.md").read_text().lower()
            )
        else:
            assert t.permissive, t.id
            assert re.fullmatch(r"[0-9a-f]{40}", t.commit or "")
    licenses = (REPO / "fixtures/targets/LICENSES.md").read_text()
    for t in reg.targets:
        assert f"| {t.id} |" in licenses


def test_M12_T01_G2_schema_rejects_bad_entries(tmp_path: Path) -> None:
    good = yaml.safe_load((REPO / "fixtures/targets/targets.yaml").read_text())
    bad = dict(good)
    bad["targets"] = [dict(good["targets"][0], commit="v1.0")]
    p = tmp_path / "t.yaml"
    p.write_text(yaml.safe_dump(bad))
    with pytest.raises(RegistryError, match="commit"):
        load_registry(p)
    bad["targets"] = [good["targets"][0], good["targets"][0]]
    p.write_text(yaml.safe_dump(bad))
    with pytest.raises(RegistryError, match="duplicate"):
        load_registry(p)
    bad["targets"] = [dict(good["targets"][0], surprise=1)]
    p.write_text(yaml.safe_dump(bad))
    with pytest.raises(RegistryError, match="surprise"):
        load_registry(p)


def test_M12_T01_B1_non_permissive_license_refused_unless_allowed(tmp_path: Path) -> None:
    commit = make_repo(tmp_path / "gpl", GPL)
    url = (tmp_path / "gpl").as_uri()
    # declared permissive but the file says GPL: refused after the check, source removed
    t = target("gpl", url, commit)
    res = fetch_target(t, tmp_path / "root")
    assert not res.ok and "refused" in res.error and "allow_license" in res.error
    assert not t.src_dir(tmp_path / "root").exists()
    # declared non-permissive: refused before cloning
    res = fetch_target(target("gpl", url, commit, license="GPL-3.0"), tmp_path / "root")
    assert not res.ok and "not permissive" in res.error
    # override with a reason: fetched, verdict says why
    ok = target(
        "gpl", url, commit, license="GPL-3.0", allow_license=True,
        allow_license_reason="internal eval only, not distributed",
    )  # fmt: skip
    res = fetch_target(ok, tmp_path / "root")
    assert res.ok and "allowed by override: internal eval only" in res.verdict
    # override without a reason is a schema error
    with pytest.raises(ValueError, match="allow_license_reason"):
        target("gpl", url, commit, license="GPL-3.0", allow_license=True)


def test_M12_T01_B1_missing_license_refused(tmp_path: Path) -> None:
    commit = make_repo(tmp_path / "nolic", None)
    res = fetch_target(target("nolic", (tmp_path / "nolic").as_uri(), commit), tmp_path / "r")
    assert not res.ok and "refused" in res.error


def test_M12_T01_B2_unreachable_repo_clear_error_others_fetched(tmp_path: Path) -> None:
    commit = make_repo(tmp_path / "good", MIT)
    reg = Registry(
        targets=[
            target("broken", (tmp_path / "does-not-exist").as_uri(), "a" * 40),
            target("good", (tmp_path / "good").as_uri(), commit),
        ]
    )
    results = fetch_all(reg, root=tmp_path / "root")
    broken, good = results
    assert not broken.ok
    assert "broken: cannot fetch" in broken.error and "does-not-exist" in broken.error
    assert good.ok and good.commit == commit
    lic = (tmp_path / "root/fixtures/targets/LICENSES.md").read_text()
    assert "| broken |" in lic and "fetch failed" in lic and "| good |" in lic


def test_M12_T01_detect_license_texts() -> None:
    assert detect_license(MIT) == "MIT"
    assert detect_license("Apache License\nVersion 2.0, January 2004") == "Apache-2.0"
    assert detect_license(GPL) == "GPL"
    assert detect_license("All rights reserved.") is None


def test_M12_T01_G2_local_target_schema_and_snapshot(tmp_path: Path) -> None:
    """Extra (D-12): an in-repo target needs no repo/commit; its pin is the source digest."""
    base = {
        "id": "ours",
        "display_name": "ours",
        "type": "python",
        "source": "local",
        "ref": "in-repo",
        "license": "LicenseRef-Telltale",
        "license_file": "NOTICE.md",
        "entry_command": ["x"],
        "help_command": ["x", "--help"],
        "scenario": "fixtures/scenarios/ours/scenario.yaml",
    }
    t = Target.model_validate(base)
    root = tmp_path / "root"
    res = fetch_target(t, root)
    assert not res.ok and "missing" in res.error  # no source yet
    src = t.src_dir(root)
    src.mkdir(parents=True)
    (src / "agent.py").write_text("print(1)\n")
    res = fetch_target(t, root)
    assert not res.ok and "NOTICE.md" in res.error  # no notice file
    (src / "NOTICE.md").write_text("ours\n")
    res = fetch_target(t, root)
    assert res.ok and res.commit == t.pin(root) and len(res.commit) == 64
    snap = (root / "fixtures/targets/ours/SNAPSHOT.md").read_text()
    assert res.commit in snap and "written for the Telltale demo" in snap
    before = t.pin(root)
    (src / "agent.py").write_text("print(2)\n")
    assert t.pin(root) != before  # editing the source changes the pin
    assert t.image_tag(root).startswith(f"telltale-target-ours:{t.pin(root)[:12]}-")
    other = Target.model_validate({**base, "extra_deps": ["x"]})
    assert other.image_tag(root) != t.image_tag(root)  # install settings change the tag
    with pytest.raises(ValueError, match="no repo_url or commit"):
        Target.model_validate({**base, "repo_url": "https://example.invalid/x.git"})
    with pytest.raises(ValueError, match="needs repo_url and commit"):
        Target.model_validate({**base, "source": "git"})


def test_M12_T01_G1_sdlc_pipeline_own_suite_passes_offline() -> None:
    """Extra (D-12): the synthesized target's own test suite passes with no network."""
    import sys

    src = REPO / "fixtures/targets/sdlc-pipeline/src"
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=src,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert re.search(r"Ran \d+ tests", proc.stderr) and "OK" in proc.stderr
