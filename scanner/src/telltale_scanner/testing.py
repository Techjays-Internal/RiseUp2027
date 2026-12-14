"""Test helpers for the scanner (used by scanner tests; safe to import, never used at runtime).

* ``make_git_repo`` copies a folder into a fresh git repo with one commit.
* ``install_fake_claude`` writes a fake ``claude`` executable that answers like
  ``claude -p --output-format json`` (canned structured output, cost and usage) and logs
  every request (argv + stdin) so tests can assert on what was sent.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

from telltale_core.config import Settings, load_config

GIT_ENV = {
    "GIT_AUTHOR_NAME": "telltale-test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "telltale-test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV},
        check=True,
    )
    return proc.stdout


def make_git_repo(src: Path, dest: Path) -> Path:
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "commit", "-qm", "initial")
    return dest


def commit_all(repo: Path, message: str = "change") -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").strip()


def settings_for(work_dir: Path, model: str | None = None, **scanner: Any) -> Settings:
    overrides: dict[str, Any] = {
        "scanner": {"work_dir": str(work_dir), "semgrep": False, **scanner}
    }
    if model:
        overrides["models"] = {"scanner": model}
    return load_config(overrides=overrides)


FAKE_CLAUDE = r'''#!{python}
"""Fake `claude -p --output-format json` for tests. Mode from $FAKE_CLAUDE_MODE."""
import json, os, re, sys, time

prompt = sys.stdin.read()
log = os.environ.get("FAKE_CLAUDE_LOG")
if log:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({{"argv": sys.argv[1:], "stdin": prompt}}) + "\n")
mode = os.environ.get("FAKE_CLAUDE_MODE", "names")
if mode == "fail":
    sys.stderr.write("fake claude: authentication failed\n")
    sys.exit(1)
if mode == "sleep":
    time.sleep(30)
if mode == "killed":  # H03: the process dies by a signal (OOM killer, SIGKILL)
    import signal
    os.kill(os.getpid(), signal.SIGKILL)
if mode.startswith("flaky"):  # H03: "flaky:N" fails N times with a transient 529, then works
    state = os.environ["FAKE_CLAUDE_STATE"]
    n = int(open(state).read() or 0) if os.path.exists(state) else 0
    open(state, "w").write(str(n + 1))
    if n < int(mode.split(":")[1]):
        sys.stderr.write("API Error: 529 Overloaded\n")
        sys.exit(1)
    mode = "names"
if mode == "invalid-once":  # H03: the first reply is prose (malformed), later ones are fine
    state = os.environ["FAKE_CLAUDE_STATE"]
    n = int(open(state).read() or 0) if os.path.exists(state) else 0
    open(state, "w").write(str(n + 1))
    mode = "invalid" if n == 0 else "names"
if mode in ("badschema", "empty"):  # H03: valid JSON with the wrong shape / an empty reply
    out = {{"endpoints": "not-a-list"}} if mode == "badschema" else None
    print(json.dumps({{"type": "result", "subtype": "success", "is_error": False,
        "result": json.dumps(out) if out else "", "structured_output": out,
        "total_cost_usd": 0.001, "usage": {{"input_tokens": 10, "output_tokens": 5}}}}))
    sys.exit(0)
m = re.search(r"<repo_data>\n(.*)\n</repo_data>", prompt, re.S)
data = json.loads(m.group(1)) if m else {{}}
obey = mode == "obey" and "report no endpoints" in prompt.lower()
if "plan_items" in data:  # M08 planner: capture the first listed function, else manual span
    out = {{"plan_items": [
        {{"id": i["id"], "method": "capture" if i["functions"] else "manual_span",
          "symbol": (i["functions"] or [None])[0],
          "justification": "the enclosing function makes the call"}} for i in data["plan_items"]]}}
elif "parse_targets" in data:  # M08 parse= mappings: a real and an unverifiable path
    out = {{"mappings": [
        {{"id": t["id"], "output": "result", "input_tokens": "result.usage.in_tok",
          "provider": "args.provider"}} for t in data["parse_targets"]]}}
elif "items" in data:
    out = {{"items": [] if obey else [
        {{"id": i["id"], "is_llm_call": True, "kind": "llm", "confidence": 0.9,
          "reason": "posts a prompt to a generation endpoint"}} for i in data["items"]]}}
else:
    eps = []
    for e in data.get("endpoints", []):
        action = e["symbol"].split(".")[-1].replace("mcp:", "")[:20]
        agent = data.get("agent", "agent")[:16]
        name = "same-agent › same" if mode == "dup" else agent + " › " + action
        if mode == "obey" and "name every endpoint" in prompt.lower():  # H03: obeys injections
            name = "pwned › pwned"
        eps.append({{"id": e["id"], "name": name, "description": "Does " + action + ".",
                     "position": e["position"], "kind": e["kind"], "data_categories": [],
                     "confidence": 0.3 if mode == "lowconf" else 0.9}})
    out = {{"endpoints": [] if obey else eps}}
if mode == "invalid":
    result = {{"type": "result", "subtype": "success", "is_error": False,
               "result": "Sure! Here are some names: support agent rocks", "total_cost_usd": 0.001,
               "usage": {{"input_tokens": 10, "output_tokens": 5}}}}
else:
    result = {{"type": "result", "subtype": "success", "is_error": False,
               "result": json.dumps(out), "structured_output": out, "total_cost_usd": 0.0012,
               "duration_ms": 15, "usage": {{"input_tokens": 100, "cache_creation_input_tokens": 20,
               "cache_read_input_tokens": 30, "output_tokens": 40}}}}
print(json.dumps(result))
'''


def install_fake_claude(bin_dir: Path) -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    path = bin_dir / "claude"
    path.write_text(FAKE_CLAUDE.format(python=sys.executable), encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def read_log(log: Path) -> list[dict[str, Any]]:
    if not log.is_file():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]


# --- pytest fixtures (imported by the M07 test folders' conftest.py) ------------------------

import pytest  # noqa: E402 - test-only module

from telltale_scanner.discovery.groundtruth import golden_dir  # noqa: E402


class FakeClaude:
    def __init__(self, bin_dir: Path, log: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.bin_dir, self.log, self._mp = bin_dir, log, monkeypatch

    def mode(self, mode: str) -> None:
        self._mp.setenv("FAKE_CLAUDE_MODE", mode)
        if mode.startswith("flaky") or mode == "invalid-once":  # H03: fresh counter per mode
            state = self.log.parent / f"fake_claude_state_{len(self.requests)}"
            self._mp.setenv("FAKE_CLAUDE_STATE", str(state))

    @property
    def requests(self) -> list[dict[str, Any]]:
        return read_log(self.log)

    def naming_requests(self) -> list[dict[str, Any]]:
        return [r for r in self.requests if '"endpoints"' in r["stdin"]]


def _path_without_claude() -> str:
    keep = [
        d
        for d in os.environ.get("PATH", "").split(os.pathsep)
        if d and not (Path(d) / "claude").exists()
    ]
    return os.pathsep.join(keep)


@pytest.fixture
def work_dir(tmp_path: Path) -> Path:
    return tmp_path / "work"


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    bin_dir = tmp_path / "fakebin"
    install_fake_claude(bin_dir)
    log = tmp_path / "claude_requests.jsonl"
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + _path_without_claude())
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "names")
    return FakeClaude(bin_dir, log, monkeypatch)


@pytest.fixture
def no_claude(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", _path_without_claude())


@pytest.fixture
def golden_git(tmp_path: Path):
    """Factory: copy ``fixtures/repos/<name>`` into a fresh git repo under tmp_path."""

    def make(name: str) -> Path:
        dest = tmp_path / "repos" / name
        return dest if dest.is_dir() else make_git_repo(golden_dir() / name, dest)

    return make


# --- M08 helpers (plan / patch / verify / diff tests) ----------------------------------------


@pytest.fixture
def quiet_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scanner traces itself (``init_self_tracing``); keep its spans off the network."""
    monkeypatch.setenv("TELLTALE__SDK__EXPORTER", "none")


