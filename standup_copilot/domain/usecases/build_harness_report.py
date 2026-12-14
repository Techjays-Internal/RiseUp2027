"""What the Week 2 harness actually did in real runs, read from the traces.

* Before vs after the harness went in: runs lost to a gateway outage, retries
  fired, runs that recovered, runs stopped by a cost or step cap, rejected
  submissions and runs that gave up.
* Where the cost goes, per agent: input vs output tokens, first model call vs
  the rest, and how close the most expensive run came to its cap.
"""
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from standup_copilot.domain.entities.pricing import Pricing
from standup_copilot.domain.entities.trust import AgentRun
from standup_copilot.domain.repositories.trust_sources import RunLogReader
from standup_copilot.domain.rules.budget import COST_BUDGET_ERROR
from standup_copilot.domain.usecases.build_trust_report import is_invented_quote

STEP_LIMIT_ERROR = "max_steps reached"
# which cost cap applies to which traced agent (traces are named after the engine)
CAP_OF_AGENT = {"langgraph": "extraction", "raw": "extraction",
                "research": "research", "brief": "brief"}


@dataclass(frozen=True)
class PeriodStats:
    label: str
    runs: int
    lost_to_outage: int  # a model call failed for good and nothing was accepted
    retries_fired: int
    recovered_by_retry: int  # retried at least once, and the run still finished
    capped_by_cost: int
    capped_by_steps: int
    rejected_submits: int
    invented_quotes: int
    gave_up: int  # every submission rejected
    with_output: int  # runs that submitted something
    rejected_runs: int  # runs with at least one rejected submission

    @property
    def first_try_rate(self) -> float:
        return ((self.with_output - self.rejected_runs) / self.with_output
                if self.with_output else 0.0)


@dataclass(frozen=True)
class CostSplit:
    agent: str
    runs: int
    mean_cost: float
    max_cost: float
    input_share: float  # of the cost
    first_call_share: float  # of the cost
    cap: float | None  # the per-run cap this agent runs under now


@dataclass(frozen=True)
class HarnessReport:
    periods: tuple[PeriodStats, ...]
    costs: tuple[CostSplit, ...]


def _period(label: str, runs: list[AgentRun]) -> PeriodStats:
    with_output = [r for r in runs if r.accepted or r.rejections]
    return PeriodStats(
        label=label, runs=len(runs),
        lost_to_outage=sum(r.outages > 0 and not r.accepted for r in runs),
        retries_fired=sum(r.retries for r in runs),
        recovered_by_retry=sum(r.retries > 0 and r.outages == 0 for r in runs),
        capped_by_cost=sum(r.run_error.startswith(COST_BUDGET_ERROR) for r in runs),
        capped_by_steps=sum(r.run_error == STEP_LIMIT_ERROR for r in runs),
        rejected_submits=sum(len(r.rejections) for r in runs),
        invented_quotes=sum(is_invented_quote(x) for r in runs for x in r.rejections),
        gave_up=sum(bool(r.rejections) and not r.accepted for r in runs),
        with_output=len(with_output),
        rejected_runs=sum(bool(r.rejections) for r in with_output))


def _cost_split(agent: str, runs: list[AgentRun], pricing: Pricing,
                cap: float | None) -> CostSplit:
    costs = [pricing.cost(r.tokens_in, r.tokens_out) for r in runs]
    total = sum(costs)
    inputs = sum(pricing.cost(r.tokens_in, 0) for r in runs)
    first = sum(pricing.cost(*r.call_tokens[0]) for r in runs if r.call_tokens)
    return CostSplit(agent, len(runs), total / len(runs), max(costs),
                     inputs / total if total else 0.0, first / total if total else 0.0, cap)


class BuildHarnessReport:
    def __init__(self, runs: RunLogReader, pricing: Pricing,
                 cap_for: Callable[[str], float | None], harness_from: datetime) -> None:
        """``harness_from``: when retries, cost caps and outcome logging went in."""
        self._runs, self._pricing = runs, pricing
        self._cap_for, self._from = cap_for, harness_from

    def execute(self) -> HarnessReport:
        runs = sorted(self._runs.list_runs(), key=lambda r: r.started_at)
        caps = {name: self._cap_for(name) for name in set(CAP_OF_AGENT.values())}
        before = [r for r in runs if r.started_at < self._from]
        after = [r for r in runs if r.started_at >= self._from]
        periods = tuple(p for p in (
            _period(f"before {self._from:%d %b}", before),
            _period(f"from {self._from:%d %b}", after)) if p.runs)
        by_agent: dict[str, list[AgentRun]] = defaultdict(list)
        for r in runs:
            if r.model_calls:
                by_agent[r.agent].append(r)
        costs = tuple(_cost_split(a, rs, self._pricing, caps.get(CAP_OF_AGENT.get(a, "")))
                      for a, rs in sorted(by_agent.items()))
        return HarnessReport(periods, costs)
