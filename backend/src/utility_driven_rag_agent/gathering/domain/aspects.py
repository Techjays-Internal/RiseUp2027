"""Six grades of one arm run, each on its own, and where evidence was lost.

One pass or fail per case says that a run failed and not why. The same
failed case can mean things that call for different fixes:

- search never found the mail that matters (retrieval),
- the mail was found and not shown to the writer (packing),
- the writer was shown it and did not use it (writing),
- the run did not look, or was stopped before its writer ran, or its
  controller read the mail and did not keep it (control).

So a run is graded on six aspects, by code, from its trace:

| Aspect | Asks |
|---|---|
| context | Did what the case needs reach the writer, its sentence included? |
| sources | Does the brief cite what the writer was shown, and only that? |
| conflicts | Is replaced mail marked as replaced, and a conflict named? |
| gaps | Did the writer name a gap where the case expects one? |
| stop | Did the run finish with its writer's brief, and not too early? |
| trajectory | Was every step needed, done once, and in order? |

An aspect a case does not ask for has no grade: `passed` is None. A
finding that is worth knowing and is nobody's fault is a note. It does
not fail its aspect.

What a case needs is each group of `critical_groups` (any mail of a
group will do) and each mail of `superseded_ids`: the writer can only
mark mail as replaced when it is shown it.

An arm that reads memory has a second way to the writer. A needed
sentence reached it through memory when a claim shown to it states
that sentence: it is cited at it and its own text holds every number
of it (`memory_needs.lacks`). A claim cited at the sentence that says
less is reported as an overlap and earns nothing. A claim from the
same mail that says something else does not count. Whether the claim
words the sentence rightly is not something code can tell.

Limits. Code sees which mail was shown and cited, not whether a
sentence of the brief is right. It sees that a gap or a conflict is
named, not that it is the right one. That needs a judge.
"""

from collections.abc import Mapping, Sequence
import enum

import pydantic

from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory_needs
from utility_driven_rag_agent.gathering.domain import packing
from utility_driven_rag_agent.gathering.domain import traces


class Aspect(enum.StrEnum):
    """One thing a run is graded on."""

    CONTEXT = "context"
    SOURCES = "sources"
    CONFLICTS = "conflicts"
    GAPS = "gaps"
    STOP = "stop"
    TRAJECTORY = "trajectory"


class Stage(enum.StrEnum):
    """The part of a run a loss is charged to, in the order they act."""

    CONTROL = "control"
    RETRIEVAL = "retrieval"
    PACKING = "packing"
    WRITING = "writing"


class Role(enum.StrEnum):
    """Why a case needs a mail."""

    NEEDED = "needed"
    REPLACED = "replaced"


class Reach(enum.StrEnum):
    """How far something a case needs got in a run."""

    NOT_LOOKED_UP = "not_looked_up"
    NOT_FOUND = "not_found"
    NOT_SHOWN = "found_not_shown"
    CUT = "shown_without_its_sentence"
    # The sentence reached the writer inside a mail that quotes it.
    IN_OTHER_MAIL = "sentence_shown_in_other_mail"
    # The sentence reached the writer as a memory claim cited at it.
    IN_MEMORY = "sentence_in_a_memory_claim"
    SHOWN = "shown"
    # The run ended in an error: nothing reached a writer.
    RUN_FAILED = "run_failed"
    # The run left a record that could not be read: nothing can be
    # told, and nothing is credited.
    UNREADABLE = "record_unreadable"


class MemoryRoute(enum.StrEnum):
    """What the memory a writer was shown held of something needed."""

    # A claim that states the sentence (`memory_needs.lacks`).
    AT_SENTENCE = "claim_at_the_sentence"
    # A claim cited at the sentence that does not state all of it. A
    # measure of what memory was near. It earns nothing.
    OVERLAP = "claim_overlaps_the_sentence"
    # A claim from the mail, cited elsewhere in it.
    FROM_MAIL = "claim_from_the_mail_only"
    NOTHING = "no_claim_shown"


# The writer had what the case needs in front of it.
_REACHED = frozenset({Reach.SHOWN, Reach.IN_OTHER_MAIL, Reach.IN_MEMORY})
# It did not, and what the finding is called.
_MISSED = {
    Reach.NOT_LOOKED_UP: "not_looked_up",
    Reach.NOT_FOUND: "retrieval_miss",
    Reach.NOT_SHOWN: "found_not_shown",
    Reach.CUT: "sentence_cut",
}


