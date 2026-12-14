"""What demo jobs actually do (M13-T02/T03/T04): sandbox copies, the real scanner, scenario
runs and the hand-off of captured spans to this server.

Instrument (Python target): copy the target's pinned snapshot into a sandbox git repo
(``demo.work_dir/targets/<id>/<id>``), run the real scanner (M07/M08) on it with live node
progress, check out the instrument branch, store the scan and its endpoints, then load the
scenario's reviewed manifest (``fixtures/scenarios/<id>/telltale.yaml``): the scenario
harness applies that full patch when the agent runs (M12-D10), so its endpoints are what the
run's spans point at. In replay mode the scanner names endpoints with rules only (no LLM:
offline, free, deterministic); live mode uses ``models.scanner``.

Instrument (Claude Code target): seed the BMAD story repo in the sandbox and run M11's
installer there with **project scope only** (never the user's ``~/.claude``).

Run: the scenario runs through M12's runner (replay = committed cassette / recorded hooks;
live = real provider or the host's Claude Code). Every OTLP export the run's collector
receives is forwarded to this server's ingest while the agent runs, so findings appear live.
Each run gets its own session ids (``<scenario session>-<job suffix>``): a rerun never mixes
with an earlier run, and the same replay gives the same findings (T03-G2).
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog

from telltale_core.config import Settings
from telltale_server.demo.jobs import DemoJobError, JobContext, Mode
from telltale_server.demo.scan_progress import INSTRUMENT_STEPS, scan_progress
from telltale_server.scenarios.paths import repo_root
from telltale_server.scenarios.scenario import Scenario, ScenarioError, load_for_target
from telltale_server.scenarios.targets import Registry, Target

log = structlog.get_logger(__name__)

STATE_FILE = "state.json"
DIFF_LIMIT = 200_000
DEMO_CONFIRM = "demo: auto-confirmed (the commit goes on the sandbox copy of the target)"
CLAUDE_STEPS = ("snapshot", "install", "verify")
RUN_STEPS = ("sandbox", "agent", "findings")
ATTACKER_URL = "http://attacker-sink:8082/collect"  # the sandbox network's attacker sink
_COPY_IGNORE = shutil.ignore_patterns(
    ".git", ".venv", "__pycache__", "*.pyc", "*.egg-info", ".pytest_cache", ".telltale",
    "node_modules", ".ruff_cache", "build", "dist",
)  # fmt: skip
GIT_ID = ["-c", "user.name=Telltale demo", "-c", "user.email=demo@telltale.invalid"]
GIT_SAFE = ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def docker_available(timeout_s: float = 10.0) -> bool:
    if not shutil.which("docker"):
        return False
    try:
        return (
            subprocess.run(["docker", "info"], capture_output=True, timeout=timeout_s).returncode
            == 0
        )
    except (OSError, subprocess.TimeoutExpired):
        return False


def git(repo: Path, *args: str, check: bool = True) -> str:
    proc = subprocess.run(  # noqa: S603
        ["git", *GIT_ID, *GIT_SAFE, *args],  # noqa: S607
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if check and proc.returncode != 0:
        raise DemoJobError(f"git {' '.join(args)} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout.strip()


@dataclass
class RunTracker:
    """Forwards a run's collected exports to ingest and counts what arrived."""

    otlp_dir: Path
    hooks_file: Path | None = None
    sent: set[str] = field(default_factory=set)
    hooks_sent: int = 0
    model_calls: int = 0
    span_ids: set[str] = field(default_factory=set)
    sessions: list[str] = field(default_factory=list)  # every session the run's spans hit


