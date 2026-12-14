"""M07-T06: manifest writer, scan report and `telltale scan --dry-run`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from telltale_core.manifest import load_manifest
from telltale_core.models import ScanReport
from telltale_scanner.discovery.groundtruth import golden_repos, load_ground_truth
from telltale_scanner.graph import run_scan
from telltale_scanner.testing import git, settings_for


def _cli(*args: str, cwd: Path, work_dir: Path, model: str | None = None):
    env = {
        **os.environ,
        "TELLTALE__SCANNER__WORK_DIR": str(work_dir),
        "TELLTALE__SCANNER__SEMGREP": "false",
    }
    if model:
        env["TELLTALE__MODELS__SCANNER"] = model
    return subprocess.run(
        [sys.executable, "-m", "telltale_cli.main", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )


def test_M07_T06_G1_dry_run_matches_ground_truth(
    golden_git, work_dir: Path, tmp_path: Path, fake_claude
) -> None:
    for root in golden_repos():
        gt = load_ground_truth(root)
        repo = golden_git(root.name)
        out = _cli(
            "scan",
            "--dry-run",
            str(repo),
            cwd=tmp_path,
            work_dir=work_dir,
            model="claude-code/fake",
        )
        assert out.returncode == 0, out.stderr
        text = out.stdout
        assert f"endpoints ({len(gt['endpoints'])}):" in text, root.name
        assert f"session source: {gt['session_source']}" in text
        report = run_scan(repo, settings=settings_for(work_dir, model="claude-code/fake"))
        rows = {(e["file"], e["symbol"]): e for e in report.endpoints}
        for g in gt["endpoints"]:
            e = rows[(g["file"], g["symbol"])]
            assert (e["kind"], e["position"]) == (g["kind"], g["position"]), (root.name, g)
            line = next(ln for ln in text.splitlines() if ln.strip().startswith(e["id"]))
            assert g["position"] in line and g["kind"] in line and e["name"] in line
            for cat in g.get("data_categories", []):
                assert cat in e["data_categories"]
        gap_files = {g.split(" in ", 1)[1].split(" ", 1)[0] for g in report.repo_model["gaps"]}
        assert gap_files == set(gt["gaps"]), root.name
        assert {s["type"] for s in report.repo_model["secrets"]} == {
            s["type"] for s in gt["secrets"]
        }
        assert {m["symbol"] for m in report.repo_model["mcp_servers"]} == set(gt["mcp_servers"])


def test_M07_T06_G2_manifest_written_validates(golden_git, work_dir: Path) -> None:
    repo = golden_git("langgraph_support")
    result = run_scan(
        repo, settings=settings_for(work_dir), dry_run=False, write_manifest_file=True
    )
    manifest = load_manifest(repo / "telltale.yaml")
    assert manifest.repo == "support-agent" and manifest.session.source == "langgraph.thread_id"
    assert len(manifest.endpoints) == 6
    by = {e.location.symbol: e for e in manifest.endpoints}
    orders = by["search_orders"]
    assert orders.sensors == ["secret_leak", "prompt_injection", "loop_detector"]
    assert "customer_id" in orders.data_categories and orders.code_hash
    assert by["plan_reply"].sensors == ["token_counter", "secret_leak", "self_admitted_error"]
    assert result.manifest.model_dump() == manifest.model_dump()


def test_manifest_keeps_comments_and_extra_fields(golden_git, work_dir: Path) -> None:
    repo = golden_git("raw_openai")
    run_scan(repo, settings=settings_for(work_dir), dry_run=False, write_manifest_file=True)
    path = repo / "telltale.yaml"
    text = (
        path.read_text()
        .replace("repo: weather-agent", "# owned by the weather team\nrepo: weather-agent", 1)
        .replace("polling_tools: []", "polling_tools: [get_weather]")
    )
    path.write_text(text)
    run_scan(repo, settings=settings_for(work_dir), dry_run=False, write_manifest_file=True)
    after = path.read_text()
    assert "# owned by the weather team" in after
    assert load_manifest(path).polling_tools == ["get_weather"]


def test_M07_T06_B1_dry_run_never_modifies_files(golden_git, work_dir: Path) -> None:
    repo = golden_git("langgraph_support")
    before = git(repo, "status", "--porcelain", "--ignored")
    # cwd = the repo itself and a relative work dir inside it: the guard must move it out
    out = _cli("scan", "--dry-run", ".", cwd=repo, work_dir=Path("data/scanner"))
    assert out.returncode == 0, out.stderr
    assert git(repo, "status", "--porcelain", "--ignored") == before == ""
    assert not (repo / "telltale.yaml").exists() and not (repo / "data").exists()


def test_scan_report_json(golden_git, work_dir: Path, tmp_path: Path) -> None:
    repo = golden_git("langgraph_support")
    dest = tmp_path / "report.json"
    out = _cli(
        "scan",
        "--dry-run",
        str(repo),
        "--report",
        str(dest),
        "--json",
        cwd=tmp_path,
        work_dir=work_dir,
    )
    assert out.returncode == 0, out.stderr
    report = ScanReport.model_validate_json(dest.read_text())
    assert report.type == "full" and report.status == "succeeded" and len(report.endpoints) == 6
    assert report.repo_id == "support-agent" and len(report.commit_sha) == 40
    assert ScanReport.model_validate(json.loads(out.stdout)).scan_id == report.scan_id
    stored = work_dir / "reports" / f"{report.scan_id}.json"
    assert stored.is_file()  # M09 consumes reports from storage


def test_full_scan_and_diff_implemented(tmp_path: Path, work_dir: Path) -> None:
    # Updated by M08 (planned obsolescence per M07-D8, orchestrator approval 2026-12-06): full
    # and diff scans exist now, so a non-repo path is a normal error, not "not implemented".
    out = _cli("scan", str(tmp_path), cwd=tmp_path, work_dir=work_dir)
    assert out.returncode == 1 and "not a git repository" in out.stderr
    out = _cli("scan", "--dry-run", "--diff", str(tmp_path), cwd=tmp_path, work_dir=work_dir)
    assert out.returncode == 1 and "not a git repository" in out.stderr


def test_cli_errors_are_clear(tmp_path: Path, work_dir: Path) -> None:
    out = _cli("scan", "--dry-run", str(tmp_path), cwd=tmp_path, work_dir=work_dir)
    assert out.returncode == 1 and "not a git repository" in out.stderr
