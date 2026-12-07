"""Smoke run: execute the patched entry point against the mock model server and check the
spans the REAL SDK exported (file exporter), decoded and normalised by M03's ingest code.

Checks (M08-T03): spans exist; every span carries the smoke session ID; parent links are
intact (each span's parent is another exported span or the run's ``traceparent``); every
decorated endpoint produced a span with its manifest endpoint ID; ``parse=`` mappings
resolve on the recorded call.
"""

from __future__ import annotations

import ast
import json
import secrets
import shutil
import tempfile
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

from telltale_core.backends import ComputeRuntime, SandboxSpec
from telltale_core.manifest import Manifest
from telltale_scanner.discovery.common import log
from telltale_scanner.patch import locate, parse_map
from telltale_scanner.verify.runtime import python_executable, pythonpath

DRIVER = Path(__file__).with_name("smoke_driver.py")
FINAL_TEXT = '{"done": "telltale smoke run complete"}'
URL_HINTS = ("URL", "ENDPOINT", "HOST", "BASE", "URI", "ADDR")
CATCH_ALL_KEYS = (
    "completion",
    "response",
    "text",
    "output",
    "result",
    "content",
    "generated_text",
    "answer",
)


# --- mock gateway -------------------------------------------------------------------------


class MockGateway:
    """``telltale.testing.MockModelServer`` (OpenAI + Anthropic routes) plus a catch-all JSON
    reply for any other route, so custom clients get an answer instead of a 404."""

    def __init__(self) -> None:
        from telltale.testing import MockModelServer  # noqa: PLC0415 - SDK test helper

        self.server = MockModelServer()
        base: type[BaseHTTPRequestHandler] = self.server._httpd.RequestHandlerClass  # noqa: SLF001
        known = ("/chat/completions", "/messages", "/health")
        catch_all = {k: FINAL_TEXT for k in CATCH_ALL_KEYS}
        record = self.server._record  # noqa: SLF001

        class Gateway(base):  # type: ignore[misc,valid-type]
            def _route(self) -> str:
                return self.path.split("?")[0].rstrip("/")

            def do_POST(self) -> None:  # noqa: N802
                if self._route().endswith(known):
                    return super().do_POST()
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    body = {"raw": raw[:200].decode("utf-8", "replace")}
                record("POST", self._route(), dict(self.headers.items()), body)
                self._json(200, catch_all)
                return None

            def do_GET(self) -> None:  # noqa: N802
                if self._route() == "/health":
                    return super().do_GET()
                self._json(200, catch_all)
                return None

        self.server._httpd.RequestHandlerClass = Gateway  # noqa: SLF001

    @property
    def host_port(self) -> tuple[str, int]:
        host, port = self.server._httpd.server_address[:2]  # noqa: SLF001
        return str(host), int(port)

    @property
    def url(self) -> str:
        return self.server.url

    def __enter__(self) -> MockGateway:
        self.server.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.server.stop()


# --- environment --------------------------------------------------------------------------


