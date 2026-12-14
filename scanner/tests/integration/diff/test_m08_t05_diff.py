"""M08-T05: diff scans (repo updates), post-commit hook and `telltale scan --diff`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from telltale_core.manifest import load_manifest
from telltale_scanner.diff.diffscan import run_diff_scan
from telltale_scanner.diff.hook import BEGIN, install_hook
from telltale_scanner.patch.publish import read_history, read_state
from telltale_scanner.testing import commit_all, git, instrument, instrument_settings
from telltale_scanner.writer import MANIFEST_FILE

pytestmark = pytest.mark.usefixtures("quiet_sdk")

REFUNDS = '''"""Refund tool."""

import requests

REFUND_API = "https://payments.internal/api/refunds"


def refund_order(order_id: str, amount: float) -> dict:
    resp = requests.post(REFUND_API, json={"order": order_id, "amount": amount}, timeout=30)
    return resp.json()
'''


def _settings(work: Path, model: str | None = None):  # noqa: ANN202
    extra = {"models": {"scanner": model}} if model else {}
    return instrument_settings(work, **extra)


@pytest.fixture
def merged(golden_git, work_dir: Path, no_claude):  # noqa: ANN001, ANN201
    """custom_loop, instrumented by a full scan and the branch merged (fast-forward)."""
    repo = golden_git("custom_loop")
    res = instrument(repo, work_dir, settings=_settings(work_dir))
    assert res.report.status == "succeeded"
    git(repo, "merge", "-q", "--ff-only", res.report.branch)
    return repo


def _edit(repo: Path, rel: str, old: str, new: str) -> None:
    p = repo / rel
    text = p.read_text(encoding="utf-8")
    assert old in text, (rel, old)
    p.write_text(text.replace(old, new), encoding="utf-8")


def _ids(repo: Path) -> dict[str, str]:
    m = load_manifest(repo / MANIFEST_FILE)
    return {f"{e.location.file}:{e.location.symbol}": e.id for e in m.endpoints if e.location}


def _branch_manifest(repo: Path, branch: str, tmp: Path):  # noqa: ANN202
    (tmp / "branch.yaml").write_text(git(repo, "show", f"{branch}:{MANIFEST_FILE}"))
    return load_manifest(tmp / "branch.yaml")


def _changes(res, kind: str) -> list[dict]:  # noqa: ANN001
    return [c for c in res.state.get("diff_changes", []) if c["change"] == kind]


def _add_refund_tool(repo: Path) -> None:
    """A new tool: its module plus registration in the loop's tool table."""
    (repo / "taskrunner/refunds.py").write_text(REFUNDS, encoding="utf-8")
    _edit(
        repo,
        "taskrunner/loop.py",
        "from taskrunner.notes import write_note\n",
        "from taskrunner.notes import write_note\nfrom taskrunner.refunds import refund_order\n",
    )
    _edit(
        repo,
        "taskrunner/loop.py",
        'TOOLS = {"write_note": write_note}',
        'TOOLS = {"write_note": write_note, "refund_order": refund_order}',
    )


def test_M08_T05_G1_new_tool_function_named_and_decorated(merged, work_dir, tmp_path) -> None:
    _add_refund_tool(merged)
    commit_all(merged, "add refund tool")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    assert res.plan.action == "diff"
    assert res.plan.context.changed == ["taskrunner/loop.py", "taskrunner/refunds.py"]
    added = _changes(res, "added")
    assert len(added) == 1 and added[0]["location"]["symbol"] == "refund_order"
    assert added[0]["name"]  # named
    ep_id = added[0]["endpoint_id"]
    assert res.report.type == "diff" and res.report.status == "succeeded"
    assert res.report.verify is not None and res.report.verify.passed
    branch = res.report.branch
    src = git(merged, "show", f"{branch}:taskrunner/refunds.py")
    m = _branch_manifest(merged, branch, tmp_path)
    ep = m.endpoint(ep_id)
    assert ep is not None and ep.layer == "L3"
    assert f'@telltale.capture(endpoint="{ep_id}", kind="{ep.kind}")' in src
    assert len([e for e in m.endpoints if e.status == "active"]) == 4  # 3 kept + 1 new
    assert read_state(merged)["last_scanned_sha"] == git(merged, "rev-parse", "HEAD").strip()


