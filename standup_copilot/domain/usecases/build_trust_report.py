"""Builds the Trust page: latest eval scores, history, and what the guards caught."""
from collections import defaultdict

from standup_copilot.domain.entities.pricing import Pricing
from standup_copilot.domain.entities.trust import AgentStats, GuardStats, TrustReport
from standup_copilot.domain.repositories.trust_sources import EvalHistoryReader, RunLogReader

INVENTED_QUOTE_MARKERS = ("not found in transcript", "quote not found", "does not exist",
                          "has no line")


def is_invented_quote(reason: str) -> bool:
    return any(m in reason for m in INVENTED_QUOTE_MARKERS)


class BuildTrustReport:
    def __init__(self, evals: EvalHistoryReader, runs: RunLogReader,
                 pricing: Pricing | None = None) -> None:
        self._pricing = pricing or Pricing()
        self._evals = evals
        self._runs = runs

    def execute(self) -> TrustReport:
        history = sorted(self._evals.list_runs(), key=lambda r: r.started_at)
        latest = {}
        for run in history:
            latest[(run.suite, run.engine)] = run
        runs = self._runs.list_runs()
        return TrustReport(latest=sorted(latest.values(), key=lambda r: (r.suite, r.engine)),
                           history=history, guard=self._guard(runs),
                           agents=self._agents(runs, self._pricing), total_runs=len(runs))

    @staticmethod
    def _guard(runs) -> GuardStats:
        with_output = first = fixed = gave_up = invented = rules = 0
        for run in runs:
            if not run.accepted and not run.rejections:
                continue  # never submitted (e.g. model error): nothing to guard
            with_output += 1
            if run.accepted:
                first += not run.rejections
                fixed += bool(run.rejections)
            else:
                gave_up += 1
            for reason in run.rejections:
                if is_invented_quote(reason):
                    invented += 1
                else:
                    rules += 1
        return GuardStats(with_output, first, fixed, gave_up, invented, rules)

    @staticmethod
    def _agents(runs, pricing: Pricing) -> list[AgentStats]:
        """Cost is priced from tokens here, so traces written before costs were
        logged get one too."""
        groups = defaultdict(list)
        for run in runs:
            groups[run.agent].append(run)
        out = []
        for agent, rs in sorted(groups.items()):
            n = len(rs)
            total = sum(pricing.cost(r.tokens_in, r.tokens_out) for r in rs)
            out.append(AgentStats(agent, n, sum(r.latency_ms for r in rs) / n,
                                  sum(r.tokens_in for r in rs) / n,
                                  sum(r.model_calls for r in rs) / n,
                                  mean_cost_usd=total / n, total_cost_usd=total))
        return out
