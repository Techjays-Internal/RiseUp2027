"""Step-by-step trace: one line on the console and one JSON line on disk per step."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .env import ROOT
from .term import paint

KIND_COLOUR = {"model": "cyan", "tool": "green", "guard": "yellow", "error": "red"}


class Tracer:
    def __init__(self, run_name: str, quiet: bool = False):
        self.dir = ROOT / "runs" / f"{time.strftime('%Y%m%d-%H%M%S')}-{run_name}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "trace.jsonl"
        self.quiet = quiet
        self.step = 0
        self.events: list[dict] = []
        # The agent's own spend.
        self.own = {"prompt_tokens": 0, "completion_tokens": 0, "cached_tokens": 0,
                    "model_calls": 0, "latency_ms": 0}

    def log(self, kind: str, name: str, detail, usage: dict | None = None, latency_ms: int = 0) -> None:
        self.step += 1
        ev = {"step": self.step, "kind": kind, "name": name, "detail": detail,
              "usage": usage or {}, "latency_ms": latency_ms, "time": time.strftime("%H:%M:%S")}
        self.events.append(ev)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        if kind == "model" and usage:
            self.own["model_calls"] += 1
            self.own["latency_ms"] += latency_ms
            for k in ("prompt_tokens", "completion_tokens", "cached_tokens"):
                self.own[k] += usage.get(k, 0)
        if not self.quiet:
            tok = ""
            if usage:
                tok = f" | tokens in={usage.get('prompt_tokens', 0)} out={usage.get('completion_tokens', 0)}"
            lat = f" | {latency_ms} ms" if latency_ms else ""
            text = detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)
            if len(text) > 230:
                text = text[:230] + " ..."
            if kind == "tool" and isinstance(detail, dict) and (detail.get("error") or detail.get("accepted") is False):
                text = paint(text, "yellow")   # the desk said no to this call
            print(f"{paint(f'[{self.step:02d}]', 'dim')} {paint(f'{kind:<6}', KIND_COLOUR.get(kind, 'bold'), 'bold')} "
                  f"{paint(f'{name:<16}', 'bold')} {text}{paint(tok + lat, 'dim')}", flush=True)

    def save(self, filename: str, obj) -> Path:
        p = self.dir / filename
        p.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
        return p
