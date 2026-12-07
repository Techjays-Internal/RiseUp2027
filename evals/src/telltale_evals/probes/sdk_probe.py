"""SDK overhead probe (technical doc: "benchmark a mocked agent with and without init()").

A mocked agent makes N model calls with the real OpenAI SDK against Telltale's mock model
server, each wrapped in a captured tool step. Run once with ``--init`` (Telltale SDK on,
spans exported over OTLP/HTTP to a local stub collector) and once without; prints JSON with
per-call wall times (ms) and the samples that overlapped a GC pause (D-09).
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time


def main(argv: list[str]) -> int:
    use_init = "--init" in argv
    n = int(next((a.split("=")[1] for a in argv if a.startswith("--n=")), "400"))
    os.environ["TELLTALE_COMMIT"] = "evalsha"
    os.chdir(tempfile.mkdtemp(prefix="tt-sdk-probe-"))
    import openai  # noqa: PLC0415

    from telltale.testing import CollectorStub, GcPauses, MockModelServer  # noqa: PLC0415

    with MockModelServer() as srv, CollectorStub() as col, GcPauses() as gc_p:
        if use_init:
            os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = col.url
            import telltale  # noqa: PLC0415

            assert telltale.init(service="sdk-probe", manifest=None)
            capture = telltale.capture
        else:

            def capture(**_kw):  # noqa: ANN202
                return lambda f: f

        client = openai.OpenAI(base_url=f"{srv.url}/v1", api_key="mock-key", max_retries=0)

        @capture(kind="tool")
        def lookup(q: str) -> str:
            return f"result for {q}"

        def step(i: int) -> None:
            r = client.chat.completions.create(
                model="gpt-4o-mini", messages=[{"role": "user", "content": f"question {i}"}]
            )
            lookup(r.choices[0].message.content or "")

        for i in range(20):  # warm-up
            step(i)
        times, gc_overlap = [], []
        for i in range(n):
            t0 = time.perf_counter()
            step(i)
            t1 = time.perf_counter()
            times.append((t1 - t0) * 1000)
            gc_overlap.append(gc_p.overlaps(t0, t1))
        if use_init:
            import telltale  # noqa: PLC0415

            telltale.flush() if hasattr(telltale, "flush") else None
    print(
        json.dumps(
            {"init": use_init, "ms": times, "gc": gc_overlap, "max_gc_ms": gc_p.max_pause * 1000}
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