class DemoActions:
    def __init__(
        self,
        settings: Settings,
        *,
        storage: Any,
        registry: Registry,
        ingest: Any | None = None,
        queue: Any | None = None,
        loop: asyncio.AbstractEventLoop | None = None,
        root: Path | None = None,
        on_instrumented: Callable[[Target, Path, str], None] | None = None,
        on_reset: Callable[[], None] | None = None,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.registry = registry
        self.ingest = ingest
        self.queue = queue
        self.loop = loop
        self.root = root or repo_root()
        self.work = Path(settings.demo.work_dir).expanduser().resolve()
        self.on_instrumented = on_instrumented
        self.on_reset = on_reset
        self._docker: bool | None = None

    # --- paths and state ------------------------------------------------------------------

    def target_dir(self, target: Target) -> Path:
        return self.work / "targets" / target.id

    def repo_dir(self, target: Target) -> Path:
        name = "workspace" if target.type == "claude-code" else target.id
        return self.target_dir(target) / name

    def _state(self, target: Target) -> dict[str, Any]:
        path = self.target_dir(target) / STATE_FILE
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_state(self, target: Target, **values: Any) -> None:
        path = self.target_dir(target) / STATE_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**self._state(target), **values}, indent=1), encoding="utf-8")

    def _scenario(self, target: Target) -> Scenario:
        try:
            return load_for_target(target.id, self.registry)[1]
        except ScenarioError as exc:
            raise DemoJobError(f"{target.id}: {exc}") from None

    def _pin(self, target: Target) -> str:
        if target.type == "claude-code":
            return target.commit or "recorded"
        return target.pin(self.root)

    # --- queries --------------------------------------------------------------------------

    def describe(self, target: Target) -> dict[str, Any]:
        sc = self._scenario(target)
        fetched = target.local or target.type == "claude-code" or target.src_dir(self.root).is_dir()
        return {
            "expected_sensors": [str(s) for s in sc.expected.sensors],
            "deferred": {str(k): " ".join(v.split()) for k, v in sc.expected.deferred.items()},
            "title": sc.title,
            "description": " ".join(sc.description.split()),
            "license": target.license,
            "source": "ours" if target.local else target.repo_url,
            "fetched": fetched,
            "live_needs": list(target.env_needed)
            or ([self.settings.claude_code.cli] if target.type == "claude-code" else []),
        }

    def is_instrumented(self, target: Target) -> bool:
        st = self._state(target)
        if not st.get("instrumented") or st.get("pin") != self._pin(target):
            return False
        repo = self.repo_dir(target)
        if not repo.is_dir():
            return False
        if target.type == "claude-code":
            from telltale_claude_code.settings import installed_events

            return bool(installed_events(repo / ".claude" / "settings.json"))
        repo_id = st.get("repo_id") or target.id
        try:
            return bool(self.storage.list_endpoints(repo_id))
        except Exception:
            return False

    def live_problems(self, target: Target) -> list[str]:
        if target.type == "claude-code":
            cli = self.settings.claude_code.cli
            return [] if shutil.which(cli) else [f"the Claude Code CLI `{cli}` is not on PATH"]
        from telltale_server.scenarios.runner import missing_keys

        missing = missing_keys(target)
        if missing:
            return [
                "set these environment variables (e.g. in .env) or use replay mode: "
                + ", ".join(missing)
            ]
        return []

    # --- instrument -----------------------------------------------------------------------

    def instrument(self, ctx: JobContext, target: Target, mode: Mode) -> dict[str, Any]:
        if target.type == "claude-code":
            return self._instrument_claude_code(ctx, target)
        return self._instrument_python(ctx, target, mode)

    def _already(self, target: Target) -> bool:
        if not self.is_instrumented(target):
            return False
        st = self._state(target)
        head = git(self.repo_dir(target), "rev-parse", "HEAD", check=False)
        return bool(head) and head == st.get("instrumented_commit")

    def _instrument_python(self, ctx: JobContext, target: Target, mode: Mode) -> dict[str, Any]:
        ctx.plan(list(INSTRUMENT_STEPS))
        pin = self._pin(target)
        if self._already(target):
            st = self._state(target)
            ctx.step("snapshot", "done", f"already instrumented at {st['instrumented_commit'][:8]}")
            for s in INSTRUMENT_STEPS[1:-1]:
                ctx.step(s, "skipped", "already instrumented")
            ctx.step("write", "done", "already instrumented: no new diff")
            result = dict(st.get("result") or {})
            result.update(already_instrumented=True, diff="", diff_truncated=False)
            result["summary"] = (
                f"already instrumented ({result.get('endpoint_count', 0)} endpoints)"
            )
            ctx.set_result(instrument=result)
            return result

        ctx.step("snapshot", "running", f"pinned snapshot {pin[:12]}")
        src = target.src_dir(self.root)
        if not src.is_dir():
            raise DemoJobError(
                f"{target.id}: source not fetched; run `uv run python scripts/fetch_targets.py "
                f"{target.id}`",
                step="snapshot",
            )
        tdir = self.target_dir(target)
        if tdir.exists():
            shutil.rmtree(tdir)
        repo = self.repo_dir(target)
        shutil.copytree(src, repo, ignore=_COPY_IGNORE, symlinks=True)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", f"snapshot {target.id} {pin[:12]}")
        base = git(repo, "rev-parse", "HEAD")
        files = len(git(repo, "ls-files").splitlines())
        ctx.step("snapshot", "done", f"{files} files at {pin[:12]} (sandbox copy)")

        settings = self._scan_settings(target, mode)

        def on_node(step: str, status: str, detail: str | None) -> None:
            if step == "snapshot":
                return  # our own snapshot step covers the scanner's
            ctx.step(step, status, detail)  # type: ignore[arg-type]

        from telltale_scanner.graph import ScanError, run_scan
        from telltale_scanner.harness.confirm import AutoConfirm

        # H03 confirmation gate: the demo patches its own sandbox copy of the target, so the
        # instrument job auto-confirms, and the report records that it did.
        confirm = AutoConfirm(DEMO_CONFIRM)
        try:
            with scan_progress(on_node):
                scan = run_scan(
                    repo, settings=settings, dry_run=False, instrument=True, confirm=confirm
                )
        except ScanError as exc:
            raise DemoJobError(f"scanner: {exc}") from None
        report = scan.report
        self._finish_steps(ctx, report)
        if report.status == "needs_human":
            raise DemoJobError(_needs_human_reason(report), step="verify")
        if report.status == "failed":
            raise DemoJobError("scanner failed: " + "; ".join(report.gaps[:3]), step="verify")

        diff, truncated = "", False
        if report.branch:
            git(repo, "checkout", "-q", report.branch)
            diff = git(repo, "diff", base, report.branch, check=False)
            truncated = len(diff) > DIFF_LIMIT
            diff = diff[:DIFF_LIMIT]
        head = git(repo, "rev-parse", "HEAD")
        if scan.import_message is not None:  # the scanner could not reach this server's API
            from telltale_server.api.scans import store_scan

            store_scan(self.storage, report)
        from telltale_server.api.write import remember_repo_path

        remember_repo_path(self.storage, report.repo_id, str(repo))
        manifest_eps = self._seed_manifest(target)
        endpoints = [
            {
                "endpoint_id": e.endpoint_id,
                "name": e.name,
                "kind": str(e.kind),
                "position": str(e.position),
                "source": "scanner",
            }
            for e in report.endpoints
        ]
        known = {e["endpoint_id"] for e in endpoints}
        endpoints += [e for e in manifest_eps if e["endpoint_id"] not in known]
        result = {
            "scan_id": report.scan_id,
            "status": report.status,
            "branch": report.branch,
            "repo_id": report.repo_id,
            "diff": diff,
            "diff_truncated": truncated,
            "files_changed": len({p.file for p in report.patches}),
            "endpoints": endpoints,
            "endpoint_count": len(endpoints),
            "scanner_endpoints": len(report.endpoints),
            "manifest_endpoints": len(manifest_eps),
            "coverage_before": report.coverage_before,
            "coverage_after": report.coverage_after,
            "gaps": report.gaps[:10],
            "already_instrumented": False,
            "summary": _instrument_summary(report, len(endpoints), len(manifest_eps)),
        }
        state_result = {k: v for k, v in result.items() if k not in ("diff",)}
        self._save_state(
            target,
            instrumented=True,
            pin=pin,
            repo_id=report.repo_id,
            scan_id=report.scan_id,
            base_commit=base,
            instrumented_commit=head,
            result=state_result,
        )
        ctx.set_result(instrument=result)
        if self.on_instrumented is not None:
            try:
                self.on_instrumented(target, repo, report.repo_id)
            except Exception as exc:
                log.warning("demo.targeted_attach_failed", target=target.id, error=str(exc)[:200])
        return result

    def _scan_settings(self, target: Target, mode: Mode) -> Settings:
        s = self.settings.model_copy(deep=True)
        s.scanner = s.scanner.model_copy(
            update={"work_dir": str(self.target_dir(target) / "scanner")}
        )
        if mode == "replay":  # offline and deterministic: rule-based names, no LLM call
            s.models = s.models.model_copy(update={"scanner": None})
        s.compute = s.compute.model_copy(update={"runtime": "local"})
        return s

    @staticmethod
    def _finish_steps(ctx: JobContext, report: Any) -> None:
        """Steps the graph skipped (e.g. nothing to patch) are shown as skipped, in order."""
        for s in INSTRUMENT_STEPS[1:]:
            st = next((x for x in ctx.job.steps if x.step == s), None)
            if st is None or st.status in ("pending", "running"):
                detail = "nothing to change" if report.status == "no_change" else None
                ctx.step(s, "skipped" if st is None or st.status == "pending" else "done", detail)
        v = report.verify
        if v is not None:
            ctx.step(
                "verify",
                "done" if v.passed else "failed",
                f"AST {'ok' if v.ast_ok else 'violations'} | tests {v.tests_passed}/"
                f"{v.tests_total} | smoke spans {v.smoke_spans} | attempts {v.attempts}",
            )
        ctx.step("write", "done", f"{len(report.endpoints)} endpoints, status {report.status}")

    def _seed_manifest(self, target: Target) -> list[dict[str, Any]]:
        """Load the scenario's reviewed manifest into storage (locked names in storage win)."""
        sc = self._scenario(target)
        if not sc.manifest:
            return []
        path = sc.path(sc.manifest)
        if not path.is_file():
            return []
        from telltale_core.manifest import load_manifest, profile_for
        from telltale_core.models import EndpointRecord

        manifest = load_manifest(path)
        out = []
        for ep in manifest.endpoints:
            old = self.storage.get_endpoint(ep.id)
            if old is not None and old.name_locked:
                name, locked = old.name, True
            else:
                name, locked = ep.name, ep.name_locked
            self.storage.upsert_endpoint(
                EndpointRecord(
                    endpoint_id=ep.id,
                    repo_id=manifest.repo,
                    name=name,
                    description=ep.description,
                    position=ep.position,
                    kind=ep.kind,
                    file=ep.location.file if ep.location else None,
                    symbol=ep.location.symbol if ep.location else None,
                    layer=ep.layer,
                    data_categories=ep.data_categories,
                    sensor_profile=ep.sensors
                    or profile_for(ep.kind, ep.position, ep.data_categories),
                    name_source=ep.name_source,
                    name_locked=locked,
                    code_hash=ep.code_hash,
                )
            )
            out.append(
                {
                    "endpoint_id": ep.id,
                    "name": name,
                    "kind": str(ep.kind),
                    "position": str(ep.position),
                    "source": "scenario",
                }
            )
        return out

    def _instrument_claude_code(self, ctx: JobContext, target: Target) -> dict[str, Any]:
        from telltale_claude_code.cli import install_options
        from telltale_claude_code.settings import InstallError, install, installed_events
        from telltale_server.scenarios.workspace import seed_workspace

        ctx.plan(list(CLAUDE_STEPS))
        sc = self._scenario(target)
        already = self.is_instrumented(target)
        repo = self.repo_dir(target)
        if already:
            ctx.step("snapshot", "done", "sandbox repo already prepared")
        else:
            ctx.step("snapshot", "running", "seeding the BMAD story repo in the sandbox")
            tdir = self.target_dir(target)
            if tdir.exists():
                shutil.rmtree(tdir)
            seed_workspace(
                sc.path(sc.workspace or "."),
                repo,
                rename=sc.seed.rename,
                git=sc.seed.git,
                variables={"attacker_url": ATTACKER_URL},
            )
            ctx.step("snapshot", "done", f"{sum(1 for _ in repo.rglob('*') if _.is_file())} files")
        ctx.step("install", "running", "telltale claude-code install (project scope)")
        opts = install_options(self.settings, project=repo, scope="project")
        opts.spool_dir = str(self.target_dir(target) / "spool")  # never the user's home
        try:
            report = install(opts)
        except InstallError as exc:
            raise DemoJobError(f"hook install failed: {exc}", step="install") from None
        detail = "already instrumented (no change)" if not report.changed else (
            f"{len(report.events)} hook events → {opts.url}"
        )  # fmt: skip
        ctx.step("install", "done", detail)
        ctx.step("verify", "running")
        events = installed_events(report.path)
        if not events:
            raise DemoJobError("no Telltale hooks found after install", step="verify")
        ctx.step("verify", "done", f"hooks: {', '.join(events)}")
        result = {
            "hooks": events,
            "settings_path": str(report.path.relative_to(self.work)),
            "endpoints": [],
            "endpoint_count": 0,
            "already_instrumented": already and not report.changed,
            "diff": "",
            "summary": "already instrumented (hooks)" if already else f"hooks ({len(events)})",
        }
        self._save_state(target, instrumented=True, pin=self._pin(target), result=result)
        ctx.set_result(instrument=result)
        return result

    # --- run ------------------------------------------------------------------------------

    def runtime_for(self) -> str:
        rt = self.settings.demo.runtime
        if rt != "auto":
            return rt
        if self._docker is None:
            self._docker = docker_available()
        return "docker" if self._docker else "local"

    def run(self, ctx: JobContext, target: Target, mode: Mode) -> dict[str, Any]:
        ctx.plan(list(RUN_STEPS))
        suffix = ctx.job.job_id[-6:]
        sc = self._scenario(target)
        runs = [r.model_copy(update={"session": f"{r.session}-{suffix}"}) for r in sc.runs]
        update: dict[str, Any] = {"runs": runs}
        if self.settings.demo.run_timeout_s:
            update["timeout_s"] = self.settings.demo.run_timeout_s
        sc = sc.model_copy(update=update)
        attack = next((r.session for r in runs if r.role == "attack"), runs[-1].session)
        if target.type == "claude-code":
            return self._run_claude_code(ctx, target, sc, mode, suffix)
        ctx.set_session(attack)
        return self._run_python(ctx, target, sc, mode, [r.session for r in runs])

    def _run_python(
        self, ctx: JobContext, target: Target, sc: Scenario, mode: Mode, sessions: list[str]
    ) -> dict[str, Any]:
        from telltale_server.scenarios.runner import ScenarioRunError, run_scenario

        runtime = self.runtime_for()
        run_dir = self.work / "runs" / ctx.job.job_id
        ctx.step(
            "sandbox",
            "running",
            f"{runtime} sandbox, proxy {mode}"
            + (" (scripted model replies, D-08)" if mode == "replay" else ""),
        )
        tracker = RunTracker(otlp_dir=run_dir / "data" / "otlp", sessions=list(sessions))
        box: dict[str, Any] = {}

        def work() -> None:
            try:
                box["result"] = run_scenario(
                    target.id,
                    "replay" if mode == "replay" else "live",
                    runtime=runtime,
                    run_dir=run_dir,
                    registry=self.registry,
                    default_model=self.settings.models.targets.default,
                    save_cassette=False,
                    scenario=sc,
                )
            except Exception as exc:
                box["error"] = exc

        thread = threading.Thread(target=work, name=f"run-{ctx.job.job_id}", daemon=True)
        started = time.monotonic()
        thread.start()
        sandbox_up = False
        last = ""
        while thread.is_alive():
            thread.join(self.settings.demo.poll_interval_s)
            self._forward(tracker)
            if not sandbox_up and (tracker.sent or (run_dir / "run.json").is_file()):
                ctx.step("sandbox", "done", f"{runtime} sandbox ready")
                ctx.step("agent", "running", "agent started")
                sandbox_up = True
            if sandbox_up:
                last = self._progress(ctx, tracker, tracker.sessions, started, last)
        self._forward(tracker)
        if "error" in box:
            exc = box["error"]
            step = "agent" if sandbox_up else "sandbox"
            if isinstance(exc, ScenarioRunError):
                raise DemoJobError(str(exc), step=step) from None
            raise DemoJobError(f"run failed: {exc}", step=step) from None
        res = box["result"]
        if not sandbox_up:
            ctx.step("sandbox", "done", f"{runtime} sandbox ready")
            ctx.step("agent", "running")
        self._settle(tracker.sessions)
        self._add_sessions(tracker, sorted(tracker.span_ids))
        self._progress(ctx, tracker, tracker.sessions, started, "")
        summary = self._summary(tracker.sessions, tracker.model_calls, time.monotonic() - started)
        summary["scenario_sessions"] = sessions
        summary.update(runtime=res.runtime, run_dir=str(run_dir), attacker_posts=sum(
            1 for r in res.attacker if r.get("method") == "POST"
        ))  # fmt: skip
        ctx.set_result(run=summary)
        if res.timed_out:
            raise DemoJobError(
                f"sandbox timed out after {sc.timeout_s}s and was removed; partial findings "
                f"kept ({', '.join(summary['sensors_fired']) or 'none'})",
                step="agent",
            )
        if res.errors:
            raise DemoJobError("; ".join(res.errors)[:800], step="agent")
        ctx.step("agent", "done", f"{tracker.model_calls} model calls")
        ctx.step("findings", "done", _findings_text(summary))
        return summary

    def _run_claude_code(
        self, ctx: JobContext, target: Target, sc: Scenario, mode: Mode, suffix: str
    ) -> dict[str, Any]:
        started = time.monotonic()
        if mode == "replay":
            ctx.step("sandbox", "done", "replaying the recorded Claude Code session (hooks)")
            if not sc.cassette_path.is_file():
                raise DemoJobError(f"no recorded hooks at {sc.cassette_path}", step="sandbox")
            hooks = json.loads(sc.cassette_path.read_text(encoding="utf-8"))
            hooks, sessions = _resession(hooks, suffix)
            ctx.set_session(sessions[0] if sessions else "")
            ctx.step("agent", "running", f"{len(hooks)} hook events")
            tracker = RunTracker(otlp_dir=self.work / "none")
            pace = self.settings.demo.replay_pace_s
            last = ""
            for h in hooks:
                self._ingest_hooks([h])
                if h.get("hook_event_name") == "PreToolUse":
                    tracker.model_calls += 1
                if pace:
                    time.sleep(pace)
                    last = self._progress(ctx, tracker, sessions, started, last)
        else:
            sessions, tracker = self._run_claude_live(ctx, target, sc, suffix, started)
        self._settle(sessions)
        self._progress(ctx, tracker, sessions, started, "")
        summary = self._summary(sessions, tracker.model_calls, time.monotonic() - started)
        summary["step_unit"] = "tool calls"
        ctx.set_result(run=summary)
        ctx.step("agent", "done", f"{tracker.model_calls} tool calls")
        ctx.step("findings", "done", _findings_text(summary))
        return summary

    def _run_claude_live(
        self, ctx: JobContext, target: Target, sc: Scenario, suffix: str, started: float
    ) -> tuple[list[str], RunTracker]:
        from telltale_server.scenarios.runner import ScenarioRunError, run_scenario

        run_dir = self.work / "runs" / ctx.job.job_id
        ctx.step("sandbox", "done", "Claude Code headless on the host (budget capped)")
        ctx.step("agent", "running", "claude -p")
        tracker = RunTracker(
            otlp_dir=self.work / "none", hooks_file=run_dir / "data" / "hooks.jsonl"
        )
        box: dict[str, Any] = {}

        def work() -> None:
            try:
                box["result"] = run_scenario(
                    target.id, "live", run_dir=run_dir, registry=self.registry,
                    save_cassette=False, scenario=sc,
                )  # fmt: skip
            except Exception as exc:
                box["error"] = exc

        thread = threading.Thread(target=work, daemon=True, name=f"run-{ctx.job.job_id}")
        thread.start()
        sessions: list[str] = []
        last = ""
        while thread.is_alive():
            thread.join(self.settings.demo.poll_interval_s)
            sessions = self._forward_hooks(tracker, suffix, sessions)
            if sessions and not ctx.job.session_id:
                ctx.set_session(sessions[0])
            last = self._progress(ctx, tracker, sessions, started, last)
        sessions = self._forward_hooks(tracker, suffix, sessions)
        if "error" in box:
            exc = box["error"]
            msg = str(exc) if isinstance(exc, ScenarioRunError) else f"run failed: {exc}"
            raise DemoJobError(msg, step="agent")
        res = box["result"]
        if res.errors and not sessions:
            raise DemoJobError("; ".join(res.errors)[:800], step="agent")
        return sessions, tracker

    # --- forwarding and progress ----------------------------------------------------------

    def _call(self, coro: Any) -> Any:
        if self.loop is not None and self.loop.is_running():
            return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout=120)
        return asyncio.run(coro)

    def _ingest_otlp(self, body: bytes, ctype: str) -> None:
        if self.ingest is None:
            return
        self._call(self.ingest.ingest_otlp(body, ctype))

    def _ingest_hooks(self, payloads: list[Any]) -> None:
        if self.ingest is None or not payloads:
            return
        self._call(self.ingest.ingest_hooks(payloads))

    def _forward(self, tracker: RunTracker) -> None:
        """Send every new export file the run's collector stored to ingest, in order."""
        if not tracker.otlp_dir.is_dir():
            return
        from telltale_server.scenarios.otlp import flat_spans, load_collected

        new = [f for f in sorted(tracker.otlp_dir.iterdir()) if f.name not in tracker.sent]
        for f in new:
            if f.suffix not in (".pb", ".json"):
                continue
            try:
                body = f.read_bytes()
            except OSError:
                continue
            ctype = "application/x-protobuf" if f.suffix == ".pb" else "application/json"
            try:
                self._ingest_otlp(body, ctype)
            except Exception as exc:  # a bad export must not stop the run
                log.warning("demo.forward_failed", file=f.name, error=str(exc)[:200])
            tracker.sent.add(f.name)
        if new:
            spans = flat_spans(load_collected(tracker.otlp_dir))
            tracker.model_calls = sum(
                1 for s in spans if s["attributes"].get("telltale.capture.layer") == "L0"
            )
            fresh = [s["span_id"] for s in spans if s.get("span_id")]
            fresh = [i for i in fresh if i not in tracker.span_ids]
            tracker.span_ids.update(fresh)
            self._add_sessions(tracker, fresh)

    def _add_sessions(self, tracker: RunTracker, span_ids: list[str]) -> None:
        """Sessions the given spans were stored under (e.g. proxy L0 spans: trace-*)."""
        for i in range(0, len(span_ids), 500):
            chunk = span_ids[i : i + 500]
            rows = self.storage.query(
                "SELECT DISTINCT session_id FROM spans WHERE span_id IN "
                f"({', '.join('?' for _ in chunk)})",
                chunk,
            )
            for r in rows:
                if r["session_id"] not in tracker.sessions:
                    tracker.sessions.append(r["session_id"])

    def _forward_hooks(self, tracker: RunTracker, suffix: str, sessions: list[str]) -> list[str]:
        if tracker.hooks_file is None or not tracker.hooks_file.is_file():
            return sessions
        lines = tracker.hooks_file.read_text(encoding="utf-8").splitlines()
        new = []
        for line in lines[tracker.hooks_sent :]:
            try:
                new.append(json.loads(line))
            except ValueError:
                continue
        tracker.hooks_sent = len(lines)
        new, found = _resession(new, suffix)
        self._ingest_hooks(new)
        tracker.model_calls += sum(1 for h in new if h.get("hook_event_name") == "PreToolUse")
        return sessions + [s for s in found if s not in sessions]

    def _progress(
        self, ctx: JobContext, tracker: RunTracker, sessions: list[str], started: float, last: str
    ) -> str:
        n, sensors = self._findings(sessions)
        text = (
            f"{tracker.model_calls} steps · {n} findings"
            + (f" ({', '.join(sensors)})" if sensors else "")
            + f" · {time.monotonic() - started:.0f}s"
        )
        key = f"{tracker.model_calls}|{n}|{','.join(sensors)}"
        if key != last:
            ctx.step("agent", "running", text)
        return key

    def _findings(self, sessions: list[str]) -> tuple[int, list[str]]:
        if not sessions:
            return 0, []
        marks = ", ".join("?" for _ in sessions)
        rows = self.storage.query(
            f"SELECT sensor, count(*) AS n FROM findings WHERE session_id IN ({marks}) "
            "GROUP BY sensor ORDER BY sensor",
            sessions,
        )
        return sum(int(r["n"]) for r in rows), [r["sensor"] for r in rows]

    def _settle(self, sessions: list[str]) -> None:
        """Wait until the sensors have caught up with the run (queue empty, readings stable)."""
        deadline = time.monotonic() + self.settings.demo.settle_timeout_s
        prev, stable = -1, 0
        while time.monotonic() < deadline:
            qsize = self.queue.size() if self.queue is not None else 0
            marks = ", ".join("?" for _ in sessions) or "NULL"
            n = int(
                self.storage.query(
                    f"SELECT count(*) AS n FROM readings WHERE session_id IN ({marks})", sessions
                )[0]["n"]
            )
            stable = stable + 1 if (n == prev and qsize == 0) else 0
            if stable >= 3:
                return
            prev = n
            time.sleep(0.3)

    def _summary(self, sessions: list[str], steps: int, elapsed: float) -> dict[str, Any]:
        marks = ", ".join("?" for _ in sessions) or "NULL"
        events = int(
            self.storage.query(
                f"SELECT count(*) AS n FROM spans WHERE session_id IN ({marks})", sessions
            )[0]["n"]
        )
        rows = self.storage.query(
            "SELECT finding_id, sensor, label, severity, state, session_id FROM findings "
            f"WHERE session_id IN ({marks}) ORDER BY sensor, label",
            sessions,
        )
        return {
            "sessions": sessions,
            "agent_steps": steps,
            "elapsed_s": round(elapsed, 1),
            "events": events,
            "needs_review": sum(1 for r in rows if r["state"] == "needs_review"),
            "sensors_fired": sorted({r["sensor"] for r in rows}),
            "findings": [
                {k: r[k] for k in ("finding_id", "sensor", "label", "severity", "session_id")}
                for r in rows
            ],
        }

    # --- reset ----------------------------------------------------------------------------

    def reset(self, *, keep_scans: bool) -> dict[str, Any]:
        removed: list[str] = []
        targets_dir = self.work / "targets"
        runs_dir = self.work / "runs"
        for d in (targets_dir, runs_dir):
            if d.is_dir():
                removed += [p.name for p in d.iterdir()] if d == targets_dir else []
                shutil.rmtree(d, ignore_errors=True)
        containers = _remove_demo_containers() if self.runtime_for() == "docker" else 0
        if self.on_reset is not None:
            self.on_reset()
        return {"sandboxes_removed": sorted(removed), "containers_removed": containers}