def test_M08_T05_G2_edited_tool_body_same_id_new_hash_renamed(
    golden_git, work_dir, tmp_path, fake_claude
) -> None:
    repo = golden_git("custom_loop")
    model = "claude-code/haiku"
    res = instrument(repo, work_dir, settings=_settings(work_dir, model))
    git(repo, "merge", "-q", "--ff-only", res.report.branch)
    before = load_manifest(repo / MANIFEST_FILE)
    note = next(e for e in before.endpoints if e.location and e.location.symbol == "write_note")
    assert note.name_source == "llm"
    _edit(
        repo,
        "taskrunner/notes.py",
        "    NOTES_DIR.mkdir(exist_ok=True)\n",
        "    NOTES_DIR.mkdir(parents=True, exist_ok=True)\n",
    )
    commit_all(repo, "edit write_note body")
    n_before = len(fake_claude.naming_requests())
    res = run_diff_scan(repo, settings=_settings(work_dir / "d", model), confirm=True)
    changed = _changes(res, "code_changed")
    assert [c["endpoint_id"] for c in changed] == [note.id]  # same ID
    c = changed[0]
    assert c["old_hash"] == note.code_hash and c["new_hash"] != note.code_hash
    assert c["renamed"] is True  # not locked → the namer named it again
    renaming = fake_claude.naming_requests()[n_before:]
    assert any(note.id in r["stdin"] for r in renaming)
    m = _branch_manifest(repo, res.report.branch, tmp_path)
    assert m.endpoint(note.id).code_hash == c["new_hash"]


def test_M08_T05_G2_extra_locked_name_kept(merged, work_dir, tmp_path) -> None:
    m = load_manifest(merged / MANIFEST_FILE)
    note = next(e for e in m.endpoints if e.location and e.location.symbol == "write_note")
    _edit(merged, MANIFEST_FILE, f"  name: {note.name}\n", "  name: notes › save note\n")
    text = (merged / MANIFEST_FILE).read_text()
    head, _, tail = text.partition(f"- id: {note.id}\n")
    tail = tail.replace("  name_locked: false\n", "  name_locked: true\n", 1)
    (merged / MANIFEST_FILE).write_text(f"{head}- id: {note.id}\n{tail}")
    _edit(
        merged,
        "taskrunner/notes.py",
        "    NOTES_DIR.mkdir(exist_ok=True)\n",
        "    NOTES_DIR.mkdir(parents=True, exist_ok=True)\n",
    )
    commit_all(merged, "lock name, edit body")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    c = _changes(res, "code_changed")[0]
    assert c["endpoint_id"] == note.id and c["renamed"] is False
    assert _branch_manifest(merged, res.report.branch, tmp_path).endpoint(note.id).name == (
        "notes › save note"
    )


def test_M08_T05_G3_renamed_function_keeps_id_with_history(merged, work_dir, tmp_path) -> None:
    old_id = _ids(merged)["taskrunner/notes.py:write_note"]
    _edit(merged, "taskrunner/notes.py", "def write_note(", "def save_note(")
    _edit(
        merged,
        "taskrunner/loop.py",
        "from taskrunner.notes import write_note",
        "from taskrunner.notes import save_note as write_note",
    )
    commit_all(merged, "rename write_note → save_note")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    renamed = _changes(res, "renamed")
    assert len(renamed) == 1
    r = renamed[0]
    assert r["endpoint_id"] == old_id
    assert r["old_location"]["symbol"] == "write_note" and r["location"]["symbol"] == "save_note"
    assert r["new_id_would_be"] != old_id
    assert _changes(res, "removed") == [] and _changes(res, "added") == []
    history = read_history(merged)
    assert any(h["change"] == "renamed" and h["endpoint_id"] == old_id for h in history)
    m = _branch_manifest(merged, res.report.branch, tmp_path)
    ep = m.endpoint(old_id)
    assert ep.location.symbol == "save_note" and ep.status == "active"