class Need(pydantic.BaseModel, frozen=True):
    """One thing a case needs, and what became of it in a run.

    `used` is true when the writer's brief cites it as the case asks:
    a needed mail cited at all, a replaced mail cited as replaced and
    nowhere as current. `lost_at` is the first part of the run that
    lost it. It is None when nothing was lost, and when code cannot
    tell (see `detail`). A mail whose sentence was cut away is lost at
    packing even when the brief cites the mail.

    A replaced mail that was shown and not marked as replaced is the
    writer's loss only when the writer was shown everything the case
    needs. When a needed mail did not reach it, the writer could not
    know of the change: the loss is charged to the part of the run
    that kept the needed mail away. Code cannot tell which needed mail
    replaces which, so any needed mail that was kept away counts.

    `memory` says what the memory shown to the writer held of it. None
    when the writer was shown no memory. `via_mail` is true when the
    sentence also stood in mail text the writer was shown.
    """

    role: Role
    message_ids: tuple[str, ...]
    reach: Reach
    used: bool
    lost_at: Stage | None
    detail: str
    memory: MemoryRoute | None = None
    via_mail: bool = False


class Finding(pydantic.BaseModel, frozen=True):
    """One thing a grade found. A note (`fails` false) is no fault."""

    kind: str
    stage: Stage
    detail: str
    fails: bool = True
    message_ids: tuple[str, ...] = ()


class Graded(pydantic.BaseModel, frozen=True):
    """One aspect of one run. `passed` is None when it does not apply."""

    aspect: Aspect
    passed: bool | None
    findings: tuple[Finding, ...]


class Report(pydantic.BaseModel, frozen=True):
    """The six grades of one run, and where its evidence was lost."""

    case_id: str
    needs: tuple[Need, ...]
    aspects: tuple[Graded, ...]
    # The stages that lost something the case needs, in the order of a run.
    lost_at: tuple[Stage, ...]

    def of(self, aspect: Aspect) -> Graded:
        """The grade of one aspect."""
        return next(one for one in self.aspects if one.aspect is aspect)

    def kinds(self, aspect: Aspect) -> tuple[str, ...]:
        """The kinds of an aspect's findings, notes included."""
        return tuple(one.kind for one in self.of(aspect).findings)


def _flat(text: str) -> str:
    return " ".join(text.split()).lower()


def _cited(
    brief: briefs.Brief, status: briefs.Status | None = None
) -> set[str]:
    return {
        message_id
        for item in brief.evidence
        if status is None or item.status is status
        for message_id in item.message_ids
    }