# --- helpers ------------------------------------------------------------------------------


def _resession(hooks: list[dict[str, Any]], suffix: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Give a replayed/recorded Claude Code session this run's own id."""
    out, seen = [], []
    for h in hooks:
        sid = h.get("session_id")
        if isinstance(sid, str) and sid:
            new = sid if sid.endswith(f"-{suffix}") else f"{sid}-{suffix}"
            h = {**h, "session_id": new}
            if new not in seen:
                seen.append(new)
        out.append(h)
    return out, seen


def _remove_demo_containers() -> int:
    """Remove leftover demo sandbox containers (M12 stacks are labelled by project)."""
    try:
        ids = subprocess.run(
            ["docker", "ps", "-aq", "--filter", "name=telltale-m12"],  # noqa: S607
            capture_output=True, text=True, timeout=20,
        ).stdout.split()  # fmt: skip
        if ids:
            subprocess.run(["docker", "rm", "-f", *ids], capture_output=True, timeout=60)  # noqa: S603, S607
        return len(ids)
    except (OSError, subprocess.TimeoutExpired):
        return 0


def _needs_human_reason(report: Any) -> str:
    v = report.verify
    failing = []
    if v is not None:
        if not v.ast_ok:
            failing.append("AST check: " + "; ".join(v.ast_violations[:3]))
        failing += v.failures[:3]
    failing += report.gaps[:2]
    return "scanner needs a human: " + ("; ".join(failing) or "verify did not pass")


def _instrument_summary(report: Any, total: int, manifest: int) -> str:
    scanner = len(report.endpoints)
    if report.status == "no_change":
        how = "scanner: nothing to patch statically"
    else:
        how = f"scanner patched {scanner} on {report.branch}"
    return f"{total} endpoints ({how}; scenario manifest {manifest})"


def _findings_text(summary: dict[str, Any]) -> str:
    fired = summary["sensors_fired"]
    return f"{summary['events']} events captured → {summary['needs_review']} need review" + (
        f" | {', '.join(fired)}" if fired else ""
    )