def test_M08_T05_G3_extra_rename_matched_by_code_similarity(golden_git, work_dir, no_claude):
    """Without a decorator to read the ID from (instrument branch not merged), the renamed
    function is matched to the vanished endpoint by its body."""
    repo = golden_git("custom_loop")
    res = instrument(repo, work_dir, settings=_settings(work_dir))
    ids = {e.location.symbol: e.id for e in res.manifest.endpoints if e.location}
    _edit(repo, "taskrunner/notes.py", "def write_note(", "def store_note(")
    _edit(
        repo,
        "taskrunner/loop.py",
        "from taskrunner.notes import write_note",
        "from taskrunner.notes import store_note as write_note",
    )
    commit_all(repo, "rename")
    d = run_diff_scan(repo, settings=_settings(work_dir / "d"), confirm=True)
    r = _changes(d, "renamed")
    assert r and r[0]["endpoint_id"] == ids["write_note"]
    assert r[0]["matched_by"].startswith("code similarity")
    src = git(repo, "show", f"{d.report.branch}:taskrunner/notes.py")
    assert f'@telltale.capture(endpoint="{ids["write_note"]}"' in src


def test_M08_T05_G4_deleted_tool_endpoint_removed(merged, work_dir, tmp_path) -> None:
    note_id = _ids(merged)["taskrunner/notes.py:write_note"]
    (merged / "taskrunner/notes.py").unlink()
    _edit(merged, "taskrunner/loop.py", "from taskrunner.notes import write_note\n", "")
    _edit(merged, "taskrunner/loop.py", 'TOOLS = {"write_note": write_note}', "TOOLS = {}")
    (merged / "tests/test_loop.py").write_text(
        (merged / "tests/test_loop.py").read_text().split("def test_loop_writes_note")[0]
        + "def test_fallback_only():\n    assert True\n"
    )
    commit_all(merged, "drop the note tool")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    assert res.plan.context.deleted == ["taskrunner/notes.py"]
    removed = _changes(res, "removed")
    assert [c["endpoint_id"] for c in removed] == [note_id]
    m = _branch_manifest(merged, res.report.branch, tmp_path)
    assert m.endpoint(note_id).status == "removed"
    assert sum(e.status == "active" for e in m.endpoints) == 2


def test_M08_T05_B1_removed_decorator_raises_regression_alert(merged, work_dir) -> None:
    note_id = _ids(merged)["taskrunner/notes.py:write_note"]
    text = (merged / "taskrunner/notes.py").read_text()
    lines = [ln for ln in text.splitlines(keepends=True) if "@telltale.capture" not in ln]
    (merged / "taskrunner/notes.py").write_text("".join(lines))
    commit_all(merged, "remove the decorator")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    alerts = res.report.regression_alerts
    assert (
        len(alerts) == 1 and "taskrunner/notes.py:write_note" in alerts[0] and note_id in alerts[0]
    )
    assert _changes(res, "regression")[0]["endpoint_id"] == note_id
    # alert only: the scanner does not silently put the decorator back
    steps = res.state["plan"]["steps"]
    assert not any(s.get("endpoint_id") == note_id for s in steps)


def test_M08_T05_B2_dependency_change_triggers_full_scan(merged, work_dir) -> None:
    _edit(merged, "pyproject.toml", '"requests>=2.32"', '"requests>=2.32", "crewai>=0.80"')
    commit_all(merged, "add crewai")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    assert res.plan.action == "full"
    assert "pyproject.toml" in res.plan.reason
    assert res.report.type == "full"


def test_M08_T05_B2_extra_telltale_only_dependency_change_is_not_a_trigger(
    merged, work_dir
) -> None:
    """The merged instrument commit itself added telltale-sdk: not a reason for a full scan,
    and the diff base is that merged commit."""
    (merged / "README.md").write_text("docs\n")
    commit_all(merged, "docs")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    assert res.plan.action == "no_change"
    assert res.plan.reason == "1 file(s) changed, no Python code"


def test_M08_T05_B3_docs_only_commit_no_change_under_10s(merged, work_dir) -> None:
    (merged / "README.md").write_text("# task-runner\n\nNew docs.\n")
    (merged / "docs").mkdir()
    (merged / "docs/usage.md").write_text("usage\n")
    commit_all(merged, "docs only")
    t0 = time.monotonic()
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    elapsed = time.monotonic() - t0
    assert res.plan.action == "no_change" and res.report.status == "no_change"
    assert elapsed < 10, elapsed
    assert read_state(merged)["last_scanned_sha"] == git(merged, "rev-parse", "HEAD").strip()


