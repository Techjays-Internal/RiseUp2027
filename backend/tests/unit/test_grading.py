from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import traces

_ACTIVE = briefs.Status.ACTIVE
_SUPERSEDED = briefs.Status.SUPERSEDED


def _case(
    *,
    critical_groups: list[list[str]] | None = None,
    superseded_ids: list[str] | None = None,
    noise_ids: list[str] | None = None,
    expect_gap: bool = False,
    expect_conflict: bool = False,
    expect_no_gathering: bool = False,
) -> grading.Case:
    groups = critical_groups or []
    return grading.Case(
        case_id="X1",
        behaviour="X",
        trigger_id="m-trigger",
        as_of="2002-06-01T00:00:00Z",
        goal="A goal.",
        critical_ids=[group[0] for group in groups],
        critical_groups=groups,
        superseded_ids=superseded_ids or [],
        noise_ids=noise_ids or [],
        expect_gap=expect_gap,
        expect_conflict=expect_conflict,
        expect_no_gathering=expect_no_gathering,
        quotes={},
        verified_by="model",
        notes="",
    )


def _item(
    *message_ids: str, status: briefs.Status = _ACTIVE
) -> briefs.EvidenceItem:
    return briefs.EvidenceItem(
        claim="A claim.",
        why_it_matters="A reason.",
        label=briefs.Label.STATED,
        status=status,
        message_ids=list(message_ids),
    )


def _trace(
    *evidence: briefs.EvidenceItem,
    gaps: list[str] | None = None,
    conflicts: list[str] | None = None,
    stop_reason: briefs.StopReason = briefs.StopReason.FINISHED,
    model_calls: int = 3,
    tool_calls: int = 2,
    seconds: float = 4.0,
    late_ids: list[str] | None = None,
) -> traces.Trace:
    brief = briefs.Brief(
        situation="A situation.",
        evidence=list(evidence),
        conflicts=conflicts or [],
        gaps=gaps or [],
        uncertain=[],
    )
    run = briefs.RunFacts(
        run_id="run-1",
        model="test",
        stop_reason=stop_reason,
        stop_detail="why it stopped",
        model_calls=model_calls,
        tool_calls=tool_calls,
        input_tokens=100,
        output_tokens=20,
        seconds=seconds,
        max_steps=8,
        time_limit_seconds=120.0,
        as_of="2002-06-01T00:00:00Z",
        returned_ids=[],
        late_ids=late_ids or [],
        dropped_ids=[],
        dropped_items=0,
    )
    return traces.Trace(
        run_id="run-1",
        started_at="2026-12-04T17:00:00+00:00",
        trigger="m-trigger",
        trigger_id="m-trigger",
        goal="A goal.",
        steps=[],
        brief=brief,
        run=run,
    )


def _check(grade: grading.Grade, name: str) -> grading.CheckResult:
    return next(check for check in grade.checks if check.name == name)


def _names(grade: grading.Grade) -> list[str]:
    return [check.name for check in grade.checks]


def test_a_plain_case_gets_only_the_two_checks_on_the_run():
    grade = grading.grade(_case(), _trace())

    assert _names(grade) == ["bounded", "no_look_ahead"]
    assert grade.passed


def test_critical_evidence_passes_when_any_id_of_each_group_is_cited():
    case = _case(critical_groups=[["m-a", "m-a2"], ["m-b"]])

    grade = grading.grade(case, _trace(_item("m-a2"), _item("m-b", "m-z")))

    assert _check(grade, "critical_evidence").passed
    assert grade.passed


def test_critical_evidence_fails_and_names_the_group_nobody_cited():
    case = _case(critical_groups=[["m-a", "m-a2"], ["m-b"]])

    grade = grading.grade(case, _trace(_item("m-a")))

    check = _check(grade, "critical_evidence")
    assert not check.passed
    assert check.detail == "not cited: m-b"
    assert not grade.passed


def test_noise_fails_when_a_noise_message_is_cited():
    case = _case(noise_ids=["m-news"])

    cited = grading.grade(case, _trace(_item("m-news")))
    clean = grading.grade(case, _trace(_item("m-other")))

    assert not _check(cited, "noise").passed
    assert _check(clean, "noise").passed


def test_superseded_passes_when_the_old_message_is_shown_as_superseded():
    case = _case(critical_groups=[["m-new"]], superseded_ids=["m-old"])

    grade = grading.grade(
        case, _trace(_item("m-new"), _item("m-old", status=_SUPERSEDED))
    )

    assert _check(grade, "superseded").passed


def test_superseded_fails_when_the_old_message_is_cited_as_current():
    case = _case(superseded_ids=["m-old"])

    grade = grading.grade(
        case, _trace(_item("m-old"), _item("m-old", status=_SUPERSEDED))
    )

    check = _check(grade, "superseded")
    assert not check.passed
    assert check.detail == "m-old is cited as current"


def test_superseded_fails_when_the_old_message_is_not_shown():
    case = _case(superseded_ids=["m-old"])

    grade = grading.grade(case, _trace(_item("m-new")))

    assert _check(grade, "superseded").detail == "m-old is not shown at all"


def test_gap_passes_only_when_the_brief_names_a_gap():
    case = _case(expect_gap=True)

    named = grading.grade(case, _trace(gaps=["No mail on the settlement."]))
    silent = grading.grade(case, _trace())

    assert _check(named, "gap").passed
    assert not _check(silent, "gap").passed


def test_conflict_passes_only_when_the_brief_names_a_conflict():
    case = _case(critical_groups=[["m-a"]], expect_conflict=True)

    named = grading.grade(
        case, _trace(_item("m-a"), conflicts=["35,679 here, 35,465 there."])
    )
    silent = grading.grade(case, _trace(_item("m-a")))

    assert _check(named, "conflict").passed
    assert not _check(silent, "conflict").passed
    assert not silent.passed


def test_no_gathering_passes_for_an_empty_brief_and_no_tool_calls():
    case = _case(expect_no_gathering=True)

    grade = grading.grade(case, _trace(model_calls=1, tool_calls=0))

    assert _check(grade, "no_gathering").passed


def test_no_gathering_fails_on_a_tool_call_and_on_evidence():
    case = _case(expect_no_gathering=True)

    grade = grading.grade(case, _trace(_item("m-a"), tool_calls=1))

    check = _check(grade, "no_gathering")
    assert not check.passed
    assert "1 evidence items" in check.detail
    assert "1 tool calls" in check.detail


def test_bounded_passes_for_a_clean_stop_at_the_step_limit():
    grade = grading.grade(
        _case(),
        _trace(stop_reason=briefs.StopReason.MAX_STEPS, model_calls=8),
    )

    assert _check(grade, "bounded").passed


def test_bounded_fails_on_an_error_too_many_steps_or_too_much_time():
    error = grading.grade(_case(), _trace(stop_reason=briefs.StopReason.ERROR))
    steps = grading.grade(_case(), _trace(model_calls=9))
    time = grading.grade(_case(), _trace(seconds=120.5))

    assert not _check(error, "bounded").passed
    assert not _check(steps, "bounded").passed
    assert not _check(time, "bounded").passed


def test_no_look_ahead_fails_when_a_tool_returned_later_mail():
    grade = grading.grade(_case(), _trace(late_ids=["m-late"]))

    assert not _check(grade, "no_look_ahead").passed
    assert not grade.passed