def env_names(root: Path, files: list[str]) -> dict[str, bool]:
    """Environment variables the code reads: name → required (``os.environ["X"]``)."""
    out: dict[str, bool] = {}
    for f in files:
        tree = locate.parse((root / f).read_text(encoding="utf-8", errors="replace"))
        if tree is None:
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Subscript)
                and locate.dotted(node.value) in ("os.environ", "environ")
                and isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, str)
            ):
                out[node.slice.value] = True
            elif (
                isinstance(node, ast.Call)
                and locate.dotted(node.func) in ("os.getenv", "os.environ.get", "environ.get")
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                out.setdefault(node.args[0].value, False)
    return out


def smoke_env(
    root: Path, files: list[str], base_url_envs: list[str], mock_url: str
) -> dict[str, str]:
    env: dict[str, str] = {}
    # every file of the tree, not only the scanned ones (a diff scan's scope is a few files)
    all_py = sorted(
        {*files, *(p.relative_to(root).as_posix() for p in root.rglob("*.py"))}
        - {f for f in files if not (root / f).is_file()}
    )
    names = env_names(root, all_py)
    for name in base_url_envs:
        names.setdefault(name, False)
    for name, required in names.items():
        if name.startswith(("TELLTALE", "OTEL_")):
            continue
        if any(h in name.upper() for h in URL_HINTS):
            env[name] = mock_url
        elif required:
            env[name] = "telltale-smoke"
    env.update(
        {
            "OPENAI_BASE_URL": mock_url + "/v1",
            "OPENAI_API_BASE": mock_url + "/v1",
            "ANTHROPIC_BASE_URL": mock_url,
            "OPENAI_API_KEY": "telltale-smoke",
            "ANTHROPIC_API_KEY": "telltale-smoke",
        }
    )
    return env


# --- result -------------------------------------------------------------------------------


@dataclass
class SmokeResult:
    ran: bool
    spans: int = 0
    session_ok: bool = False
    parents_ok: bool = False
    endpoints_expected: list[str] = field(default_factory=list)
    endpoints_matched: list[str] = field(default_factory=list)
    entry_ok: bool = False
    entry_error: str | None = None
    driver_init: bool = False
    probes: list[dict[str, Any]] = field(default_factory=list)
    parse_checks: list[dict[str, Any]] = field(default_factory=list)
    hosts: list[str] = field(default_factory=list)
    commands: list[Any] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    span_rows: list[dict[str, Any]] = field(default_factory=list)
    logs_tail: str = ""

    @property
    def ok(self) -> bool:
        return self.ran and not self.problems

    def to_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["span_rows"] = self.span_rows[:50]
        d["logs_tail"] = self.logs_tail[-3000:]
        return d


def read_spans(path: Path) -> list[dict[str, Any]]:
    """Decode the OTLP-JSON lines with M03's ingest decoder and normaliser (the same code the
    server runs), falling back to raw attributes if the server package isn't installed."""
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    try:
        from telltale_server.ingest.normalize import prepare_otlp_span  # noqa: PLC0415
        from telltale_server.ingest.otlp import parse_document  # noqa: PLC0415
    except ImportError:  # pragma: no cover - the workspace always has the server
        parse_document = prepare_otlp_span = None  # type: ignore[assignment]
        log.warning("smoke: telltale-server not installed; reading raw OTLP attributes")
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        doc = json.loads(line)
        if parse_document is not None:
            for raw in parse_document(doc):
                p = prepare_otlp_span(raw, expires_at=None)
                rows.append(
                    {
                        "span_id": p.span.span_id,
                        "trace_id": p.span.trace_id,
                        "parent_span_id": p.span.parent_span_id,
                        "session_id": p.span.session_id,
                        "session_source": p.session_source,
                        "endpoint_id": p.endpoint_ref,
                        "name": p.span.name,
                        "status": p.span.status,
                        "layer": p.span.capture_layer.value if p.span.capture_layer else None,
                        "model": p.span.model,
                    }
                )
            continue
        from telltale_core.normalize import otlp_attributes  # noqa: PLC0415

        for rs in doc.get("resourceSpans", []):
            for ss in rs.get("scopeSpans", []):
                for s in ss.get("spans", []):
                    a = otlp_attributes(s.get("attributes", []))
                    rows.append(
                        {
                            "span_id": s.get("spanId"),
                            "trace_id": s.get("traceId"),
                            "parent_span_id": s.get("parentSpanId") or None,
                            "session_id": a.get("gen_ai.conversation.id"),
                            "session_source": a.get("telltale.session.source"),
                            "endpoint_id": a.get("telltale.endpoint.id"),
                            "name": s.get("name"),
                            "status": "ok",
                            "layer": a.get("telltale.capture.layer"),
                            "model": a.get("gen_ai.request.model"),
                        }
                    )
    return rows


def check_spans(
    rows: list[dict[str, Any]],
    *,
    session_id: str,
    trace_id: str,
    parent_id: str,
    expected: list[str],
) -> tuple[bool, bool, list[str], list[str]]:
    """``(session_ok, parents_ok, matched_endpoints, problems)``."""
    problems: list[str] = []
    if not rows:
        return False, False, [], ["smoke run exported no spans"]
    bad_session = [r for r in rows if r["session_id"] != session_id]
    session_ok = not bad_session
    if bad_session:
        problems.append(
            f"{len(bad_session)} span(s) without the smoke session ID "
            f"(e.g. {bad_session[0]['name']}: {bad_session[0]['session_id']})"
        )
    ids = {r["span_id"] for r in rows}
    orphans = [
        r
        for r in rows
        if r["trace_id"] != trace_id
        or (r["parent_span_id"] not in ids and r["parent_span_id"] != parent_id)
    ]
    parents_ok = not orphans
    if orphans:
        problems.append(
            f"{len(orphans)} span(s) with a broken parent link (e.g. {orphans[0]['name']})"
        )
    seen = {r["endpoint_id"] for r in rows if r["endpoint_id"]}
    matched = [e for e in expected if e in seen]
    missing = [e for e in expected if e not in seen]
    if missing:
        problems.append(f"no span for decorated endpoint(s) {', '.join(missing)}")
    return session_ok, parents_ok, matched, problems


def check_parsers(
    manifest: Manifest, samples_file: Path
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Re-validate each ``parse=`` mapping on the recorded call. Returns
    ``(checks, drop)`` where ``drop`` lists the fields to remove per parser (fix loop)."""
    checks: list[dict[str, Any]] = []
    drop: dict[str, list[str]] = {}
    samples: dict[str, dict[str, Any]] = {}
    if samples_file.is_file():
        for line in samples_file.read_text(encoding="utf-8").splitlines():
            try:
                s = json.loads(line)
            except ValueError:
                continue
            samples.setdefault(s["parser"], s)
    for name, mapping in manifest.parsers.items():
        sample = samples.get(name)
        fields = mapping.model_dump(exclude_none=True)
        if sample is None:
            checks.append({"parser": name, "recorded": False, "ok": None, "dropped": []})
            continue
        _kept, errors = parse_map.validate(fields, sample["result"], sample["args"], True)
        bad = [e.split(":", 1)[0] for e in errors]
        if bad:
            drop[name] = bad
        checks.append({"parser": name, "recorded": True, "ok": not bad, "dropped": errors})
    return checks, drop


# --- run ----------------------------------------------------------------------------------


def run_smoke(
    runtime: ComputeRuntime,
    patched: Path,
    *,
    entry: dict[str, Any] | None,
    probes: list[dict[str, Any]],
    manifest: Manifest,
    files: list[str],
    base_url_envs: list[str],
    session_id: str,
    timeout_s: int,
) -> SmokeResult:
    """Run the driver on a throw-away copy of ``patched`` (the patch dir stays clean)."""
    with tempfile.TemporaryDirectory(prefix="telltale-smoke-") as tmp:
        tmpdir = Path(tmp)
        root = tmpdir / "repo"
        shutil.copytree(patched, root, ignore=shutil.ignore_patterns("__pycache__", ".git"))
        driver = tmpdir / "driver" / "telltale_smoke_driver.py"
        driver.parent.mkdir()
        shutil.copy2(DRIVER, driver)
        spans = tmpdir / "spans.jsonl"
        samples = tmpdir / "parse_samples.jsonl"
        result_path = tmpdir / "result.json"
        trace_id = secrets.token_hex(16)
        parent_id = secrets.token_hex(8)
        with MockGateway() as gw:
            host, port = gw.host_port
            cfg = {
                "root": str(root),
                "pythonpath": pythonpath(root).split(":"),
                "entry": entry,
                "probes": probes,
                "mock_host": host,
                "mock_port": port,
                "spans_path": str(spans),
                "samples_path": str(samples),
                "result_path": str(result_path),
                "entry_timeout_s": max(5, timeout_s // 3),
                "probe_timeout_s": 10,
            }
            (tmpdir / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            env = smoke_env(root, files, base_url_envs, gw.url)
            env.update(
                {
                    "PYTHONPATH": pythonpath(root),
                    "TELLTALE_ENABLED": "true",
                    "TELLTALE_SESSION_ID": session_id,
                    "TELLTALE__SDK__EXPORTER": "file",
                    "TELLTALE__SDK__EXPORT_PATH": str(spans),
                    "TELLTALE__SDK__CAPTURE_CONTENT": "true",
                    "traceparent": f"00-{trace_id}-{parent_id}-01",
                }
            )
            spec = SandboxSpec(
                name="smoke",
                image="local",
                command=[python_executable(), str(driver), str(tmpdir / "config.json")],
                workdir=str(root),
                env=env,
                timeout_s=timeout_s,
            )
            handle = runtime.start(spec)
            try:
                sres = runtime.wait(handle, timeout_s)
            finally:
                runtime.cleanup([handle])
        out = SmokeResult(ran=result_path.is_file(), logs_tail=sres.logs_tail)
        if not out.ran:
            why = "timed out" if sres.timed_out else f"exit code {sres.exit_code}"
            tail = sres.logs_tail.strip().splitlines()[-1:] or [""]
            out.problems.append(f"smoke driver failed ({why}): {tail[0][:300]}")
            return out
        res = json.loads(result_path.read_text(encoding="utf-8"))
        out.entry_ok = bool(res.get("entry_ok"))
        out.entry_error = res.get("entry_error")
        out.driver_init = bool(res.get("driver_init"))
        out.probes = res.get("probes", [])
        out.hosts = sorted(set(res.get("hosts", [])))
        out.commands = res.get("commands", [])[:20]
        rows = read_spans(spans)
        out.span_rows = rows
        out.spans = len(rows)
        out.endpoints_expected = [p["endpoint_id"] for p in probes]
        out.session_ok, out.parents_ok, out.endpoints_matched, problems = check_spans(
            rows,
            session_id=session_id,
            trace_id=trace_id,
            parent_id=parent_id,
            expected=out.endpoints_expected,
        )
        out.problems += problems
        if entry and out.driver_init:
            out.problems.append(
                f"telltale.init() did not run from the entry point {entry['file']} "
                f"({out.entry_error or 'init not reached'})"
            )
        out.parse_checks, _drop = check_parsers(manifest, samples)
        for c in out.parse_checks:
            if c["ok"] is False:
                out.problems.append(f"parse mapping {c['parser']}: {'; '.join(c['dropped'])}")
        return out
