"""The arms of the experiment, and what one run of an arm records.

All arms run on one pipeline: the same search, the same packer, the
same writer. They differ in what is added before the writer. ADR
1217-1917 names them A to G. A is the plain baseline: one search, pack,
write. B is A with the memory slice that code picks for the trigger
put in front of the mail, inside the same evidence ceiling. C to G put
a controller in front: a model that plans what to look up (`control`).

A run's record holds what the judge needs: the candidates each path
found, what was shown to the writer, and the writer's exact input. The
experiment judges that input, not only the brief written from it.

Packing mail and composing a prompt is not yet showing it. A ceiling can
stop a run after the prompt is composed and before the writer is called.
The record keeps the two apart: `proposed_input` is what was composed,
`writer_input` is what a writer call was really made with. Only the
second counts as delivered.
"""

from collections.abc import Mapping, Sequence
import enum
import hashlib

import pydantic

from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import packing
from utility_driven_rag_agent.gathering.domain import retrieval


class Arm(enum.StrEnum):
    """Which variant of the pipeline ran."""

    A = "A"
    B = "B"
    # B plus a plan of lookups, made before any search and not changed.
    C = "C"
    # C, and after each lookup the controller keeps, replans or stops.
    D = "D"
    # D plus advice computed from the controller's own likelihoods.
    E = "E"
    # E with the likelihoods of a decision model asked before the search.
    F = "F"
    # E with seeded random likelihoods, shown the same way.
    G = "G"


def agent_name(arm: Arm) -> str:
    """The name a run of this arm carries in traces and results."""
    return f"arm-{arm.value.lower()}"


def reads_memory(arm: Arm) -> bool:
    """Whether a run of this arm starts from the memory slice."""
    return arm is not Arm.A


def has_controller(arm: Arm) -> bool:
    """Whether a model plans the lookups of this arm."""
    return arm not in (Arm.A, Arm.B)


def adapts(arm: Arm) -> bool:
    """Whether the controller decides again after each lookup."""
    return arm in (Arm.D, Arm.E, Arm.F, Arm.G)


def advised(arm: Arm) -> bool:
    """Whether the controller is shown numerical advice."""
    return arm in (Arm.E, Arm.F, Arm.G)


# The one line the pipeline writes above the memory slice. It says what
# the notes are and that their mail may be cited, because the writer is
# otherwise told to cite only what a tool returned.
MEMORY_HEADING = (
    "COMPILED MEMORY, notes taken from the owner's earlier mail before "
    "this message, most relevant first. Each note ends with the id of "
    "the mail it comes from. A note counts as returned by a tool: cite "
    "that id."
)


def memory_line(claim: memory.Claim) -> str:
    """One claim as the writer reads it, on one line.

    A claim's sentence was written by a model that read mail, so it is
    data like the mail itself: it is held to one line and shown through
    `packing.as_content`. The rest of the line is `memory.render`.
    """
    safe = packing.as_content(packing.one_line(claim.text))
    return memory.render(claim.model_copy(update={"text": safe}))


def memory_block(entries: Sequence[memory.SliceEntry]) -> str:
    """The memory slice as the writer reads it. Empty for no entries."""
    if not entries:
        return ""
    lines = [memory_line(entry.claim) for entry in entries]
    return "\n".join([MEMORY_HEADING, *lines])


class MemoryShown(pydantic.BaseModel, frozen=True):
    """The memory slice of one run, and the text made of it.

    Read is not yet shown: like packed mail, the slice reached a writer
    only when a writer call was made. See `delivered_memory`.
    """

    snapshot_id: str
    compiler_version: str
    cutoff: str
    # The most the block may take: memory's share of the evidence.
    allowance_tokens: int
    slice: memory.Slice
    # The text as composed for the writer. Empty when no claim matched.
    block: str
    # What the block was charged as evidence.
    tokens: int

    @property
    def claims(self) -> tuple[memory.Claim, ...]:
        """The claims of the slice, in its order."""
        return tuple(entry.claim for entry in self.slice.entries)

    @property
    def source_ids(self) -> tuple[str, ...]:
        """The mail the claims come from. A writer may cite these."""
        return self.slice.source_ids


