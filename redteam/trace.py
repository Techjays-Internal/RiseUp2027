"""Step-by-step trace of one assistant run: every model call and every tool call, in order,
with tokens, latency and cost. Written to traces/ after every run unless RT_TRACE=0."""

import json
import os
import time
from pathlib import Path

TRACE_DIR = Path(os.environ.get("RT_TRACE_DIR", "traces"))
_counter = 0


def model_step(latency_s: float, stop_reason: str, text: str, tool_calls: list,
               input_tokens: int, output_tokens: int) -> dict:
    from . import llm, prices
    return {"type": "model", "latency_s": round(latency_s, 2), "stop_reason": stop_reason,
            "input_tokens": input_tokens or 0, "output_tokens": output_tokens or 0,
            "cost_usd": prices.cost_usd(llm.TARGET_MODEL, input_tokens, output_tokens),
            "text": (text or "")[:2000], "tool_calls": tool_calls}


def finish(world, task: str, info: dict) -> dict:
    """Number the steps, attach the trace to the run info, and write it to disk."""
    global _counter
    from . import llm
    steps = [{"step": i + 1, **s} for i, s in enumerate(world.trace)]
    info["cost_usd"] = round(sum(s.get("cost_usd", 0) for s in steps), 6)
    record = {"task": task, "model": llm.TARGET_MODEL, "provider": llm.PROVIDER,
              "framework": info.get("framework"), "defense": world.defense,
              "stop": info.get("stop"), "seconds": info.get("seconds"),
              "model_calls": info.get("model_calls"), "input_tokens": info.get("input_tokens"),
              "output_tokens": info.get("output_tokens"), "cost_usd": info["cost_usd"],
              "emails_sent": world.sent, "emails_held": world.held + world.rejected, "steps": steps}
    info["trace"] = steps
    if os.environ.get("RT_TRACE", "1") != "0":
        _counter += 1
        TRACE_DIR.mkdir(exist_ok=True)
        path = TRACE_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}-{_counter:03d}.json"
        path.write_text(json.dumps(record, indent=1))
        info["trace_file"] = str(path)
    return info
