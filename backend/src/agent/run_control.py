"""Per-run execution control for the LangGraph agent (Week 2 Day 3).

One RunControl object is created for every agent run and is the single place that holds:
- the run deadline (AGENT_RUN_TIMEOUT_SECONDS, measured with a monotonic clock from the
  start of the run);
- the tool-call limits: per turn, per run, and a separate per-run limit for get_stock_history;
- the per-run cache of successful tool results;
- the execution counters reported in the trace (`RunTrace.execution`).

Nothing here is global or shared between runs: two runs, sequential or concurrent, each get
their own RunControl, so limits, counters and cached results never leak between user requests.

Order of checks for one tool call (ToolRegistry.execute with control=...):
    validation -> admit() [deadline, loop detection, per-turn, per-run, stock limits] -> cache lookup -> tool

Loop detection (Week 2, playbook "same tool with the same arguments repeated"): identical calls
(same tool, same validated arguments, cache hits included) are counted per run. Up to
MAX_IDENTICAL_TOOL_CALLS run normally (the repeat is served from the cache); the next one gets a
`repeated_call` error telling the model it already has the result; one more sets `loop_detected`,
and the graph stops before the next model call with status "loop_detected".
so a cached result can never bypass validation or a limit. Calls rejected by validation are
not counted against the limits; calls served from the cache are, because the limits exist to
stop runaway loops, not only provider traffic.
"""

import copy
import json
import time
from datetime import datetime, timedelta, timezone

STOCK_TOOLS = frozenset({"get_stock_history"})

# Do not start a model call or a provider request with less time than this left in the run.
MIN_SECONDS_TO_START = 1.0


def _error(error_type: str, message: str, **extra) -> dict:
    return {"ok": False, "error": {"type": error_type, "message": message, **extra}}