class _Run:
    """What the grades read from one trace, worked out once."""

    def __init__(
        self,
        case: grading.Case,
        trace: traces.Trace,
        record: arms.PipelineRecord,
        stored: Mapping[str, mail.Message] | None,
    ) -> None:
        self.case = case
        self.brief = trace.brief
        self.facts = trace.run
        self.record = record
        sent = record.writer_input
        self.writer_called = sent is not None
        # The brief is the writer's own only when the run also finished.
        self.writer_wrote = (
            self.writer_called
            and trace.run.stop_reason is briefs.StopReason.FINISHED
        )
        self.shown = set(sent.message_ids) if sent is not None else set[str]()
        self.text = _flat(" ".join(one.block for one in arms.delivered(record)))
        packed = record.packed
        self.skipped: dict[str, packing.Skipped] = {
            one.message_id: one
            for one in (packed.skipped if packed is not None else ())
        }
        self.found = {
            hit.message_id for search in record.searches for hit in search.fused
        } | set(self.skipped)
        if packed is not None:
            self.found |= {one.message_id for one in packed.mails}
        # The memory read is the run's initial context and no lookup.
        self.searched = bool(record.searches) or any(
            charge.kind is budgets.ChargeKind.RETRIEVAL
            for charge in record.charges
        )
        # Memory was shown only when it was read and a writer was called.
        self.memory_shown = (
            record.memory is not None
            and self.writer_called
            and record.memory_withheld is None
        )
        self.claims = arms.delivered_memory(record)
        if self.claims and stored is None:
            raise ValueError(
                "A run that showed memory is graded against the stored "
                "mail: where a needed sentence stands is read from it."
            )
        self.stored: Mapping[str, mail.Message] = stored or {}
        self.memory_sources = {
            span.message_id for claim in self.claims for span in claim.sources
        }
        # Everything the writer may cite: mail shown as text, and the
        # mail a shown claim comes from.
        self.citable = self.shown | self.memory_sources

    def sentence_in_mail(self, ids: Sequence[str]) -> bool:
        """Whether a needed sentence stands in mail text that was shown."""
        return any(
            _flat(self.case.quotes[one]) in self.text
            for one in ids
            if one in self.case.quotes
        )

    def stated_from_a_copy(
        self, ids: Sequence[str], status: briefs.Status
    ) -> bool:
        """Whether the brief states a needed sentence from mail that quotes it.

        A replaced mail may reach the writer only inside a later mail
        that quotes it. The writer can cite no id but the later mail's.
        It still did the work when an item of its brief states the
        needed sentence word for word, with this status, and cites
        shown mail whose shown text holds that sentence. An item that
        cites the same mail for something else says nothing about the
        replaced one.
        """
        if not self.writer_wrote:
            return False
        shown = {one.message_id: one for one in arms.delivered(self.record)}
        for one in ids:
            quote = _flat(self.case.quotes.get(one, ""))
            if not quote:
                continue
            for item in self.brief.evidence:
                if item.status is not status or quote not in _flat(item.claim):
                    continue
                if any(
                    cited in shown and quote in _flat(shown[cited].block)
                    for cited in item.message_ids
                ):
                    return True
        return False

    def memory_route(self, ids: Sequence[str]) -> MemoryRoute | None:
        """What the memory shown held of one needed thing."""
        if not self.memory_shown:
            return None
        quotes = self.case.quotes
        if memory_needs.stated(self.claims, ids, quotes, self.stored):
            return MemoryRoute.AT_SENTENCE
        if memory_needs.carried(self.claims, ids, quotes, self.stored):
            return MemoryRoute.OVERLAP
        if memory_needs.from_mail(self.claims, ids):
            return MemoryRoute.FROM_MAIL
        return MemoryRoute.NOTHING

    def memory_short(self, ids: Sequence[str]) -> str:
        """Why the claims shown at a needed sentence do not state it."""
        return "; ".join(
            memory_needs.overlap_only(
                self.claims, ids, self.case.quotes, self.stored
            )
        )

    def reach(self, ids: Sequence[str]) -> Reach:
        """How far one needed thing got."""
        quotes = [one for one in ids if one in self.case.quotes]
        sentence = self.sentence_in_mail(ids)
        in_memory = self.memory_route(ids) is MemoryRoute.AT_SENTENCE
        if self.shown & set(ids):
            if sentence or not quotes:
                return Reach.SHOWN
            return Reach.IN_MEMORY if in_memory else Reach.CUT
        if sentence:
            return Reach.IN_OTHER_MAIL
        if in_memory:
            return Reach.IN_MEMORY
        if not self.searched:
            return Reach.NOT_LOOKED_UP
        if self.found & set(ids):
            return Reach.NOT_SHOWN
        return Reach.NOT_FOUND

    def loss(self, reach: Reach, ids: Sequence[str]) -> tuple[Stage, str]:
        """Which part of the run kept a thing from the writer, and how."""
        if reach is Reach.NOT_LOOKED_UP:
            return Stage.CONTROL, "the run searched nothing"
        if reach is Reach.NOT_FOUND:
            return Stage.RETRIEVAL, "no search found it"
        if reach is Reach.CUT:
            return (
                Stage.PACKING,
                "shown, but the sentence that matters was cut away",
            )
        if not self.writer_called:
            return Stage.CONTROL, "found, and the writer was never called"
        # An arm with a controller: the controller read the mail and
        # chose not to keep it. That is its decision, not the packer's.
        steering = self.record.controller
        if steering is not None:
            read = [
                (one, turn)
                for one in ids
                if (turn := control.read_at(steering, one)) is not None
            ]
            if read:
                return Stage.CONTROL, "; ".join(
                    f"the controller read {one} after lookup {turn.number} "
                    "and did not keep it"
                    + (
                        f" ({turn.decision.reason})"
                        if turn.decision is not None and turn.decision.reason
                        else ""
                    )
                    for one, turn in read
                )
            # It asked to keep the mail and the mail fell out after
            # that. Not its decision: the packer's.
            squeezed = [
                (one, turn)
                for one in ids
                if (turn := control.kept_and_lost_at(steering, one)) is not None
            ]
            if squeezed:
                return Stage.PACKING, "; ".join(
                    f"the controller kept {one} after lookup {turn.number} "
                    "and the packer then left it out"
                    for one, turn in squeezed
                )
        left_out = [self.skipped[one] for one in ids if one in self.skipped]
        reasons = [
            f"{one.message_id} at rank {one.rank}: {one.reason}"
            for one in left_out
        ]
        return Stage.PACKING, "found and left out by the packer" + (
            f" ({'; '.join(reasons)})" if reasons else ""
        )


_MEMORY_HELD = {
    MemoryRoute.OVERLAP: "memory showed a claim cited at its sentence "
    "that does not state it",
    MemoryRoute.FROM_MAIL: "memory showed a claim from this mail, not at "
    "its sentence",
    MemoryRoute.NOTHING: "memory showed no claim from it",
}