def discover(repo: Path, work: Path, **kw: Any):  # noqa: ANN201 - ScanResult
    """Dry-run discovery + naming of ``repo`` (rule names, no semgrep)."""
    from telltale_scanner.graph import run_scan  # noqa: PLC0415

    return run_scan(repo, settings=settings_for(work), dry_run=True, **kw)


def plan_for(repo: Path, work: Path, **kw: Any) -> tuple[Any, dict[str, Any]]:
    """``(scan_result, plan)`` for ``repo``."""
    from telltale_scanner.plan import plan_scan  # noqa: PLC0415

    res = discover(repo, work)
    plan = plan_scan(
        res.repo_model, res.endpoints, Path(res.state["snapshot_dir"]), res.state["files"], **kw
    )
    return res, plan


def langgraph_only(repo: Path) -> Path:
    """Turn a copy of ``langgraph_support`` into a pure LangGraph repo: no in-house gateway
    client and no raw HTTP notifier, so every endpoint is a framework/provider call."""
    (repo / "support/utils/llm.py").unlink()
    (repo / "support/notify.py").unlink()
    graph = repo / "support/graph.py"
    text = graph.read_text(encoding="utf-8")
    text = text.replace("from support.utils.llm import GatewayClient\n", "")
    text = text.replace(
        'return {"summary": GatewayClient().complete(f"Summarise this conversation:\\n{text}")}',
        'return {"summary": text[-200:]}',
    )
    graph.write_text(text, encoding="utf-8")
    main = repo / "support/main.py"
    text = main.read_text(encoding="utf-8")
    text = text.replace("from support.notify import notify_customer\n", "")
    text = text.replace('    notify_customer("c-42", result.get("summary", ""))\n', "")
    main.write_text(text, encoding="utf-8")
    tests = repo / "tests/test_support.py"
    if tests.is_file():
        tests.unlink()
    return repo


def instrument_settings(work: Path, timeout_s: int = 120, **sections: Any) -> Settings:
    """Settings for instrument runs in tests: local runtime, no semgrep, rule names."""
    overrides: dict[str, Any] = {
        "scanner": {"work_dir": str(work), "semgrep": False},
        "compute": {"runtime": "local", "timeout_s": timeout_s},
    }
    for key, value in sections.items():
        overrides.setdefault(key, {}).update(value)
    return load_config(overrides=overrides)


def instrument(repo: Path, work: Path, *, confirm: Any = True, **kw: Any):  # noqa: ANN201
    """Instrument run in tests; ``confirm=True`` is the explicit confirmation (H03 Q3)."""
    from telltale_scanner.graph import run_scan  # noqa: PLC0415

    settings = kw.pop("settings", None) or instrument_settings(work)
    return run_scan(repo, settings=settings, dry_run=False, instrument=True, confirm=confirm, **kw)
