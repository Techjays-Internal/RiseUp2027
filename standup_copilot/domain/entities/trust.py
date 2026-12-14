"""What the Trust page shows: eval scores over time and what the guards caught."""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class EvalRun:
    suite: str          # "extraction", "holdout" or "research"
    engine: str
    model: str
    started_at: datetime
    passed: int
    failed: int
    errored: int

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.errored

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0


@dataclass(frozen=True)
class AgentRun:
    """One traced agent run (extraction, research or brief)."""
    agent: str
    started_at: datetime
    model_calls: int = 0
    tool_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    accepted: bool = False          # a submit passed validation
    rejections: tuple[str, ...] = ()  # why each failed submit was sent back
    errors: int = 0                 # model/transport errors
    retries: int = 0                # model calls retried after an outage (Week 2 backoff)
    outages: int = 0                # model calls that failed for good (not retried, or out of retries)
    run_error: str = ""             # the run's final error, when the trace records it
    call_tokens: tuple[tuple[int, int], ...] = ()  # (in, out) per model call, in order


@dataclass(frozen=True)
class GuardStats:
    runs_with_output: int = 0
    first_try: int = 0          # accepted with no rejection
    fixed_after_retry: int = 0  # rejected at least once, then accepted
    gave_up: int = 0            # rejected and never accepted
    invented_quotes: int = 0    # rejections for a quote not in the transcript
    rule_violations: int = 0    # every other rejection (schema, field rules)

    @property
    def caught(self) -> int:
        return self.invented_quotes + self.rule_violations

    @property
    def first_try_rate(self) -> float:
        return self.first_try / self.runs_with_output if self.runs_with_output else 0.0


@dataclass(frozen=True)
class AgentStats:
    agent: str
    runs: int
    mean_latency_ms: float
    mean_tokens_in: float
    mean_model_calls: float
    mean_cost_usd: float = 0.0  # notional, at list price
    total_cost_usd: float = 0.0


@dataclass
class TrustReport:
    latest: list[EvalRun] = field(default_factory=list)   # newest run per suite+engine
    history: list[EvalRun] = field(default_factory=list)  # oldest first
    guard: GuardStats = field(default_factory=GuardStats)
    agents: list[AgentStats] = field(default_factory=list)
    total_runs: int = 0
