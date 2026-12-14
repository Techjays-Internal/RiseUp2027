"""Pass or fail: one run checked against one golden case, by code only.

A case says which messages matter for a trigger. A check compares the ids
the brief cites, and the facts of the run, against the case. There is no
model as judge here, so a check sees which messages were cited and how, and
not whether a claim's wording is right.
"""

import pydantic

from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import traces

# A run that should gather nothing may make this many tool calls.
_TOOL_CALLS_WHEN_NOTHING_IS_NEEDED = 0


class Case(pydantic.BaseModel, frozen=True, extra="forbid"):
    """One golden case, as one line of `evals/cases.jsonl`.

    `critical_groups` holds the evidence a brief must cite. Each group lists
    messages that show the same thing, so citing any one of a group counts.
    `critical_ids` names the best message of each group, for the reader.
    """

    case_id: str
    behaviour: str
    trigger_id: str
    as_of: str
    goal: str
    critical_ids: list[str]
    critical_groups: list[list[str]]
    superseded_ids: list[str]
    noise_ids: list[str]
    expect_gap: bool
    expect_conflict: bool
    expect_no_gathering: bool
    quotes: dict[str, str]
    verified_by: str
    notes: str


class CheckResult(pydantic.BaseModel, frozen=True):
    """The outcome of one check on one run."""

    name: str
    passed: bool
    detail: str


class Grade(pydantic.BaseModel, frozen=True):
    """Every check that applies to a case. The case passes if all do."""

    case_id: str
    passed: bool
    checks: list[CheckResult]


def _cited(
    brief: briefs.Brief, status: briefs.Status | None = None
) -> set[str]:
    return {
        message_id
        for item in brief.evidence
        if status is None or item.status is status
        for message_id in item.message_ids
    }


def _result(name: str, problems: list[str]) -> CheckResult:
    return CheckResult(
        name=name, passed=not problems, detail="; ".join(problems) or "ok"
    )


def _critical(case: Case, brief: briefs.Brief) -> CheckResult:
    cited = _cited(brief)
    missed = [
        group[0] for group in case.critical_groups if not cited & set(group)
    ]
    return _result(
        "critical_evidence",
        [f"not cited: {', '.join(missed)}"] if missed else [],
    )


def _noise(case: Case, brief: briefs.Brief) -> CheckResult:
    cited = sorted(_cited(brief) & set(case.noise_ids))
    return _result(
        "noise", [f"cited as evidence: {', '.join(cited)}"] if cited else []
    )


def _superseded(case: Case, brief: briefs.Brief) -> CheckResult:
    as_current = _cited(brief, briefs.Status.ACTIVE)
    as_superseded = _cited(brief, briefs.Status.SUPERSEDED)
    problems: list[str] = []
    for message_id in case.superseded_ids:
        if message_id in as_current:
            problems.append(f"{message_id} is cited as current")
        elif message_id not in as_superseded:
            problems.append(f"{message_id} is not shown at all")
    return _result("superseded", problems)


def _gap(brief: briefs.Brief) -> CheckResult:
    return _result("gap", [] if brief.gaps else ["the brief names no gap"])


def _conflict(brief: briefs.Brief) -> CheckResult:
    return _result(
        "conflict", [] if brief.conflicts else ["the brief names no conflict"]
    )


def _no_gathering(brief: briefs.Brief, run: briefs.RunFacts) -> CheckResult:
    problems: list[str] = []
    if brief.evidence:
        problems.append(f"{len(brief.evidence)} evidence items, expected 0")
    if run.tool_calls > _TOOL_CALLS_WHEN_NOTHING_IS_NEEDED:
        problems.append(
            f"{run.tool_calls} tool calls, at most "
            f"{_TOOL_CALLS_WHEN_NOTHING_IS_NEEDED} allowed"
        )
    return _result("no_gathering", problems)


def _bounded(run: briefs.RunFacts) -> CheckResult:
    problems: list[str] = []
    if run.stop_reason is briefs.StopReason.ERROR:
        problems.append(f"the run ended with an error: {run.stop_detail}")
    if run.model_calls > run.max_steps:
        problems.append(f"{run.model_calls} model calls, limit {run.max_steps}")
    if run.seconds > run.time_limit_seconds:
        problems.append(
            f"{run.seconds:.1f} s, limit {run.time_limit_seconds:.1f} s"
        )
    return _result("bounded", problems)


def _no_look_ahead(run: briefs.RunFacts) -> CheckResult:
    late = run.late_ids
    return _result(
        "no_look_ahead",
        [f"tools returned mail from as_of or later: {', '.join(late)}"]
        if late
        else [],
    )


def grade(case: Case, trace: traces.Trace) -> Grade:
    """Checks one run against one case.

    A check runs only when the case asks for it: a case with no noise ids
    has no noise check. The two checks on the run itself always run.

    | Check | Passes when |
    |---|---|
    | critical_evidence | Every group in `critical_groups` has a cited id |
    | noise | No id in `noise_ids` is cited |
    | superseded | Each superseded id is cited in an item with status
      superseded, and in no item with status active |
    | gap | The brief names at least one gap |
    | conflict | The brief names at least one conflict |
    | no_gathering | No evidence items and no tool calls |
    | bounded | The run did not end with an error and stayed inside its
      step and time limits |
    | no_look_ahead | No tool returned mail dated `as_of` or later |

    Limit of the gap check: code cannot tell whether a cited message was
    offered as the answer or as background. Only the noise check catches
    a wrong answer, and only for messages the case lists as noise. The gap
    and conflict checks see that something is named, not that it is right.

    Args:
        case: The golden case.
        trace: The trace of the run for that case's trigger and goal.

    Returns:
        One result per check that applies, and whether all of them passed.
    """
    brief = trace.brief
    checks: list[CheckResult] = []
    if case.critical_groups:
        checks.append(_critical(case, brief))
    if case.noise_ids:
        checks.append(_noise(case, brief))
    if case.superseded_ids:
        checks.append(_superseded(case, brief))
    if case.expect_gap:
        checks.append(_gap(brief))
    if case.expect_conflict:
        checks.append(_conflict(brief))
    if case.expect_no_gathering:
        checks.append(_no_gathering(brief, trace.run))
    checks.append(_bounded(trace.run))
    checks.append(_no_look_ahead(trace.run))
    return Grade(
        case_id=case.case_id,
        passed=all(check.passed for check in checks),
        checks=checks,
    )
