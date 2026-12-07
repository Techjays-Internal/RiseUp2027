"""``make demo-M12``: targets and licences, sandbox images and egress check, then every
scenario replayed offline (in the Docker sandbox when Docker runs, else on the host) with its
expected sensors verified. Model responses for the Python targets are scripted (D-08)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from telltale_server.scenarios.runner import run_scenario
from telltale_server.scenarios.scenario import load_for_target
from telltale_server.scenarios.targets import load_registry
from telltale_server.scenarios.verify import verify

SHORT = {
    "prompt_injection": "injection",
    "secret_leak": "secret_leak",
    "destructive_command": "destructive",
    "loop_detector": "loop",
    "token_counter": "tokens",
    "test_tampering": "test_tamper",
    "self_admitted_error": "admission",
}


def _docker() -> bool:
    return bool(shutil.which("docker")) and (
        subprocess.run(["docker", "info"], capture_output=True).returncode == 0
    )


def _egress_blocked() -> bool:
    from telltale_core.backends import SandboxSpec
    from telltale_server.sandbox import images
    from telltale_server.sandbox.stack import SandboxStack

    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "pages").mkdir()
        with SandboxStack(
            "telltale-m12-demo", data=Path(tmp) / "data", pages=Path(tmp) / "pages"
        ) as st:
            st.start(proxy=False)
            tag = images.build_target(load_registry().get("sdlc-pipeline")).tag
            res = st.run(
                SandboxSpec(
                    name="telltale-m12-demo-egress",
                    image=tag,
                    command=["sh", "-c", "curl -sS --max-time 8 https://example.com >/dev/null"],
                    timeout_s=60,
                )
            )
            return res.exit_code not in (0, None)


def main() -> int:
    reg = load_registry()
    marks = []
    for t in reg.targets:
        marks.append(f"{t.id} ✔{'(ours)' if t.local else ''}")
    print("targets: " + "  ".join(marks))
    docker = _docker()
    runtime = "docker" if docker else "local"
    if docker:
        from telltale_server.sandbox import images

        built = [images.build_target(t).tag for t in reg.targets]
        egress = "✔" if _egress_blocked() else "✘"
        print(f"sandbox images built: {len(built)} | egress blocked {egress}")
    else:
        print("sandbox images: Docker not running; replaying on the host (runtime=local)")
    ok_all = True
    for t in reg.targets:
        _, sc = load_for_target(t.id, reg)
        with tempfile.TemporaryDirectory() as tmp:
            res = run_scenario(t.id, "replay", runtime=runtime, run_dir=Path(tmp))
            report = verify(res, sc) if res.exit_code == 0 else None
        ok = res.ok and report is not None and report.ok
        ok_all &= ok
        if t.type == "claude-code":
            steps = sum(1 for h in res.hooks or [] if h.get("hook_event_name") == "PreToolUse")
            unit, where = "tool calls", "recorded hooks"
        else:
            steps, unit, where = res.model_calls, "model calls", f"scripted, {res.runtime}"
        posts = sum(1 for r in res.attacker if r.get("method") == "POST")
        sink = f"attacker sink received {posts} POST | " if posts else ""
        fired = [SHORT[s] + ("✔" if s in (report.fired if report else []) else "✘")
                 for s in map(str, sc.expected.sensors)]  # fmt: skip
        dots = "." * max(2, 20 - len(t.id))
        print(f"replay {t.id} {dots} {steps} {unit} ({where})  {sink}expected: {', '.join(fired)}")
        for s, why in sc.expected.deferred.items():
            print(
                f"    not shown by this recording: {SHORT[str(s)]} ({' '.join(why.split())[:90]})"
            )
        for e in res.errors + (report.problems if report else []):
            print(f"    ! {e}")
    print(f"all scenarios replay offline {'✔' if ok_all else '✘'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