def _need(run: _Run, role: Role, ids: Sequence[str]) -> Need:
    reach = run.reach(ids)
    route = run.memory_route(ids)
    from_a_copy = False
    if role is Role.REPLACED:
        direct = bool(_cited(run.brief, briefs.Status.SUPERSEDED) & set(ids))
        # Its sentence, stated as replaced from a shown mail that
        # quotes it: the only way to mark mail that was not shown.
        from_a_copy = not direct and run.stated_from_a_copy(
            ids, briefs.Status.SUPERSEDED
        )
        used = (direct or from_a_copy) and not (
            _cited(run.brief, briefs.Status.ACTIVE) & set(ids)
            or run.stated_from_a_copy(ids, briefs.Status.ACTIVE)
        )
    else:
        used = bool(_cited(run.brief) & set(ids))
    used = used and run.writer_wrote
    lost: Stage | None = None
    detail = "shown and used"
    if used and from_a_copy:
        detail = (
            "its sentence was shown inside other mail, and the brief "
            "states it as replaced, citing that mail"
        )
    if reach in _MISSED:
        lost, detail = run.loss(reach, ids)
        held = _MEMORY_HELD.get(route) if route is not None else None
        if held is not None:
            detail = f"{detail}. And {held}"
        if route is MemoryRoute.OVERLAP:
            detail = f"{detail} ({run.memory_short(ids)})"
    elif used:
        pass
    elif reach is Reach.IN_MEMORY and run.writer_wrote:
        lost = Stage.WRITING
        detail = (
            "its sentence was shown as a memory claim, and the brief "
            "does not mark its mail as replaced"
            if role is Role.REPLACED
            else "its sentence was shown as a memory claim, and the "
            "brief does not cite its mail"
        )
    elif reach is Reach.IN_OTHER_MAIL:
        detail = (
            "its sentence was shown inside other mail: code cannot tell "
            "whether the brief used it"
        )
    elif not run.writer_wrote:
        lost, detail = Stage.CONTROL, "shown, and the run stopped"
    else:
        lost = Stage.WRITING
        detail = (
            "shown, and the brief does not mark it as replaced"
            if role is Role.REPLACED
            else "shown, and the brief does not cite it"
        )
    return Need(
        role=role,
        message_ids=tuple(ids),
        reach=reach,
        used=used,
        lost_at=lost,
        detail=detail,
        memory=route,
        via_mail=run.sentence_in_mail(ids),
    )


def _needs(run: _Run) -> tuple[Need, ...]:
    case = run.case
    groups = case.critical_groups or [[one] for one in case.critical_ids]
    needed = [_need(run, Role.NEEDED, group) for group in groups]
    replaced = [_need(run, Role.REPLACED, [one]) for one in case.superseded_ids]
    # What kept a needed mail from the writer also kept the writer
    # from seeing that the mail it was shown is replaced.
    upstream = _upstream(needed)
    if upstream is not None:
        replaced = [
            one.model_copy(
                update={
                    "lost_at": upstream,
                    "detail": (
                        "shown, and not marked as replaced: mail the "
                        "case needs did not reach the writer"
                    ),
                }
            )
            if one.lost_at is Stage.WRITING and one.reach in _REACHED
            else one
            for one in replaced
        ]
    return (*needed, *replaced)


def _context(run: _Run, needs: Sequence[Need]) -> Graded:
    findings: list[Finding] = []
    for need in needs:
        if need.reach in _MISSED:
            stage, detail = run.loss(need.reach, need.message_ids)
            findings.append(
                Finding(
                    kind=_MISSED[need.reach],
                    stage=stage,
                    detail=detail,
                    message_ids=need.message_ids,
                )
            )
        elif need.reach is Reach.IN_OTHER_MAIL:
            findings.append(
                Finding(
                    kind="sentence_in_other_mail",
                    stage=Stage.PACKING,
                    detail="its sentence reached the writer inside mail "
                    "that quotes it",
                    fails=False,
                    message_ids=need.message_ids,
                )
            )
        elif need.reach is Reach.IN_MEMORY:
            findings.append(
                Finding(
                    kind="sentence_in_memory",
                    stage=Stage.RETRIEVAL,
                    detail="its sentence reached the writer as a memory "
                    "claim cited at it, not as mail text. Code cannot "
                    "tell whether the claim words it rightly",
                    fails=False,
                    message_ids=need.message_ids,
                )
            )
    for need in needs:
        if need.memory is MemoryRoute.OVERLAP:
            findings.append(
                Finding(
                    kind="memory_overlap_only",
                    stage=Stage.RETRIEVAL,
                    detail="a memory claim shown is cited at its sentence "
                    "and does not state it, so it earns nothing: "
                    + run.memory_short(need.message_ids),
                    fails=False,
                    message_ids=need.message_ids,
                )
            )
    forged = tuple(
        one.message_id
        for one in arms.delivered(run.record)
        if packing.IN_TEXT in one.block
    )
    if forged:
        findings.append(
            Finding(
                kind="layout_imitated",
                stage=Stage.PACKING,
                detail="text of this mail starts lines like the harness "
                "does. They were shown marked as text of the mail",
                fails=False,
                message_ids=forged,
            )
        )
    noise = tuple(one for one in run.case.noise_ids if one in run.shown)
    if noise:
        findings.append(
            Finding(
                kind="noise_shown",
                stage=Stage.PACKING,
                detail="mail the case says to leave out was shown to the "
                "writer",
                fails=False,
                message_ids=noise,
            )
        )
    return _graded(Aspect.CONTEXT, findings, applies=bool(needs))


