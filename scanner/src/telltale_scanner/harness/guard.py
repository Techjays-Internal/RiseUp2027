"""Run guard for one scan (H03-T03/T04): step cap, node-visit cap, cost cap, loop guard.

Caps come from ``harness.*`` in config. When a cap trips, the guard records one stop reason;
the graph skips the remaining work, goes to ``write`` (instrument runs) or ends (dry runs),
commits nothing, and the scan report carries the reason and a partial result. Thread-safe:
the discovery nodes run in parallel.
"""

from __future__ import annotations

import re
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

STEP_CAP = "step_cap"
NODE_CAP = "node_visit_cap"
COST_CAP = "cost_cap"
LOOP = "loop_detected"


@dataclass
class RunGuard:
    max_steps: int = 60
    max_node_visits: int = 10
    max_cost_usd: float = 1.0
    fix_attempts: int = 3
    loop_repeat: int = 2
    steps: int = 0
    visits: Counter = field(default_factory=Counter)
    node_ms: dict[str, float] = field(default_factory=dict)
    stop_kind: str | None = None
    stop_reason: str | None = None
    stopped_at: str | None = None
    attempts: list[tuple[str, str]] = field(default_factory=list)  # (patch sig, failures sig)
    pending: tuple[str, str, str | None] | None = None  # a stop to apply after the node in flight
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @classmethod
    def from_settings(cls, settings: Any) -> RunGuard:
        h = settings.harness
        return cls(
            max_steps=h.max_steps,
            max_node_visits=h.max_node_visits,
            max_cost_usd=h.max_cost_usd,
            fix_attempts=h.fix_attempts,
            loop_repeat=h.loop_repeat_threshold,
        )

    @property
    def stopped(self) -> bool:
        return self.stop_reason is not None

    def stop(self, kind: str, reason: str, node: str | None = None) -> None:
        with self._lock:
            if self.stop_reason is None:  # the first reason wins
                self.stop_kind, self.stop_reason, self.stopped_at = kind, reason, node

    def defer_stop(self, kind: str, reason: str, node: str | None = None) -> None:
        """A stop that takes effect at the next decision point (after the attempt in flight
        is verified), e.g. a loop found by the self-sensor on the patch call."""
        with self._lock:
            if self.pending is None and self.stop_reason is None:
                self.pending = (kind, reason, node)

    def apply_pending(self) -> bool:
        """Turn a deferred stop into the run's stop. True when it did."""
        with self._lock:
            pending, self.pending = self.pending, None
        if pending is None:
            return False
        self.stop(*pending)
        return True

    def clear_pending(self) -> None:
        with self._lock:
            self.pending = None

    # --- steps --------------------------------------------------------------------------

    def enter(self, node: str) -> bool:
        """Count a node visit. False when the run is (now) stopped and the node must skip.
        ``steps`` and ``visits`` count only the visits that ran."""
        with self._lock:
            if self.stop_reason is not None:
                return False
            over_steps = self.steps + 1 > self.max_steps
            over_node = self.visits[node] + 1 > self.max_node_visits
            if not over_steps and not over_node:
                self.steps += 1
                self.visits[node] += 1
                return True
        if over_steps:
            self.stop(
                STEP_CAP,
                f"step cap reached: {self.max_steps} graph steps (harness.max_steps); "
                f"stopped before {node}",
                node,
            )
        else:
            self.stop(
                NODE_CAP,
                f"node visit cap reached: {node} ran {self.max_node_visits} times "
                "(harness.max_node_visits)",
                node,
            )
        return False

    def timed(self, node: str, started: float) -> None:
        with self._lock:
            self.node_ms[node] = self.node_ms.get(node, 0.0) + (time.monotonic() - started) * 1000

    # --- cost ---------------------------------------------------------------------------

    def allow_llm(self, spent_usd: float, estimate_usd: float, node: str | None = None) -> bool:
        """False (and stop) when the next call would push the run past the cost cap."""
        if self.stopped:
            return False
        if spent_usd + estimate_usd > self.max_cost_usd:
            self.stop(
                COST_CAP,
                f"cost cap reached: ${spent_usd:.4f} spent, next call ≈ ${estimate_usd:.4f} "
                f"would pass ${_usd(self.max_cost_usd)} (harness.max_cost_usd)",
                node,
            )
            return False
        return True

    def remaining_usd(self, spent_usd: float) -> float:
        return max(0.0, self.max_cost_usd - spent_usd)

    # --- loop guard ---------------------------------------------------------------------

    def observe_attempt(self, attempt: int, patch_sig: str, failures: list[str]) -> bool:
        """Record a patch ⇄ verify attempt. True (and stop) when the last ``loop_repeat``
        attempts produced the same patch and the same verify failures: no progress."""
        fsig = "|".join(sorted(_normalise(f) for f in failures))
        with self._lock:
            self.attempts.append((patch_sig, fsig))
            tail = self.attempts[-self.loop_repeat :]
        if len(tail) >= self.loop_repeat and len(set(tail)) == 1 and failures:
            self.stop(
                LOOP,
                f"loop detected: attempts {attempt - self.loop_repeat + 1}–{attempt} made the "
                "same patch and failed verify the same way (no progress); stopped the fix loop",
                "verify",
            )
            return True
        return False

    def summary(self) -> dict[str, Any]:
        return {
            "caps": {
                "max_steps": self.max_steps,
                "max_node_visits": self.max_node_visits,
                "max_cost_usd": self.max_cost_usd,
                "fix_attempts": self.fix_attempts,
                "loop_repeat_threshold": self.loop_repeat,
            },
            "steps": self.steps,
            "visits": dict(self.visits),
            "node_ms": {k: round(v, 1) for k, v in self.node_ms.items()},
            "stop_kind": self.stop_kind,
            "stop_reason": self.stop_reason,
            "stopped_at": self.stopped_at,
        }


_VOLATILE = [
    (re.compile(r"attempt-\d+"), "attempt-N"),
    (re.compile(r"0x[0-9a-f]{6,}"), "0x…"),
    (re.compile(r"\d+(\.\d+)?s\b"), "Ns"),
    (re.compile(r"/[^\s:'\"]*/(patches|snapshots)/[^\s:'\"]*"), "<work>"),
]


def _usd(x: float) -> str:
    return f"{x:.2f}" if x >= 0.01 else f"{x:.4f}"


def _normalise(failure: str) -> str:
    """Failure text without volatile parts (attempt dirs, addresses, timings)."""
    for rx, sub in _VOLATILE:
        failure = rx.sub(sub, failure)
    return failure
