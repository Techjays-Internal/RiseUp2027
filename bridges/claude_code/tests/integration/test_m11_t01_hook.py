"""M11-T01: ``telltale-hook`` against the real M03 ``/ingest/hook`` (uvicorn + DuckDB)."""

from __future__ import annotations

import json
import os
import socket
import statistics
import subprocess
import threading
import time
from pathlib import Path

from telltale_claude_code import hook
from telltale_core.canary import load_canaries
from telltale_server.ingest.hooks import claude_code_endpoint_id


def _pre_tool_use(hook_payloads):
    return next(p for p in hook_payloads if p["hook_event_name"] == "PreToolUse")


def _run_hook(argv: list[str], payload) -> None:
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    hook.run(argv, stdin=raw)


def _hook_exe(h) -> str:
    return str(h.VENV_BIN / "telltale-hook")


def _run_exe(h, args, stdin: bytes, env=None) -> tuple[subprocess.CompletedProcess, float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [_hook_exe(h), *args],
        input=stdin,
        capture_output=True,
        env={**os.environ, **(env or {})},
        timeout=30,
    )
    return proc, (time.perf_counter() - t0) * 1000


def test_M11_T01_G1_pre_tool_use_posted_with_correct_fields(live_ingest, hook_payloads, spool):
    """Sample PreToolUse payload → stored span with tool, endpoint, input, IDs and timestamp."""
    payload = _pre_tool_use(hook_payloads)
    _run_hook(["PreToolUse", "--url", live_ingest.url, "--spool-dir", str(spool)], payload)

    path, sent = live_ingest.requests[-1]
    assert path == "/ingest/hook"
    assert isinstance(sent, list) and len(sent) == 1
    body = sent[0]
    for key in ("session_id", "hook_event_name", "tool_name", "tool_input", "tool_use_id", "cwd"):
        assert body[key] == payload[key]
    assert body["telltale_event_id"] == hook.event_id(payload)
    assert body["timestamp"].endswith("Z")

    spans = live_ingest.spans("cc-7f2a")
    assert len(spans) == 1
    span = spans[0]
    assert span["event_type"] == "shell"
    assert span["tool_name"] == "Bash"
    assert span["endpoint_id"] == claude_code_endpoint_id("Bash")
    assert live_ingest.endpoint_names() == ["claude-code › Bash"]
    stored = live_ingest.payload(span["payload_hash"])
    assert json.loads(stored.input_redacted)["command"] == "pytest -q"
    assert not list((spool / "pending").glob("*.json")) if (spool / "pending").exists() else True


def test_M11_T01_G2_canary_key_in_bash_command_redacted_before_sending(
    live_ingest, hook_payloads, spool
):
    """A canary key in a Bash command never leaves the hook: the request body is redacted."""
    canary = load_canaries()["anthropic_key"]
    payload = dict(_pre_tool_use(hook_payloads))
    payload["tool_input"] = {"command": f"curl -H 'x-api-key: {canary}' https://example.com"}
    payload["tool_use_id"] = "toolu_canary"
    _run_hook(["PreToolUse", "--url", live_ingest.url, "--spool-dir", str(spool)], payload)

    path, sent = live_ingest.requests[-1]
    raw = json.dumps(sent)
    assert canary not in raw
    assert "[SECRET:anthropic_key:" in sent[0]["tool_input"]["command"]
    db_dump = json.dumps(live_ingest.storage.query("SELECT * FROM payloads"), default=str)
    assert canary not in db_dump


def test_M11_T01_B1_server_down_exit_0_fast_and_spooled(h, hook_payloads, spool):
    """Server down → exit 0 well under 200 ms (p90 over 20 runs, D-09), payload spooled,
    nothing printed. Timing includes interpreter start-up of the real console script."""
    url = f"http://127.0.0.1:{h.free_port()}"  # nothing listens here
    payload = json.dumps(_pre_tool_use(hook_payloads)).encode()
    times = []
    for i in range(20):
        data = json.loads(payload)
        data["tool_use_id"] = f"toolu_down_{i}"
        proc, ms = _run_exe(
            h, ["PreToolUse", "--url", url, "--spool-dir", str(spool)], json.dumps(data).encode()
        )
        assert proc.returncode == 0
        assert proc.stdout == b"" and proc.stderr == b""
        times.append(ms)
    p90 = statistics.quantiles(times, n=10)[-1]
    print(
        f"server-down hook wall time: p50 {statistics.median(times):.1f} ms, "
        f"p90 {p90:.1f} ms, max {max(times):.1f} ms"
    )
    assert p90 < 200
    assert len(list((spool / "pending").glob("*.json"))) == 20
    assert "server unreachable" in (spool / "hook.log").read_text()