def test_M08_T05_B4_changed_helper_rescans_its_importers(merged, work_dir) -> None:
    _edit(merged, "taskrunner/fallback.py", "timeout=60", "timeout=90")
    commit_all(merged, "helper tweak")
    res = run_diff_scan(merged, settings=_settings(work_dir / "d"), confirm=True)
    ctx = res.plan.context
    assert ctx.changed == ["taskrunner/fallback.py"]
    assert "taskrunner/loop.py" in ctx.importers  # the agent loop imports the helper
    assert "taskrunner/loop.py" in res.state["files"]
    assert res.report.status in ("no_change", "succeeded")


def _cli(*args: str, work: Path) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "TELLTALE__SCANNER__WORK_DIR": str(work),
        "TELLTALE__SCANNER__SEMGREP": "false",
        "TELLTALE__COMPUTE__RUNTIME": "local",
        "TELLTALE__SDK__EXPORTER": "none",
        "TELLTALE__SERVER__PORT": "9",
    }
    return subprocess.run(
        [sys.executable, "-m", "telltale_cli.main", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=600,
    )


def test_M08_T05_extra_cli_diff_output_and_regression_exit(merged, work_dir) -> None:
    _add_refund_tool(merged)
    commit_all(merged, "add refund tool")
    out = _cli("scan", "--diff", "--dry-run", str(merged), work=work_dir / "c0")
    assert out.returncode == 0, out.stderr
    assert "diff: 2 files changed (+importers: 1)" in out.stdout
    assert "dry run: nothing patched" in out.stdout
    assert not list((merged / ".telltale" / "scans").glob("*.json"))[1:]  # nothing written
    out = _cli("scan", "--diff", "--yes", str(merged), work=work_dir / "c1")
    assert out.returncode == 0, out.stderr
    assert "diff: 2 files changed (+importers: 1)" in out.stdout
    assert "task-runner › refund_order → decorated, verified" in out.stdout
    assert "timeline: 2 scans recorded" in out.stdout
    text = (merged / "taskrunner/notes.py").read_text()
    (merged / "taskrunner/notes.py").write_text(
        "".join(ln for ln in text.splitlines(True) if "@telltale.capture" not in ln)
    )
    commit_all(merged, "drop decorator")
    out = _cli("scan", "--diff", "--yes", str(merged), work=work_dir / "c2")
    assert out.returncode == 4 and "REGRESSION: @telltale.capture removed" in out.stdout


def test_M08_T05_extra_install_hook_runs_diff_scan_in_background(merged, work_dir) -> None:
    hook = install_hook(merged)
    assert hook.read_text().count(BEGIN) == 1 and os.access(hook, os.X_OK)
    install_hook(merged)  # idempotent
    assert hook.read_text().count(BEGIN) == 1
    env_hook = hook.read_text()
    assert "scan --diff" in env_hook and "nohup" in env_hook and "&" in env_hook
    (merged / "README.md").write_text("hooked\n")
    git(merged, "add", "-A")
    t0 = time.monotonic()
    subprocess.run(
        [
            "git",
            "-C",
            str(merged),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@x",
            "commit",
            "-qm",
            "docs",
        ],
        check=True,
        env={
            **os.environ,
            "TELLTALE__SCANNER__WORK_DIR": str(work_dir / "h"),
            "TELLTALE__SDK__EXPORTER": "none",
            "TELLTALE__SERVER__PORT": "9",
        },
    )
    assert time.monotonic() - t0 < 3  # the commit does not wait on the scan
    log = merged / ".telltale" / "hook.log"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline and "diff: no change" not in (
        log.read_text() if log.is_file() else ""
    ):
        time.sleep(0.5)
    assert "diff: no change" in log.read_text()
    assert (
        json.loads((merged / ".telltale/state.json").read_text())["last_scanned_sha"]
        == git(merged, "rev-parse", "HEAD").strip()
    )