class RunControl:
    def __init__(self, *, run_id: str, timeout_seconds: float, max_tool_calls_per_turn: int,
                 max_tool_calls_per_run: int, max_stock_calls_per_run: int, max_identical_calls: int = 2,
                 clock=time.monotonic):
        self.run_id = run_id
        self.clock = clock
        self.timeout_seconds = timeout_seconds
        self.started = clock()
        self.deadline = self.started + timeout_seconds
        self.started_at = datetime.now(timezone.utc)
        self.limits = {
            "run_timeout_seconds": timeout_seconds,
            "max_tool_calls_per_turn": max_tool_calls_per_turn,
            "max_tool_calls_per_run": max_tool_calls_per_run,
            "max_stock_calls_per_run": max_stock_calls_per_run,
        }
        self.turn = 0
        self.per_turn: dict[int, int] = {}
        self.admitted = 0          # passed validation and limits (served by the tool or the cache)
        self.stock_calls = 0       # admitted get_stock_history calls
        self.succeeded = 0
        self.failed = 0
        self.rejected_validation = 0
        self.rejected_limit = 0    # per-turn, per-run or stock limit
        self.rejected_deadline = 0
        self.blocked_repeats = 0   # FailedCallGuard
        self.cache_hits = 0
        self.cache_misses = 0
        self.provider_attempts = 0
        self.retries = 0
        self.deadline_exceeded = False
        self._cache: dict[str, dict] = {}
        self.max_identical_calls = max_identical_calls
        self._identical: dict[str, int] = {}
        self.repeated_call_rejections = 0
        self.loop_detected = False
        self.loop_call: str | None = None  # the tool name that looped

    @classmethod
    def from_settings(cls, settings, run_id: str, clock=time.monotonic) -> "RunControl":
        return cls(run_id=run_id, timeout_seconds=settings.agent_run_timeout_seconds,
                   max_tool_calls_per_turn=settings.max_tool_calls_per_turn,
                   max_tool_calls_per_run=settings.max_tool_calls_per_run,
                   max_stock_calls_per_run=settings.max_stock_calls_per_run,
                   max_identical_calls=getattr(settings, "max_identical_tool_calls", 2), clock=clock)

    # ----- deadline -----

    def remaining(self) -> float:
        return self.deadline - self.clock()

    def can_start(self, min_seconds: float = MIN_SECONDS_TO_START) -> bool:
        """True if there is enough time left to start another expensive operation."""
        if self.remaining() >= min_seconds:
            return True
        self.deadline_exceeded = True
        return False

    def elapsed_ms(self) -> float:
        return round((self.clock() - self.started) * 1000, 1)

    # ----- tool admission (called by ToolRegistry.execute after validation) -----

    def start_turn(self, iteration: int) -> None:
        self.turn = iteration
        self.per_turn.setdefault(iteration, 0)

    def admit(self, name: str, arguments: dict) -> dict | None:
        """Return a structured guardrail error if this validated call must not run, else count it."""
        if not self.can_start():
            self.rejected_deadline += 1
            return _error("run_deadline_exceeded",
                          f"The run's time limit of {self.timeout_seconds:g}s was reached, so {name} was not run. "
                          "Answer with the data already retrieved, or say what could not be retrieved.")
        key = self.cache_key(name, arguments)
        seen = self._identical.get(key, 0) + 1
        self._identical[key] = seen
        if seen > self.max_identical_calls:
            self.repeated_call_rejections += 1
            if seen > self.max_identical_calls + 1:
                self.loop_detected, self.loop_call = True, name
            return _error("repeated_call",
                          f"{name} was already called {seen - 1} times in this question with exactly these "
                          "arguments, and its result is in the conversation above. It was not run again. Use "
                          "that result to answer; do not request it again.",
                          limit="identical_calls", repeats=seen - 1, limit_value=self.max_identical_calls)
        turn_count = self.per_turn.get(self.turn, 0)
        if turn_count >= self.limits["max_tool_calls_per_turn"]:
            self.rejected_limit += 1
            return _error("tool_limit_exceeded",
                          f"At most {self.limits['max_tool_calls_per_turn']} tool calls can run in one step; "
                          f"this {name} call was not run. Request fewer tools at a time.",
                          limit="per_turn", limit_value=self.limits["max_tool_calls_per_turn"])
        if self.admitted >= self.limits["max_tool_calls_per_run"]:
            self.rejected_limit += 1
            return _error("tool_limit_exceeded",
                          f"The limit of {self.limits['max_tool_calls_per_run']} tool calls for this question was "
                          f"reached; this {name} call was not run. Answer with the data already retrieved.",
                          limit="per_run", limit_value=self.limits["max_tool_calls_per_run"])
        if name in STOCK_TOOLS and self.stock_calls >= self.limits["max_stock_calls_per_run"]:
            self.rejected_limit += 1
            return _error("stock_limit_exceeded",
                          f"The limit of {self.limits['max_stock_calls_per_run']} stock data requests for this "
                          "question was reached (Alpha Vantage has a small daily quota); this call was not run.",
                          limit="stock_per_run", limit_value=self.limits["max_stock_calls_per_run"])
        self.per_turn[self.turn] = turn_count + 1
        self.admitted += 1
        if name in STOCK_TOOLS:
            self.stock_calls += 1
        return None

    # ----- per-run cache of successful results -----

    @staticmethod
    def cache_key(name: str, arguments: dict) -> str:
        """Deterministic key from the tool name and the VALIDATED (normalised) arguments."""
        return name + "|" + json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def cache_get(self, name: str, arguments: dict) -> dict | None:
        cached = self._cache.get(self.cache_key(name, arguments))
        if cached is None:
            self.cache_misses += 1
            return None
        self.cache_hits += 1
        result = copy.deepcopy(cached)  # callers can never mutate the cached copy
        result["cached"] = True
        return result

    def cache_put(self, name: str, arguments: dict, result: dict) -> None:
        if isinstance(result, dict) and result.get("ok") is True:  # successful results only
            self._cache[self.cache_key(name, arguments)] = copy.deepcopy(result)

    # ----- outcome counters (called once per tool call by run_tools) -----

    def record(self, execution) -> None:
        if execution.ok:
            self.succeeded += 1
        else:
            self.failed += 1
            error_type = execution.result.get("error", {}).get("type")
            if error_type in ("invalid_arguments", "unknown_tool"):
                self.rejected_validation += 1
            elif error_type == "repeated_call_blocked":
                self.blocked_repeats += 1
        for attempt in execution.attempts:
            if attempt.get("outcome") != "not_started_deadline":
                self.provider_attempts += 1
            if attempt.get("decision") == "retry":
                self.retries += 1

    # ----- summary -----

    def snapshot(self, status: str | None = None) -> dict:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at.isoformat(timespec="milliseconds"),
            "deadline_at": (self.started_at + timedelta(seconds=self.timeout_seconds)).isoformat(timespec="milliseconds"),
            "limits": dict(self.limits),
            "deadline_exceeded": self.deadline_exceeded,
            "tool_calls": {
                "admitted": self.admitted,
                "succeeded": self.succeeded,
                "failed": self.failed,
                "per_turn": {str(k): v for k, v in sorted(self.per_turn.items())},
                "stock_calls": self.stock_calls,
                "rejected_validation": self.rejected_validation,
                "rejected_limit": self.rejected_limit,
                "rejected_deadline": self.rejected_deadline,
                "blocked_repeats": self.blocked_repeats,
            },
            "cache": {"hits": self.cache_hits, "misses": self.cache_misses},
            "loop_detection": {"max_identical_calls": self.max_identical_calls,
                               "repeated_call_rejections": self.repeated_call_rejections,
                               "loop_detected": self.loop_detected},
            "provider_attempts": self.provider_attempts,
            "retries": self.retries,
            "final_status": status,
            "duration_ms": self.elapsed_ms(),
        }