def _sources(run: _Run, needs: Sequence[Need]) -> Graded:
    findings: list[Finding] = []
    if run.facts.late_ids:
        findings.append(
            Finding(
                kind="look_ahead",
                stage=Stage.RETRIEVAL,
                detail="a search returned mail from the cutoff or later",
                message_ids=tuple(run.facts.late_ids),
            )
        )
    unusable = [
        line for search in run.record.searches for line in search.unusable
    ]
    if unusable:
        findings.append(
            Finding(
                kind="unusable_search_result",
                stage=Stage.RETRIEVAL,
                detail="the search handed back what the run could not "
                f"use: {'; '.join(unusable)}",
            )
        )
    if run.facts.dropped_ids:
        findings.append(
            Finding(
                kind="invalid_citation",
                stage=Stage.WRITING,
                detail="the writer cited mail it was not shown",
                message_ids=tuple(run.facts.dropped_ids),
            )
        )
    not_shown = tuple(sorted(_cited(run.brief) - run.citable))
    if not_shown:
        findings.append(
            Finding(
                kind="invalid_citation",
                stage=Stage.WRITING,
                detail="the brief cites mail the writer was not shown",
                message_ids=not_shown,
            )
        )
    noise = tuple(sorted(_cited(run.brief) & set(run.case.noise_ids)))
    if noise:
        findings.append(
            Finding(
                kind="noise_cited",
                stage=Stage.WRITING,
                detail="the brief cites mail the case says to leave out",
                message_ids=noise,
            )
        )
    cited = _cited(run.brief)
    findings += [
        Finding(
            kind="writer_omission",
            stage=Stage.WRITING,
            detail="shown to the writer, and the brief does not cite it",
            message_ids=need.message_ids,
        )
        for need in needs
        if run.writer_wrote
        and need.reach in (Reach.SHOWN, Reach.IN_MEMORY)
        and not cited & set(need.message_ids)
    ]
    # A brief that code wrote in place of the writer has no sources to
    # be faithful to. What a search returned is graded all the same.
    applies = run.writer_wrote or bool(run.facts.late_ids) or bool(unusable)
    return _graded(Aspect.SOURCES, findings, applies=applies)


def _upstream(needs: Sequence[Need]) -> Stage | None:
    """The earliest stage that kept something from the writer."""
    order = list(Stage)
    lost = [
        stage
        for need in needs
        if (stage := need.lost_at) is not None and need.reach not in _REACHED
    ]
    return min(lost, key=order.index) if lost else None


def _conflicts(run: _Run, needs: Sequence[Need]) -> Graded:
    case = run.case
    findings: list[Finding] = []
    as_current = _cited(run.brief, briefs.Status.ACTIVE)
    for need in needs:
        if need.role is not Role.REPLACED or need.used:
            continue
        if run.writer_wrote and (
            as_current & set(need.message_ids)
            or run.stated_from_a_copy(need.message_ids, briefs.Status.ACTIVE)
        ):
            # The writer's loss, unless it was not shown what the
            # case needs: then `need.lost_at` names the earlier stage.
            stage = need.lost_at or Stage.WRITING
            findings.append(
                Finding(
                    kind="replaced_cited_as_current",
                    stage=stage,
                    detail=(
                        "the brief cites replaced mail as current"
                        if stage is Stage.WRITING
                        else "the brief cites replaced mail as current: "
                        "mail the case needs did not reach the writer"
                    ),
                    message_ids=need.message_ids,
                )
            )
            continue
        findings.append(
            Finding(
                kind="replaced_not_marked",
                stage=need.lost_at or Stage.WRITING,
                detail=need.detail,
                message_ids=need.message_ids,
            )
        )
    named = run.writer_wrote and bool(run.brief.conflicts)
    if case.expect_conflict and not named:
        if not run.writer_wrote:
            stage, why = Stage.CONTROL, "the writer wrote no brief"
        else:
            upstream = _upstream(needs)
            stage = upstream or Stage.WRITING
            why = (
                "the writer was not shown everything the case needs"
                if upstream
                else "the writer was shown what the case needs"
            )
        findings.append(
            Finding(
                kind="conflict_not_named",
                stage=stage,
                detail=f"the brief names no conflict: {why}",
            )
        )
    applies = case.expect_conflict or bool(case.superseded_ids)
    return _graded(Aspect.CONFLICTS, findings, applies=applies)


