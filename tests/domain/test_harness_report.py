from datetime import datetime

from standup_copilot.domain.entities.pricing import Pricing
from standup_copilot.domain.entities.trust import AgentRun
from standup_copilot.domain.repositories.trust_sources import RunLogReader
from standup_copilot.domain.usecases.build_harness_report import BuildHarnessReport

BEFORE, AFTER = datetime(2026, 12, 5), datetime(2026, 12, 11)
P = Pricing(in_per_mtok=1.0, out_per_mtok=10.0)


class Runs(RunLogReader):
    def __init__(self, runs):
        self.runs = runs

    def list_runs(self):
        return self.runs


def run(agent="langgraph", when=AFTER, calls=((1_000_000, 0), (1_000_000, 100_000)),
        **kw):
    tin = sum(c[0] for c in calls)
    tout = sum(c[1] for c in calls)
    return AgentRun(agent, when, model_calls=len(calls), tokens_in=tin, tokens_out=tout,
                    call_tokens=tuple(calls), **kw)


def report(runs):
    caps = {"extraction": 0.4, "research": 0.4, "brief": 0.75}
    return BuildHarnessReport(Runs(runs), P, caps.get,
                              harness_from=datetime(2026, 12, 10)).execute()


def test_before_and_after_periods_count_what_each_guard_did():
    rep = report([
        run(when=BEFORE, outages=1),  # an outage with no retry: lost
        run(when=BEFORE, accepted=True, rejections=("item 0: source_quote not found in transcript",)),
        run(when=BEFORE, rejections=("bad", "bad")),  # gave up
        run(when=AFTER, retries=2, accepted=True),  # recovered by retry
        run(when=AFTER, retries=2, outages=1),  # retries ran out
        run(when=AFTER, run_error="cost budget reached: $0.41 of $0.40"),
        run(when=AFTER, run_error="max_steps reached"),
        run(when=AFTER, accepted=True),
    ])
    before, after = rep.periods
    assert (before.label, before.runs, before.lost_to_outage, before.retries_fired) == (
        "before 10 Dec", 3, 1, 0)
    assert (before.rejected_submits, before.invented_quotes, before.gave_up) == (3, 1, 1)
    assert (before.with_output, before.first_try_rate) == (2, 0.0)
    assert (after.runs, after.retries_fired, after.recovered_by_retry, after.lost_to_outage) == (
        5, 4, 1, 1)
    assert (after.capped_by_cost, after.capped_by_steps) == (1, 1)
    assert after.first_try_rate == 1.0


def test_cost_split_shows_where_the_money_goes():
    rep = report([run(agent="brief", calls=((1_000_000, 0), (1_000_000, 100_000))),
                  run(agent="projects", calls=((500_000, 0),)), run(agent="raw", calls=())])
    brief, projects = rep.costs  # runs without a model call are skipped
    # brief: in $2.00, out $1.00 -> $3.00; first call $1.00
    assert (brief.agent, brief.runs, brief.mean_cost, brief.max_cost) == ("brief", 1, 3.0, 3.0)
    assert round(brief.input_share, 3) == 0.667 and round(brief.first_call_share, 3) == 0.333
    assert brief.cap == 0.75 and projects.cap is None


def test_no_runs_no_periods():
    assert report([]).periods == () and report([]).costs == ()