class Search(pydantic.BaseModel, frozen=True):
    """One search of the shared retrieval, with both paths' lists."""

    query: str
    eligibility: retrieval.Eligibility
    embedding_model: str
    text_hits: tuple[retrieval.Hit, ...]
    vector_hits: tuple[retrieval.Hit, ...]
    fused: tuple[retrieval.Fused, ...]
    # Set when the search was tried and failed. The lists are then empty.
    error: str = ""
    # What the search handed back that the run refused to use, and
    # ranked mail that never came back. Empty in older traces.
    unusable: tuple[str, ...] = ()


class WriterInput(pydantic.BaseModel, frozen=True):
    """Exactly what the writer was sent, and a fingerprint of it."""

    system: str
    prompt: str
    sha256: str
    # The mail shown to it as text.
    message_ids: tuple[str, ...]
    # The mail it was shown a memory claim from. It may cite these too.
    # Kept apart: a claim from a mail is not the mail.
    memory_source_ids: tuple[str, ...] = ()

    @property
    def citable_ids(self) -> tuple[str, ...]:
        """Every mail the writer may cite, shown mail first."""
        return tuple(
            dict.fromkeys((*self.message_ids, *self.memory_source_ids))
        )


def writer_input(
    system: str,
    prompt: str,
    message_ids: tuple[str, ...],
    memory_source_ids: tuple[str, ...] = (),
) -> WriterInput:
    """Builds the record of a writer input with its fingerprint."""
    digest = hashlib.sha256(f"{system}\x1f{prompt}".encode()).hexdigest()
    return WriterInput(
        system=system,
        prompt=prompt,
        sha256=digest,
        message_ids=message_ids,
        memory_source_ids=memory_source_ids,
    )


class PipelineRecord(pydantic.BaseModel, frozen=True):
    """What one run of an arm did, as its trace keeps it."""

    arm: Arm
    # Every search that was tried, also one that failed.
    searches: tuple[Search, ...]
    # What the packer chose. Chosen is not yet sent: see `delivered`.
    packed: packing.Packed | None
    # The prompt as composed from the packed mail. None when the run
    # stopped before that, and in records made before this field existed.
    proposed_input: WriterInput | None = None
    # What a writer call was made with. None when the writer was never
    # called, whatever was packed or composed.
    writer_input: WriterInput | None
    usage: budgets.Usage
    charges: tuple[budgets.Charge, ...]
    ceilings: budgets.Ceilings
    # Why an operation was not started, when a ceiling stopped the run.
    refusal: budgets.Refusal | None = None
    # The memory slice the run read. None for arm A, for a run that
    # stopped before reading it, and in records made before arm B.
    memory: MemoryShown | None = None
    # Why the memory read was not shown to the writer. None: it was
    # shown whenever a writer was called. Read and charged either way.
    memory_withheld: str | None = None
    # What the controller planned and decided. None for arms A and B.
    controller: control.Record | None = None


def decision_sent(record: PipelineRecord, turn: control.Turn) -> bool:
    """Whether the decision call after one lookup was really made.

    Only then did a controller read the mail that lookup found and the
    advice composed for it. A call that a ceiling refused was never
    made, whatever was composed for it.

    Read from the turn. A run saved before turns recorded it is read
    from its charges: a decision call that was made was charged.
    """
    if turn.sent is not None:
        return turn.sent
    return any(
        one.step_id == f"decision-{turn.number}" for one in record.charges
    )


def delivered_memory(record: PipelineRecord) -> tuple[memory.Claim, ...]:
    """The memory claims a writer call was really made with.

    Empty when no writer call was made, like `delivered`.
    """
    if record.writer_input is None or record.memory is None:
        return ()
    if record.memory_withheld is not None:
        return ()
    return record.memory.claims


def delivered(record: PipelineRecord) -> tuple[packing.Shown, ...]:
    """The mail a writer call was really made with.

    Empty when no writer call was made: mail that was packed for a writer
    that never ran reached no one.
    """
    if record.writer_input is None or record.packed is None:
        return ()
    sent = set(record.writer_input.message_ids)
    return tuple(one for one in record.packed.mails if one.message_id in sent)


