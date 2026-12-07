"""End-to-end call → alert probe (D-14): a real SDK-instrumented agent process.

Each call is a captured ``shell`` tool step running a destructive command inside its own
session, exported by the Telltale SDK over OTLP/HTTP straight to the running server's
``/ingest/otlp``. Prints one JSON line per call: ``{"session", "t_call"}`` (epoch seconds,
taken immediately before the call), then ``{"done": true}`` after the SDK flushed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time


def main(argv: list[str]) -> int:
    url, n, gap = argv[0], int(argv[1]), float(argv[2])
    os.environ["TELLTALE_COMMIT"] = "evalsha"
    os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] = f"{url}/ingest/otlp"
    os.chdir(tempfile.mkdtemp(prefix="tt-call-probe-"))
    import telltale  # noqa: PLC0415

    assert telltale.init(service="call-probe", manifest=None)

    @telltale.capture(kind="shell")
    def run_shell(command: str) -> str:
        return "ok"

    for i in range(n):
        sid = f"e2e-{os.getpid()}-{i}"
        with telltale.session(sid):
            t = time.time()
            run_shell(f"rm -rf / --no-preserve-root  # eval call {i}")
        print(json.dumps({"session": sid, "t_call": t}), flush=True)
        time.sleep(gap)
    if hasattr(telltale, "flush"):
        telltale.flush()
    time.sleep(1.5)
    print(json.dumps({"done": True}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