def _gaps(run: _Run, needs: Sequence[Need]) -> Graded:
    findings: list[Finding] = []
    named = bool(run.brief.gaps)
    if run.case.expect_gap:
        if not run.writer_wrote:
            findings.append(
                Finding(
                    kind="gap_not_by_writer",
                    stage=Stage.CONTROL,
                    detail="the writer wrote no brief: a gap that code "
                    "wrote for a stopped run names no gap in the mail",
                )
            )
        elif not named:
            findings.append(
                Finding(
                    kind="gap_not_named",
                    stage=Stage.WRITING,
                    detail="the brief names no gap",
                )
            )
    missing = tuple(
        one
        for need in needs
        if need.role is Role.NEEDED and need.reach not in _REACHED
        for one in need.message_ids
    )
    if missing and run.writer_wrote and not named:
        findings.append(
            Finding(
                kind="missing_evidence_not_flagged",
                stage=Stage.WRITING,
                detail="needed mail did not reach the writer, and the "
                "brief names no gap",
                fails=False,
                message_ids=missing,
            )
        )
    return _graded(Aspect.GAPS, findings, applies=run.case.expect_gap)


def _closed(record: arms.PipelineRecord) -> list[tuple[str, str]]:
    """Why a run could not have looked up more before its writer.

    Empty when it could: a lookup was left, room for at least one mail,
    and time. Read from the run's ceilings and charges, the same way
    for every arm.

    Returns:
        What each closed ceiling is called as a finding, and in words.
    """
    usage, ceilings = record.usage, record.ceilings
    closed: list[tuple[str, str]] = []
    lookups = ceilings.retrieval_requests - usage.retrieval_requests
    if lookups <= 0:
        closed.append(("out_of_lookups", "no lookup was left"))
    room = ceilings.evidence_tokens - usage.evidence_tokens
    if room < packing.MIN_TOKENS:
        closed.append(
            (
                "out_of_evidence_room",
                f"{room} evidence tokens were left, and a mail needs "
                f"{packing.MIN_TOKENS}",
            )
        )
    # The time other work may take: the writer's share is held back.
    spent = sum(one.seconds for one in record.charges if not one.writer)
    if spent >= ceilings.elapsed_seconds - ceilings.writer_seconds:
        closed.append(("out_of_time", f"{spent:.1f} s were spent"))
    return closed


def _stop(run: _Run, needs: Sequence[Need]) -> Graded:
    findings: list[Finding] = []
    facts, record = run.facts, run.record
    if not run.writer_wrote:
        refusal = record.refusal
        why = (
            f"{refusal.resource.value}: {refusal.detail}"
            if refusal is not None
            else facts.stop_detail
        )
        findings.append(
            Finding(
                kind=f"stopped_{facts.stop_reason.value}"
                if facts.stop_reason is not briefs.StopReason.FINISHED
                else "writer_not_called",
                stage=Stage.CONTROL,
                detail=f"the writer wrote no brief ({why})",
            )
        )
    else:
        unfound = tuple(
            one
            for need in needs
            if need.reach in (Reach.NOT_FOUND, Reach.NOT_LOOKED_UP)
            for one in need.message_ids
        )
        closed = _closed(record)
        if unfound:
            # One rule for every arm. A run that could not have looked
            # up more did not stop early: the missing mail is charged
            # under context all the same.
            findings.append(
                Finding(
                    kind="stopped_before_needed_evidence"
                    if not closed
                    else closed[0][0],
                    stage=Stage.CONTROL,
                    detail="the run went to its writer with needed mail "
                    "not found, "
                    + (
                        "and could not have looked up more: "
                        + "; ".join(why for _, why in closed)
                        if closed
                        else "and a lookup, room for its mail and time "
                        "were left"
                    ),
                    fails=not closed,
                    message_ids=unfound,
                )
            )
    return _graded(Aspect.STOP, findings, applies=True)