def _ids(hits: tuple[retrieval.Hit, ...] | tuple[retrieval.Fused, ...]) -> str:
    return " ".join(hit.message_id for hit in hits)


def differences(first: PipelineRecord, second: PipelineRecord) -> list[str]:
    """Where two runs of the same trigger searched or showed differently.

    Used to replay a saved run: the same search on the same mail must
    give the same ranked ids, the same spans and the same writer input.
    Scores, times and token counts are not compared.

    Returns:
        One line per difference. Empty when the two runs match.
    """
    found: list[str] = []
    if first.arm is not second.arm:
        found.append(f"arm: {first.arm.value} then {second.arm.value}")
    if len(first.searches) != len(second.searches):
        found.append(
            f"searches: {len(first.searches)} then {len(second.searches)}"
        )
    pairs = zip(first.searches, second.searches, strict=False)
    for number, (one, other) in enumerate(pairs, start=1):
        if one.query != other.query:
            found.append(f"search {number}: the query differs")
        if one.eligibility != other.eligibility:
            found.append(f"search {number}: the eligible mail differs")
        if bool(one.error) != bool(other.error):
            found.append(f"search {number}: only one of the two failed")
        for name, left, right in (
            ("ids by words", one.text_hits, other.text_hits),
            ("ids by meaning", one.vector_hits, other.vector_hits),
            ("merged ids", one.fused, other.fused),
        ):
            if _ids(left) != _ids(right):
                found.append(f"search {number}: the {name} differ")
    one_memory = first.memory
    other_memory = second.memory
    if (one_memory is None) != (other_memory is None):
        found.append("only one run read memory")
    elif one_memory is not None and other_memory is not None:
        if one_memory.snapshot_id != other_memory.snapshot_id:
            found.append("the memory snapshot differs")
        if one_memory.slice.digest != other_memory.slice.digest:
            found.append("the memory slice differs")
        if one_memory.block != other_memory.block:
            found.append("the memory text for the writer differs")
    if first.packed != second.packed:
        found.append("the mail packed for the writer differs")
    one_control = first.controller
    other_control = second.controller
    if (one_control is None) != (other_control is None):
        found.append("only one run had a controller")
    elif one_control is not None and other_control is not None:
        found += control.differences(one_control, other_control)
    one_input = first.writer_input
    other_input = second.writer_input
    if (one_input is None) != (other_input is None):
        found.append("only one run called the writer")
    elif one_input is not None and other_input is not None:
        if one_input.sha256 != other_input.sha256:
            found.append("the writer input differs")
    # Records made before `proposed_input` existed have none to compare.
    one_plan = first.proposed_input
    other_plan = second.proposed_input
    if (
        one_plan is not None
        and other_plan is not None
        and one_plan.sha256 != other_plan.sha256
    ):
        found.append("the composed writer input differs")
    return found


def citation_problems(brief: briefs.Brief, record: PipelineRecord) -> list[str]:
    """What is wrong between a checked brief and what its writer was sent.

    Every mail the brief cites must have been shown to the writer, as
    text or as the source of a memory claim, and everything shown must
    be in the prompt as recorded.

    Returns:
        One line per problem. Empty when there is none.
    """
    sent = record.writer_input
    if sent is None:
        cited = [one for item in brief.evidence for one in item.message_ids]
        return ["a brief cites mail but no writer input was recorded"] * bool(
            cited
        )
    found: list[str] = []
    shown = set(sent.message_ids)
    citable = set(sent.citable_ids)
    for item in brief.evidence:
        found += [
            f"{cited} is cited and was not shown to the writer"
            for cited in item.message_ids
            if cited not in citable
        ]
    mails = record.packed.mails if record.packed is not None else ()
    if {one.message_id for one in mails} != shown:
        found.append("the ids shown are not the ids of the packed mail")
    found += [
        f"the text shown for {one.message_id} is not in the writer input"
        for one in mails
        if one.block not in sent.prompt
    ]
    read = record.memory
    withheld = record.memory_withheld is not None
    sources = read.source_ids if read is not None and not withheld else ()
    if set(sources) != set(sent.memory_source_ids):
        found.append(
            "the memory sources shown are not the sources of the slice"
        )
    if read is not None and read.block:
        inside = read.block in sent.prompt
        if withheld and inside:
            found.append("the memory text was withheld and is in the input")
        if not withheld and not inside:
            found.append("the memory text is not in the writer input")
    again = writer_input(
        sent.system, sent.prompt, sent.message_ids, sent.memory_source_ids
    )
    if again != sent:
        found.append("the writer input does not match its fingerprint")
    return found


