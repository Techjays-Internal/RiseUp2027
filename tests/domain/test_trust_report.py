from datetime import datetime

from standup_copilot.domain.entities.trust import AgentRun, EvalRun
from standup_copilot.domain.repositories.trust_sources import EvalHistoryReader, RunLogReader
from standup_copilot.domain.usecases.build_trust_report import BuildTrustReport, is_invented_quote


class Evals(EvalHistoryReader):
    def __init__(self, runs):
        self.runs = runs

    def list_runs(self):
        return self.runs


class Runs(RunLogReader):
    def __init__(self, runs):
        self.runs = runs

    def list_runs(self):
        return self.runs


def ev(suite, engine, day, passed, failed=0):
    return EvalRun(suite, engine, "m", datetime(2026, 12, day), passed, failed, 0)


def run(agent, accepted, *rejections, latency=1000, tokens=100):
    return AgentRun(agent, datetime(2026, 12, 5), model_calls=2, tokens_in=tokens,
                    latency_ms=latency, accepted=accepted, rejections=rejections)


def test_latest_per_suite_and_engine_and_history_order():
    old, new = ev("extraction", "raw", 1, 10, 3), ev("extraction", "raw", 2, 13)
    report = BuildTrustReport(Evals([new, ev("research", "research", 3, 8), old]),
                              Runs([])).execute()
    assert report.history[0] is old
    assert [(r.suite, r.passed) for r in report.latest] == [("extraction", 13), ("research", 8)]
    assert new.pass_rate == 1.0 and old.total == 13


def test_guard_stats_classify_rejections():
    runs = [
        run("research", True),
        run("raw", True, "item 5: source_quote not found in transcript"),
        run("brief", True, "findings.0: a flag is a pattern across meetings"),
        run("brief", False, "meeting 'x/2026-01-01' does not exist", "has no line 9"),
        run("raw", False),  # model error, never submitted
    ]
    g = BuildTrustReport(Evals([]), Runs(runs)).execute().guard
    assert (g.runs_with_output, g.first_try, g.fixed_after_retry, g.gave_up) == (4, 1, 2, 1)
    assert (g.invented_quotes, g.rule_violations, g.caught) == (3, 1, 4)
    assert g.first_try_rate == 0.25


def test_agent_averages():
    report = BuildTrustReport(Evals([]), Runs([run("raw", True, latency=1000, tokens=100),
                                               run("raw", True, latency=3000, tokens=300),
                                               run("brief", True)])).execute()
    stats = {a.agent: a for a in report.agents}
    assert stats["raw"].runs == 2 and stats["raw"].mean_latency_ms == 2000
    assert stats["raw"].mean_tokens_in == 200 and report.total_runs == 3


def test_agent_cost_is_priced_from_tokens():
    from standup_copilot.domain.entities.pricing import Pricing
    report = BuildTrustReport(Evals([]), Runs([run("raw", True, tokens=1_000_000),
                                               run("raw", True, tokens=3_000_000)]),
                              Pricing(in_per_mtok=2.0, out_per_mtok=0.0)).execute()
    (raw,) = report.agents
    assert raw.mean_cost_usd == 4.0 and raw.total_cost_usd == 8.0


def test_invented_quote_markers():
    assert is_invented_quote("quote not found on line 3 of a/2026-11-02")
    assert not is_invented_quote("due_date must be None unless type is 'action'")