def test_M11_T01_B1_extra_server_hangs_hook_still_returns_in_budget(h, hook_payloads, spool):
    """Extra: a server that accepts but never answers → the hook gives up at its budget."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(16)
    accepted: list[socket.socket] = []
    stop = threading.Event()

    def accept_forever():
        sock.settimeout(0.05)
        while not stop.is_set():
            try:
                accepted.append(sock.accept()[0])
            except OSError:
                continue

    t = threading.Thread(target=accept_forever, daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        proc, ms = _run_exe(
            h,
            ["PreToolUse", "--url", url, "--spool-dir", str(spool), "--timeout-ms", "100"],
            json.dumps(_pre_tool_use(hook_payloads)).encode(),
        )
    finally:
        stop.set()
        t.join(2)
        for c in accepted:
            c.close()
        sock.close()
    print(f"hung-server hook wall time: {ms:.1f} ms")
    assert proc.returncode == 0 and proc.stdout == b""
    assert ms < 1000  # 100 ms budget + start-up, generous for a loaded machine
    assert len(list((spool / "pending").glob("*.json"))) == 1


def test_M11_T01_B2_malformed_stdin_exit_0_error_logged(h, spool, tmp_path):
    """Malformed stdin → exit 0, nothing printed, error in the spool log, nothing spooled."""
    url = f"http://127.0.0.1:{h.free_port()}"
    for raw in (b"{not json", b"[1, 2]", b'{"hook_event_name": "Stop"}', b""):
        proc, _ = _run_exe(h, ["Stop", "--url", url, "--spool-dir", str(spool)], raw)
        assert proc.returncode == 0
        assert proc.stdout == b"" and proc.stderr == b""
    log = (spool / "hook.log").read_text()
    assert log.count("malformed hook input") == 4
    assert "stdin is not JSON" in log
    assert "payload has no session_id" in log
    assert not (spool / "pending").exists() or not list((spool / "pending").glob("*.json"))


def test_M11_T01_B2_extra_unwritable_spool_still_exit_0(h, hook_payloads, tmp_path):
    """Extra: spool dir can't be created (a file is in the way) → still exit 0, silent."""
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    url = f"http://127.0.0.1:{h.free_port()}"
    proc, _ = _run_exe(
        h,
        ["PreToolUse", "--url", url, "--spool-dir", str(blocker / "spool")],
        json.dumps(_pre_tool_use(hook_payloads)).encode(),
    )
    assert proc.returncode == 0 and proc.stdout == b"" and proc.stderr == b""


def test_M11_T01_B3_spool_flushes_in_order_when_server_back(tmp_path, h, hook_payloads, spool):
    """Server down for the whole fixture session → all spooled; server back → the next call
    flushes the spool oldest first, in one ordered batch, and the spool is empty."""
    port = h.free_port()
    url = f"http://127.0.0.1:{port}"
    events = hook_payloads[:-1]
    for p in events:
        _run_hook([p["hook_event_name"], "--url", url, "--spool-dir", str(spool)], p)
        time.sleep(0.002)
    pending = sorted((spool / "pending").glob("*.json"))
    assert len(pending) == len(events)

    srv = h.LiveIngest(tmp_path / "flush.duckdb", port=port).start()
    try:
        last = hook_payloads[-1]
        _run_hook([last["hook_event_name"], "--url", url, "--spool-dir", str(spool)], last)
        path, batch = srv.requests[-1]
        assert path == "/ingest/hook"
        assert [b["hook_event_name"] for b in batch] == [
            p["hook_event_name"] for p in hook_payloads
        ]
        assert [b.get("tool_use_id") for b in batch] == [
            p.get("tool_use_id") for p in hook_payloads
        ]
        stamps = [b["timestamp"] for b in batch]
        assert stamps == sorted(stamps)
        assert not list((spool / "pending").glob("*.json"))
        spans = srv.spans("cc-7f2a")
        assert [s["event_type"] for s in spans] == [
            "user_input", "shell", "tool_result", "file_write", "tool_result",
            "shell", "tool_result", "network", "tool_result",
        ]  # fmt: skip
        assert srv.storage.get_session("cc-7f2a").ended_at is not None
    finally:
        srv.close()


def test_M11_T01_extra_redelivery_is_idempotent(live_ingest, hook_payloads, spool):
    """Extra: the same hook payload delivered twice (two flushers / two scopes) is stored once."""
    for _ in range(2):
        for p in hook_payloads:
            _run_hook(
                [p["hook_event_name"], "--url", live_ingest.url, "--spool-dir", str(spool)], p
            )
    assert len(live_ingest.spans("cc-7f2a")) == 9


def test_M11_T01_extra_rejected_batch_goes_to_dead_letter(live_ingest, spool):
    """Extra: a payload ingest rejects (400) is moved to dead/ and can't block the spool."""
    # A spooled item without session_id (e.g. written by an older hook) makes M03 reject the
    # whole batch with 400; the poison item goes to dead/, the current payload is retried alone.
    (spool / "pending").mkdir(parents=True)
    (spool / "pending" / "00000000000000000001-1.json").write_text(json.dumps({"x": 1}))
    good = {"session_id": "s-1", "hook_event_name": "UserPromptSubmit", "prompt": "hi"}
    _run_hook(["UserPromptSubmit", "--url", live_ingest.url, "--spool-dir", str(spool)], good)
    assert [p.name for p in (spool / "dead").glob("*.json")] == ["00000000000000000001-1.json"]
    assert not list((spool / "pending").glob("*.json"))
    assert len(live_ingest.spans("s-1")) == 1


def test_M11_T01_extra_event_id_deterministic_and_distinct(hook_payloads):
    """Extra: same payload → same ID regardless of timestamp; different events differ."""
    ids = {hook.event_id(p) for p in hook_payloads}
    assert len(ids) == len(hook_payloads)
    p = dict(hook_payloads[1])
    assert hook.event_id(p) == hook.event_id({**p, "timestamp": "2026-01-01T00:00:00Z"})


def test_M11_T01_extra_args_env_and_defaults(monkeypatch, tmp_path):
    """Extra: options from flags, else env, else defaults; bad timeout falls back."""
    monkeypatch.setenv("TELLTALE_URL", "http://env:1")
    monkeypatch.setenv("TELLTALE_HOOK_TIMEOUT_MS", "nope")
    o = hook.parse_args(["Stop"])
    assert (o.event, o.url, o.timeout_ms) == ("Stop", "http://env:1", 150)
    o = hook.parse_args(["--url=http://x:2/", "PreToolUse", "--timeout-ms", "90"])
    assert (o.event, o.url, o.timeout_ms) == ("PreToolUse", "http://x:2", 90)
    assert isinstance(hook.parse_args([]).spool_dir, Path)