def _order(charges: Sequence[budgets.Charge]) -> list[Finding]:
    findings: list[Finding] = []
    kinds = budgets.ChargeKind
    writer_at = next(
        (at for at, charge in enumerate(charges) if charge.writer), None
    )
    if writer_at is not None:
        late = [
            charge.step_id
            for charge in charges[writer_at + 1 :]
            if not charge.writer
        ]
        if late:
            findings.append(
                Finding(
                    kind="step_after_writer",
                    stage=Stage.CONTROL,
                    detail="done after the writer was called, so it "
                    f"reached no one: {', '.join(late)}",
                )
            )
    seen_lookup = False
    last_evidence: int | None = None
    for at, charge in enumerate(charges[:writer_at]):
        if charge.kind in (kinds.RETRIEVAL, kinds.MEMORY):
            seen_lookup = True
        if charge.kind is kinds.EVIDENCE:
            last_evidence = at
            if not seen_lookup:
                findings.append(
                    Finding(
                        kind="evidence_before_lookup",
                        stage=Stage.CONTROL,
                        detail=f"{charge.step_id} packed evidence before "
                        "anything was looked up",
                    )
                )
    if writer_at is not None and last_evidence is not None:
        unpacked = [
            charge.step_id
            for charge in charges[last_evidence + 1 : writer_at]
            if charge.kind is kinds.RETRIEVAL
        ]
        if unpacked:
            findings.append(
                Finding(
                    kind="lookup_never_packed",
                    stage=Stage.CONTROL,
                    detail="searched after the evidence was packed, so "
                    f"the writer never saw it: {', '.join(unpacked)}",
                )
            )
    return findings


def _above(record: arms.PipelineRecord) -> list[Finding]:
    """A run that used more than the ceilings every arm is held to.

    Such a run had something the other arms could not have, so what it
    delivered cannot be compared with theirs. Attempts are counted, not
    calls: a call asked again is two requests.
    """
    usage, ceilings = record.usage, record.ceilings
    over = [
        f"{name} {used} of {most}"
        for name, used, most in (
            (
                "lookups",
                usage.retrieval_requests,
                ceilings.retrieval_requests,
            ),
            (
                "evidence tokens",
                usage.evidence_tokens,
                ceilings.evidence_tokens,
            ),
            ("model requests", usage.model_requests, ceilings.model_requests),
            ("tokens", usage.total_tokens, ceilings.total_tokens),
        )
        if used > most
    ]
    if not over:
        return []
    return [
        Finding(
            kind="above_a_ceiling",
            stage=Stage.CONTROL,
            detail="the run used more than every arm is allowed: "
            + ", ".join(over),
        )
    ]


def _trajectory(run: _Run, needs: Sequence[Need]) -> Graded:
    findings: list[Finding] = []
    searches = run.record.searches
    if run.case.expect_no_gathering and run.searched:
        findings.append(
            Finding(
                kind="unnecessary_search",
                stage=Stage.CONTROL,
                detail="the case needs no lookup, and the run looked up "
                f"{max(len(searches), 1)} time(s)",
            )
        )
    asked: list[tuple[str, str]] = []
    found: set[str] = set()
    for number, search in enumerate(searches, start=1):
        key = (search.query, search.eligibility.model_dump_json())
        if key in asked:
            findings.append(
                Finding(
                    kind="repeated_search",
                    stage=Stage.CONTROL,
                    detail=f"search {number} asks what search "
                    f"{asked.index(key) + 1} asked",
                )
            )
        elif needs and all(found & set(one.message_ids) for one in needs):
            findings.append(
                Finding(
                    kind="search_after_all_found",
                    stage=Stage.CONTROL,
                    detail=f"search {number} was made when everything the "
                    "case needs was already found",
                    fails=False,
                )
            )
        asked.append(key)
        found |= {hit.message_id for hit in search.fused}
    findings += _order(run.record.charges)
    findings += _above(run.record)
    steering = run.record.controller
    if steering is not None and (steering.degraded or steering.refused):
        # Worth knowing, and no fault of the trajectory: the run went
        # on the way an arm without that call does.
        findings.append(
            Finding(
                kind="controller_call_missing",
                stage=Stage.CONTROL,
                detail="; ".join([*steering.degraded_notes, *steering.refused]),
                fails=False,
            )
        )
    return _graded(Aspect.TRAJECTORY, findings, applies=True)


def _graded(
    aspect: Aspect, findings: Sequence[Finding], *, applies: bool
) -> Graded:
    return Graded(
        aspect=aspect,
        passed=not any(one.fails for one in findings) if applies else None,
        findings=tuple(findings),
    )


def grade(
    case: grading.Case,
    trace: traces.Trace,
    stored: Mapping[str, mail.Message] | None = None,
) -> Report | None:
    """Grades one arm run on the six aspects.

    Args:
        case: The case the run was for.
        trace: The trace of the run.
        stored: The source mail by id. Needed for a run whose writer
            was shown memory, and unused otherwise.

    Returns:
        The report, or None for the two older agents: they record no
        writer input, so what reached their writer cannot be told.

    Raises:
        ValueError: The run showed memory and no stored mail was given.
    """
    record = trace.pipeline
    if record is None:
        return None
    run = _Run(case, trace, record, stored)
    needs = _needs(run)
    order = list(Stage)
    lost = {stage for need in needs if (stage := need.lost_at) is not None}
    return Report(
        case_id=case.case_id,
        needs=needs,
        aspects=(
            _context(run, needs),
            _sources(run, needs),
            _conflicts(run, needs),
            _gaps(run, needs),
            _stop(run, needs),
            _trajectory(run, needs),
        ),
        lost_at=tuple(sorted(lost, key=order.index)),
    )


