"""Step-by-step trace of every run: model calls, tool calls, results, tokens and latency."""

import json
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from cia import config


def _clip(value, limit=2000):
    """Keep traces readable: long strings are cut, everything else is kept as is."""
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + f"... [{len(value) - limit} more chars]"
    return value


def cost_usd(tokens_in: int, tokens_out: int) -> float:
    """API-equivalent cost of one model call at the configured per-million-token prices."""
    return round((tokens_in * config.PRICE_IN_PER_MTOK
                  + tokens_out * config.PRICE_OUT_PER_MTOK) / 1_000_000, 6)


class Tracer:
    """Collects every step of a run (model calls, tool calls, guards) and saves it as JSON."""
    def __init__(self, agent: str, notice_path: str):
        self.run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.agent = agent
        self.notice_path = str(notice_path)
        self.started = time.time()
        self.events: list[dict] = []
        self._lock = threading.Lock()  # judge calls run in parallel threads

    def log(self, node: str, kind: str, input=None, output=None, tokens_in=0,
            tokens_out=0, latency_ms=0, error=None):
        with self._lock:
            self.events.append({
                "step": len(self.events) + 1,
                "node": node,
                "type": kind,  # "llm" | "tool" | "guard" | "info"
                "input": _clip(input),
                "output": _clip(output),
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "latency_ms": latency_ms,
                "cost_usd": cost_usd(tokens_in, tokens_out),
                "error": error,
            })

    def spend(self) -> tuple[int, float]:
        """Model calls made and API-equivalent cost so far (used by the per-run budget)."""
        with self._lock:
            llm = [e for e in self.events if e["type"] == "llm"]
            return len(llm), sum(e["cost_usd"] for e in llm)

    def summary(self) -> dict:
        llm = [e for e in self.events if e["type"] == "llm"]
        return {
            "steps": len(self.events),
            "llm_calls": len(llm),
            "tool_calls": sum(1 for e in self.events if e["type"] == "tool"),
            "tokens_in": sum(e["tokens_in"] for e in llm),
            "tokens_out": sum(e["tokens_out"] for e in llm),
            "cost_usd": round(sum(e["cost_usd"] for e in llm), 4),
            "llm_latency_s": round(sum(e["latency_ms"] for e in llm) / 1000, 1),
            "wall_time_s": round(time.time() - self.started, 1),
            "errors": sum(1 for e in self.events if e["error"]),
            "budget_hit": any(e["node"] == "budget" for e in self.events),
        }

    def save(self, result: dict) -> Path:
        config.TRACES_DIR.mkdir(exist_ok=True)
        path = config.TRACES_DIR / f"{self.run_id}-{self.agent}.json"
        path.write_text(json.dumps({
            "run_id": self.run_id,
            "agent": self.agent,
            "model": config.LLM_MODEL,
            "notice": self.notice_path,
            "summary": self.summary(),
            "result": result,
            "events": self.events,
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        return path
