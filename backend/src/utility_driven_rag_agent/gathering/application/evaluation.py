"""Runs development cases through one agent or arm: one row per case.

A row holds the code checks of `domain/grading.py` and the facts of the
run. For an arm of the shared pipeline it also holds what the arm found
and what it showed its writer, next to what the case needs.

Two rules keep the numbers honest:

- One case never ends the set. A run that crashes, or a record that
  cannot be read, gives a row that says so, and the next case runs.
- Mail counts as shown only when a writer call was made with it. A run
  whose search failed or was not allowed, or whose writer was stopped by
  a ceiling, showed nothing, whatever it had packed.
- An arm passes a case only with a brief its writer wrote. A stopped
  run fails the case, whatever the brief that code wrote in its place
  happens to satisfy.

Next to pass or fail, a row of an arm holds six separate grades
(`domain/aspects.py`) and, for each thing the case needs, the part of
the run that lost it: search, packing, the writer, or the run's own
stop. Pass or fail does not depend on them.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory_needs
from utility_driven_rag_agent.gathering.domain import traces

# The check an arm run fails when its writer wrote no brief.
BRIEF_WRITTEN = "brief_written"


class Runner(Protocol):
    """Port: something that runs one trigger and returns its trace."""

    async def run(
        self,
        trigger: str,
        *,
        goal: str | None = None,
        as_of: str | None = None,
    ) -> gathering_service.GatheringResult:
        """Runs one trigger end to end."""
        ...


def _flat(text: str) -> str:
    return " ".join(text.split()).lower()


def delivery(
    case: grading.Case,
    record: arms.PipelineRecord,
    stored: Mapping[str, mail.Message] | None = None,
) -> dict[str, Any]:
    """What an arm found and showed its writer, next to what a case needs.

    A group of the case is found when one of its mails is in a merged
    list, and shown when one of its mails was in a writer call. Its
    sentence is shown when the quote of one of its mails is in the text
    of that call: the sentence that matters can reach the writer inside
    a reply that quotes it.

    Mail that was packed for a writer that was never called reached no
    one. It is listed under `packed_ids` and counts for nothing. The
    same holds for a memory slice that was read.

    An arm that reads memory has a second way to the writer: a claim
    of the slice that states the needed sentence (`memory_needs.lacks`).
    The two ways are counted apart, and once together under
    `critical_groups_delivered`. A claim cited at the sentence that
    does not state it is counted under `critical_groups_memory_overlap`
    and is no delivery. Where a sentence stands is read from the stored
    mail, so `stored` is needed for a run whose writer was shown memory.

    Raises:
        ValueError: The run showed memory and no stored mail was given.
    """
    sent = record.writer_input
    shown = list(sent.message_ids) if sent is not None else []
    # Every search that was tried. One that failed found nothing.
    fused = [
        hit.message_id for search in record.searches for hit in search.fused
    ]
    groups = case.critical_groups or [[one] for one in case.critical_ids]
    mails = arms.delivered(record)
    evidence = _flat(" ".join(one.block for one in mails))
    packed = record.packed.mails if record.packed is not None else ()
    refusal = record.refusal
    claims = arms.delivered_memory(record)
    if claims and stored is None:
        raise ValueError(
            "A run that showed memory is counted against the stored mail."
        )
    in_mail = [
        any(
            one in case.quotes and _flat(case.quotes[one]) in evidence
            for one in group
        )
        for group in groups
    ]
    # Credit: a claim shown states the sentence. A claim cited at the
    # sentence that does not state it is counted apart and earns nothing.
    in_memory = [
        bool(memory_needs.stated(claims, group, case.quotes, stored or {}))
        for group in groups
    ]
    overlap_only = [
        not stated
        and bool(memory_needs.carried(claims, group, case.quotes, stored or {}))
        for group, stated in zip(groups, in_memory, strict=True)
    ]
    read = record.memory
    return {
        "arm": record.arm.value,
        "searches_tried": len(record.searches),
        "searches_failed": sum(1 for one in record.searches if one.error),
        "writer_called": sent is not None,
        # Every request to a model, retries included. `model_calls`
        # counts the calls: a call asked again is one call, two requests.
        "model_requests": record.usage.model_requests,
        "refused": (
            f"{refusal.resource.value}: {refusal.detail}"
            if refusal is not None
            else None
        ),
        "packed_ids": [one.message_id for one in packed],
        "shown_ids": shown,
        "critical_groups": len(groups),
        "critical_groups_found": sum(
            1 for group in groups if any(one in fused for one in group)
        ),
        "critical_groups_shown": sum(
            1 for group in groups if any(one in shown for one in group)
        ),
        "critical_groups_quote_shown": sum(in_mail),
        # Memory: read is not shown. Only `claims` reached a writer.
        "memory_snapshot": read.snapshot_id if read is not None else None,
        "memory_allowance_tokens": (
            read.allowance_tokens if read is not None else None
        ),
        "memory_claims_read": (
            len(read.slice.entries) if read is not None else 0
        ),
        "memory_claims_matched": (
            len(read.slice.matched_ids) if read is not None else 0
        ),
        "memory_claims_shown": len(claims),
        "memory_source_ids": (
            list(sent.memory_source_ids) if sent is not None else []
        ),
        "critical_groups_in_memory": sum(in_memory),
        # Near and not there: a claim cited at the sentence that does
        # not state it. No part of any credit.
        "critical_groups_memory_overlap": sum(overlap_only),
        # Either way: the sentence in shown mail, or a claim stating it.
        "critical_groups_delivered": sum(
            1
            for one, other in zip(in_mail, in_memory, strict=True)
            if one or other
        ),
        # Charged when packed, sent or not. Delivered: what was sent.
        "evidence_tokens": record.usage.evidence_tokens,
        "evidence_tokens_delivered": sum(one.tokens for one in mails)
        + (read.tokens if read is not None and claims else 0),
        "memory_tokens_delivered": (
            read.tokens if read is not None and claims else 0
        ),
        "writer_input_sha256": sent.sha256 if sent is not None else None,
        "proposed_input_sha256": (
            record.proposed_input.sha256
            if record.proposed_input is not None
            else None
        ),
    }


def controlled(
    case: grading.Case, record: arms.PipelineRecord
) -> dict[str, Any]:
    """What the controller of arms C to G planned, read and kept.

    Empty for arms A and B. A needed group counts as read when the
    controller was shown one of its mails after a lookup, and as not
    kept when it was read and none of it was kept.

    Shown means sent: mail and advice composed for a decision call
    that a ceiling then refused reached nobody, and count for nothing
    (`arms.decision_sent`). Mail the packer took by rank, because no
    decision was made, is not mail the controller kept.
    """
    steering = record.controller
    if steering is None:
        return {}
    plan = steering.plan
    turns = steering.turns
    groups = case.critical_groups or [[one] for one in case.critical_ids]
    sent = [turn for turn in turns if arms.decision_sent(record, turn)]
    read = {one for turn in sent for one in turn.shown_ids}
    kept = {one for turn in turns for one in turn.kept_ids}
    chosen = {
        one
        for turn in turns
        if turn.kept_by is control.KeptBy.CONTROLLER
        for one in turn.kept_ids
    }
    estimate = steering.estimate
    return {
        "plan_made": plan is not None,
        "plan_sha256": steering.plan_sha256 or None,
        "plan_lookups": len(plan.lookups) if plan is not None else 0,
        "plan_levels": (
            {kind.value: level.value for kind, level in plan.levels().items()}
            if plan is not None
            else None
        ),
        "lookups_run": len(turns),
        "lookups_not_in_plan": sum(
            1 for turn in turns if turn.origin is control.Origin.NEW
        ),
        "lookup_queries": [turn.lookup.query for turn in turns],
        # Asked: the call was made. Made: it gave a usable decision.
        "decisions_asked": len(sent),
        "decisions_made": sum(1 for turn in turns if turn.decision is not None),
        "controller_exit": steering.exit.value,
        # True when a ceiling ended the lookups: no choice of the controller.
        "controller_exit_forced": control.exit_forced(steering),
        "controller_exit_detail": steering.exit_detail,
        # A call of the controller or of the estimator failed, and the
        # run went on without it: not the arm working as meant.
        "degraded": steering.degraded,
        "degraded_notes": list(steering.degraded_notes),
        "controller_calls_refused": list(steering.refused),
        "controller_read_ids": sorted(read),
        "controller_kept_ids": sorted(chosen),
        # Taken by rank, with no decision of the controller behind it.
        "packer_kept_ids": sorted(kept - chosen),
        "critical_groups_read": sum(
            1 for group in groups if any(one in read for one in group)
        ),
        "critical_groups_read_not_kept": sum(
            1
            for group in groups
            if any(one in read for one in group)
            and not any(one in kept for one in group)
        ),
        # Advice: arms E to G. None: the arm has none, or it failed.
        "advice_source": estimate.source.value
        if estimate is not None
        else None,
        "advice_likelihood": (
            {kind.value: value for kind, value in estimate.likelihood.items()}
            if estimate is not None
            else None
        ),
        "advice_seed": estimate.seed if estimate is not None else None,
        "advice_shown": sum(1 for turn in sent if turn.advice is not None),
        # Followed: the decision chose the lookup the advice rated
        # highest. Ran: that lookup then really ran. A ceiling can come
        # between the two.
        "advice_followed": sum(1 for turn in turns if turn.followed is True),
        "advice_followed_ran": control.ran_as_advised(turns),
        "advice_overridden": sum(1 for turn in turns if turn.followed is False),
        "contradictions_noted": len(steering.contradictions),
        "unanswered_at_exit": len(steering.unanswered),
    }


def brief_written(trace: traces.Trace) -> grading.CheckResult | None:
    """Whether the brief of an arm run is one its writer wrote.

    A run that a ceiling or an error stopped has a brief made by code:
    no evidence, and one gap that holds the reason. Graded as a brief,
    it passes every case that expects a gap, and without a search every
    case that needs no lookup. So an arm that ran out of budget would
    score above one that finished. Such a run fails this check, and
    with it its case.

    A run that chose to search nothing and whose writer then wrote the
    brief passes it: the check is about the writer, not about lookups.

    Returns:
        The check, or None for the two older agents: they have no
        writer step, and their grade stays what it was.
    """
    if trace.pipeline is None:
        return None
    run = trace.run
    problems: list[str] = []
    if trace.pipeline.writer_input is None:
        problems.append("the writer was never called")
    if run.stop_reason is not briefs.StopReason.FINISHED:
        problems.append(
            f"the run stopped ({run.stop_reason.value}) and code wrote "
            "the brief"
        )
    return grading.CheckResult(
        name=BRIEF_WRITTEN,
        passed=not problems,
        detail="; ".join(problems) or "ok",
    )


def graded(
    case: grading.Case,
    trace: traces.Trace,
    stored: Mapping[str, mail.Message] | None = None,
) -> dict[str, Any]:
    """The checks and the counts of one finished run.

    `stored` is the source mail by id. A run whose writer was shown
    memory cannot be graded without it.
    """
    run = trace.run
    grade = grading.grade(case, trace)
    written = brief_written(trace)
    checks = [*grade.checks, *([written] if written is not None else [])]
    cited = sorted(
        {one for item in trace.brief.evidence for one in item.message_ids}
    )
    row: dict[str, Any] = {
        "passed": all(check.passed for check in checks),
        "crashed": False,
        "checks": [check.model_dump() for check in checks],
        "model": run.model,
        "stop_reason": run.stop_reason.value,
        "stop_detail": run.stop_detail,
        "model_calls": run.model_calls,
        "tool_calls": run.tool_calls,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "seconds": round(run.seconds, 2),
        "evidence_items": len(trace.brief.evidence),
        "cited_ids": cited,
        "gaps": len(trace.brief.gaps),
        "run_id": run.run_id,
        "scoring": run.scoring,
    }
    # The two older agents record no writer input: they have no such part.
    if trace.pipeline is not None:
        row |= delivery(case, trace.pipeline, stored)
        row |= controlled(case, trace.pipeline)
        row |= {
            # What the checks on the brief alone say, as the two older
            # agents are graded. For a stopped run this is not the grade.
            "brief_checks_passed": grade.passed,
            "late_ids": list(run.late_ids),
            "dropped_ids": list(run.dropped_ids),
        }
    report = aspects.grade(case, trace, stored)
    if report is not None:
        row |= {
            # None: the case does not ask for that aspect.
            "aspects": {one.aspect.value: one.passed for one in report.aspects},
            "lost_at": [stage.value for stage in report.lost_at],
            "aspect_report": report.model_dump(mode="json"),
        }
    return row


# What a row says of a run that gave nothing to grade.
RUN_FAILED = "run_failed"
RECORD_UNREADABLE = "record_unreadable"


def aspect_reports(
    rows: Sequence[dict[str, Any]],
    cases: Mapping[str, grading.Case] | None = None,
) -> list[aspects.Report]:
    """The six-grade reports of the rows of an arm.

    A run that failed has a report too: its case's needs, none of them
    delivered (`aspects.failed`). A row written before that was so has
    none, and is given one here from its case.

    Args:
        rows: The rows of one results file.
        cases: The cases by id, for a failed row saved without a report.

    Raises:
        ValueError: A failed row has no report and its case was not
            given. Leaving it out would drop what its case needs from
            the totals, and the arm would look better for it.
    """
    reports: list[aspects.Report] = []
    for row in rows:
        if "aspect_report" in row:
            reports.append(aspects.Report.model_validate(row["aspect_report"]))
        elif row.get("crashed"):
            case = (cases or {}).get(row["case_id"])
            if case is None:
                raise ValueError(
                    f"The run of {row['case_id']} failed and its row holds "
                    "no report. Give its case, so that what the case "
                    "needs stays in the totals."
                )
            reports.append(
                aspects.failed(
                    case,
                    str(row.get("error", "")),
                    unreadable=row.get("failure") == RECORD_UNREADABLE
                    or str(row.get("error", "")).startswith(_READING),
                )
            )
    return reports


def aspect_lines(
    rows: Sequence[dict[str, Any]],
    cases: Mapping[str, grading.Case] | None = None,
) -> list[str]:
    """The six grades and the fate of needed mail over a set, to print."""
    reports = aspect_reports(rows, cases)
    if not reports:
        return []
    tally = aspects.tally(reports)
    grades, needs = tally["aspects"], tally["needs"]
    lines = ["Separate grades (runs passed of runs the aspect applies to):"]
    lines += [
        f"  {aspect.value:<11} {grades[f'{aspect.value}_passed']:>2} of "
        f"{grades[f'{aspect.value}_graded']}"
        for aspect in aspects.Aspect
    ]
    lines.append(
        f"What the cases need: {needs['needs']} things. Used by the "
        f"brief: {needs['used']} ({needs['used_with_its_sentence']} with "
        "its sentence shown). Reached the writer: "
        f"{needs['reached_the_writer']} (sentence in shown mail "
        f"{needs['sentence_in_mail_shown']}, in a shown memory claim "
        f"{needs['sentence_in_memory_shown']})."
    )
    lost = ", ".join(
        f"{stage.value} {needs[f'lost_at_{stage.value}']}"
        for stage in aspects.Stage
    )
    lines.append(f"  lost at: {lost}. Cannot tell: {needs['cannot_tell']}.")
    if needs["in_failed_runs"] or needs["in_unreadable_records"]:
        lines.append(
            f"  of these, in runs that failed: {needs['in_failed_runs']} "
            "(counted under control). In runs whose record could not be "
            f"read: {needs['in_unreadable_records']} (counted under "
            "cannot tell)."
        )
    return lines


_READING = "reading the run: "


def _crashed(
    error: Exception,
    case: grading.Case,
    *,
    unreadable: bool,
    on_aspects: bool,
) -> dict[str, Any]:
    """The row of a run that gave nothing to grade.

    Two different things, told apart under `failure`: the run itself
    ended in an error, or it ended and its record could not be read.
    Either way the row keeps what its case needs, none of it delivered.
    """
    said = f"{_READING if unreadable else ''}{type(error).__name__}: {error}"
    row: dict[str, Any] = {
        "passed": False,
        "crashed": True,
        "failure": RECORD_UNREADABLE if unreadable else RUN_FAILED,
        "error": said,
        "checks": [],
    }
    if on_aspects:
        report = aspects.failed(
            case, f"{type(error).__name__}: {error}", unreadable=unreadable
        )
        groups = case.critical_groups or [[one] for one in case.critical_ids]
        row |= {
            "critical_groups": len(groups),
            "critical_groups_delivered": 0,
            "aspects": {one.aspect.value: one.passed for one in report.aspects},
            "lost_at": [stage.value for stage in report.lost_at],
            "aspect_report": report.model_dump(mode="json"),
        }
    return row


async def run_case(
    runner: Runner,
    case: grading.Case,
    stored: Mapping[str, mail.Message] | None = None,
    *,
    on_aspects: bool = True,
) -> dict[str, Any]:
    """Runs one case and returns its row. Never raises.

    Args:
        runner: The agent or arm, behind its service.
        case: The case to run.
        stored: The source mail by id, for an arm that shows memory.
        on_aspects: False for the two older agents, which are not
            graded on the six aspects. A failed run of an arm keeps a
            report of what its case needs.
    """
    row: dict[str, Any] = {
        "case_id": case.case_id,
        "behaviour": case.behaviour,
        "verified_by": case.verified_by,
    }
    try:
        result = await runner.run(
            case.trigger_id, goal=case.goal, as_of=case.as_of
        )
    except Exception as error:  # noqa: BLE001  One bad run must not end the set.
        return row | _crashed(
            error, case, unreadable=False, on_aspects=on_aspects
        )
    try:
        return (
            row
            | graded(case, result.trace, stored)
            | {"trace_path": result.trace_path}
        )
    except Exception as error:  # noqa: BLE001  Nor may one unreadable record.
        return (
            row
            | _crashed(error, case, unreadable=True, on_aspects=on_aspects)
            | {"trace_path": result.trace_path}
        )


async def run_cases(
    runner: Runner,
    cases: Sequence[grading.Case],
    *,
    tell: Callable[[dict[str, Any]], None] | None = None,
    stored: Mapping[str, mail.Message] | None = None,
    on_aspects: bool = True,
) -> list[dict[str, Any]]:
    """Runs every case in turn, whatever happened to the ones before.

    Args:
        runner: The agent or arm, behind its service.
        cases: The cases, in the order to run them.
        tell: Called with each row as soon as it is there.
        stored: The source mail by id, for an arm that shows memory.
        on_aspects: False for the two older agents (see `run_case`).

    Returns:
        One row per case, in the same order.
    """
    rows: list[dict[str, Any]] = []
    for case in cases:
        row = await run_case(runner, case, stored, on_aspects=on_aspects)
        if tell is not None:
            tell(row)
        rows.append(row)
    return rows


def line(row: dict[str, Any]) -> str:
    """One row as `make evals` prints it, failed checks below it."""
    verdict = "PASS" if row["passed"] else "FAIL"
    head = f"{verdict}  {row['case_id']:<4}"
    if row["crashed"]:
        what = (
            "the run's record could not be read"
            if row.get("failure") == RECORD_UNREADABLE
            else "the run crashed"
        )
        return f"{head}  {what}: {row['error']}"
    tokens = row["input_tokens"] + row["output_tokens"]
    text = (
        f"{head}  {row['model_calls']} model calls  "
        f"{row['tool_calls']} tool calls  {tokens:>6} tokens  "
        f"{row['seconds']:6.1f} s  {row['stop_reason']}"
    )
    if "arm" in row:
        text += (
            f"  needed mail shown {row['critical_groups_shown']}/"
            f"{row['critical_groups']}, its sentence "
            f"{row['critical_groups_quote_shown']}/{row['critical_groups']}"
        )
        if row.get("memory_snapshot"):
            text += (
                f", in a memory claim {row['critical_groups_in_memory']}/"
                f"{row['critical_groups']} ({row['memory_claims_shown']} "
                "claims shown)"
            )
        if "controller_exit" in row:
            text += (
                f"\n        plan {row['plan_lookups']} lookups, ran "
                f"{row['lookups_run']} ({row['lookups_not_in_plan']} not in "
                f"the plan), {row['decisions_made']} decisions, exit "
                f"{row['controller_exit']}"
            )
            if row["advice_shown"]:
                text += (
                    f", advice from {row['advice_source']} shown "
                    f"{row['advice_shown']}x (followed "
                    f"{row['advice_followed']}, of which ran "
                    f"{row.get('advice_followed_ran', '?')}, overridden "
                    f"{row['advice_overridden']})"
                )
            if row["degraded"]:
                text += "\n        DEGRADED: " + "; ".join(
                    row["degraded_notes"]
                )
        if not row["writer_called"]:
            text += f"\n        the writer was not called: {row['stop_detail']}"
    failed = [check for check in row["checks"] if not check["passed"]]
    lost = [
        f"        lost at {need['lost_at']}: {need['role']} "
        f"{need['message_ids'][0]} ({need['detail']})"
        for need in row.get("aspect_report", {}).get("needs", [])
        if need["lost_at"]
    ]
    return "\n".join(
        [text, *(f"        {c['name']}: {c['detail']}" for c in failed), *lost]
    )