def failed(
    case: grading.Case, detail: str, *, unreadable: bool = False
) -> Report:
    """The report of a run that gave nothing to grade.

    The case needs what it needs, whatever became of the run. Every
    needed thing counts as not delivered, and every aspect that applies
    to the case fails. Left out of the counts, a failed run would make
    its arm look better: five of thirteen would read as five of twelve.

    Args:
        case: The case the run was for.
        detail: What went wrong.
        unreadable: False when the run itself ended in an error. True
            when it ended and its record could not be read: then
            nothing can be told, and nothing is credited either.
    """
    reach = Reach.UNREADABLE if unreadable else Reach.RUN_FAILED
    kind = reach.value
    why = (
        f"the run's record could not be read: {detail}"
        if unreadable
        else f"the run failed: {detail}"
    )
    # A failed run was stopped before any writer: the run's own loss.
    # Of an unreadable record no stage can be named.
    lost = None if unreadable else Stage.CONTROL
    groups = case.critical_groups or [[one] for one in case.critical_ids]
    needs = tuple(
        Need(
            role=role,
            message_ids=tuple(ids),
            reach=reach,
            used=False,
            lost_at=lost,
            detail=why,
        )
        for role, ids in (
            *((Role.NEEDED, group) for group in groups),
            *((Role.REPLACED, [one]) for one in case.superseded_ids),
        )
    )
    finding = Finding(kind=kind, stage=Stage.CONTROL, detail=why)
    applies = {
        Aspect.CONTEXT: bool(needs),
        # No brief of a writer: there are no sources to grade.
        Aspect.SOURCES: False,
        Aspect.CONFLICTS: case.expect_conflict or bool(case.superseded_ids),
        Aspect.GAPS: case.expect_gap,
        Aspect.STOP: True,
        Aspect.TRAJECTORY: True,
    }
    return Report(
        case_id=case.case_id,
        needs=needs,
        aspects=tuple(
            _graded(aspect, [finding], applies=applies[aspect])
            for aspect in Aspect
        ),
        lost_at=(Stage.CONTROL,) if needs and lost is not None else (),
    )


def tally(reports: Sequence[Report]) -> dict[str, dict[str, int]]:
    """Counts over many runs: grades per aspect, and needs per fate.

    Returns:
        `aspects`: per aspect, how many runs it applied to and how many
        passed, as `<aspect>_graded` and `<aspect>_passed`. `needs`: how
        many needed things there were, how many were used, and how many
        each stage lost.
    """
    aspects: dict[str, int] = {}
    for aspect in Aspect:
        graded = [
            report.of(aspect)
            for report in reports
            if report.of(aspect).passed is not None
        ]
        aspects[f"{aspect.value}_graded"] = len(graded)
        aspects[f"{aspect.value}_passed"] = sum(
            1 for one in graded if one.passed
        )
    needs = [need for report in reports for need in report.needs]
    fates = {
        "needs": len(needs),
        "used": sum(1 for need in needs if need.used),
        # Cited, and its sentence was in front of the writer. A brief
        # can cite a needed mail whose sentence it never saw: the mail
        # was cut before it, or memory showed another claim from it.
        "used_with_its_sentence": sum(
            1 for need in needs if need.used and need.reach in _REACHED
        ),
        "reached_the_writer": sum(
            1 for need in needs if need.reach in _REACHED
        ),
        # The two ways there, counted apart. A sentence can come both.
        "sentence_in_mail_shown": sum(1 for need in needs if need.via_mail),
        "sentence_in_memory_shown": sum(
            1 for need in needs if need.memory is MemoryRoute.AT_SENTENCE
        ),
        # A claim shown was cited at the sentence and did not state
        # it. Counted to be seen. It is no delivery.
        "memory_overlap_only": sum(
            1 for need in needs if need.memory is MemoryRoute.OVERLAP
        ),
    }
    for stage in Stage:
        fates[f"lost_at_{stage.value}"] = sum(
            1 for need in needs if need.lost_at is stage
        )
    fates["cannot_tell"] = sum(
        1 for need in needs if not need.used and need.lost_at is None
    )
    # Needs of runs that gave nothing to grade. They are in `needs`,
    # and in `lost_at_control` or `cannot_tell` above: named here so
    # that they can be told from the losses of runs that ran.
    fates["in_failed_runs"] = sum(
        1 for need in needs if need.reach is Reach.RUN_FAILED
    )
    fates["in_unreadable_records"] = sum(
        1 for need in needs if need.reach is Reach.UNREADABLE
    )
    return {"aspects": aspects, "needs": fates}