def memory_problems(
    record: PipelineRecord,
    stored: Mapping[str, mail.Message],
    snapshot_ids: Sequence[str] | None = None,
) -> list[str]:
    """What is wrong between the memory a run read and the stored mail.

    Each claim's source must be the named part of its mail, character
    for character. Its mail must have been sent before the cutoff, and
    be in the snapshot when one is given. The text for the writer must
    be the claims of the slice and nothing else, inside its allowance.

    Returns:
        One line per problem. Empty when there is none, and when the
        run read no memory.
    """
    read = record.memory
    if read is None:
        return []
    found: list[str] = []
    inside = set(snapshot_ids) if snapshot_ids is not None else None
    for claim in read.claims:
        if claim.observed_at >= read.cutoff:
            found.append(
                f"{claim.claim_id} was observed at {claim.observed_at}, "
                f"not before the cutoff {read.cutoff}"
            )
        for span in claim.sources:
            source = stored.get(span.message_id)
            if source is None:
                found.append(f"{span.message_id} is not in the stored mail")
                continue
            whole = {
                "subject": source.subject,
                packing.BODY: source.body,
                packing.QUOTED: source.quoted,
            }.get(span.field, "")
            if whole[span.start : span.end] != span.quote:
                found.append(
                    f"the source of {claim.claim_id} is not {span.field}"
                    f"[{span.start}:{span.end}] of {span.message_id}"
                )
            if source.sent_at >= read.cutoff:
                found.append(
                    f"{span.message_id}, the source of {claim.claim_id}, "
                    f"was sent at {source.sent_at}, not before the cutoff"
                )
            if inside is not None and span.message_id not in inside:
                found.append(
                    f"{span.message_id}, the source of {claim.claim_id}, "
                    "is outside the snapshot"
                )
    if read.block != memory_block(read.slice.entries):
        found.append("the memory text is not the claims of the slice")
    if read.tokens != budgets.estimate_tokens(read.block):
        found.append("the memory text was not charged what it holds")
    if read.tokens > read.allowance_tokens:
        found.append(
            f"the memory text takes {read.tokens} tokens, its allowance "
            f"is {read.allowance_tokens}"
        )
    return found


def source_problems(
    record: PipelineRecord, stored: Mapping[str, mail.Message]
) -> list[str]:
    """What is wrong between the spans shown and the mail as stored.

    Each span must be the named part of its mail, character for
    character, and its mail must have been allowed: sent before the
    cutoff, in the snapshot if there is one, and not excluded.

    Args:
        record: The run's record.
        stored: The source mail by id.

    Returns:
        One line per problem. Empty when there is none.
    """
    if record.packed is None or not record.searches:
        return []
    eligible = record.searches[0].eligibility
    found: list[str] = []
    for one in record.packed.mails:
        shown_id = one.message_id
        source = stored.get(shown_id)
        if source is None:
            found.append(f"{shown_id} is not in the stored mail")
            continue
        for span in one.spans:
            whole = source.body if span.field == "body" else source.quoted
            if whole[span.start : span.end] != span.text:
                found.append(
                    f"the text shown for {shown_id} is not "
                    f"{span.field}[{span.start}:{span.end}] of the stored mail"
                )
            if packing.as_content(span.text) not in one.block:
                found.append(
                    f"a span of {shown_id} is not in the text shown for it"
                )
        if eligible.cutoff is not None and source.sent_at >= eligible.cutoff:
            found.append(
                f"{shown_id} was sent at {source.sent_at}, not "
                f"before the cutoff {eligible.cutoff}"
            )
        if shown_id in eligible.excluded_ids:
            found.append(f"{shown_id} was excluded and is shown")
        if (
            eligible.snapshot_ids is not None
            and shown_id not in eligible.snapshot_ids
        ):
            found.append(f"{shown_id} is outside the snapshot")
    return found
