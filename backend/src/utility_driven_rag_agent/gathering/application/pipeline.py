"""One RAG pipeline that every arm of the experiment runs on.

Arm A, the baseline:

1. Search once with the trigger's own text, on both paths.
2. Pack the found mail into the evidence budget, best first.
3. Have the model write the brief from the trigger and that evidence.

Arm B is arm A with one step in front: read the memory slice that code
picks for the trigger, and show it to the same writer above the mail.
No model takes part in that step. The slice is evidence: it is charged
to the same evidence ceiling, so the mail gets what the slice leaves.

Every step is charged to one ledger with the ceilings of ADR 1217-2008.
The run records what each path found, what was shown, and the writer's
exact input, because the experiment judges that input.

The steps live in `Run`: read memory, search, pack, write. Arms C to G
(`controller.py`) take the same steps in another order and more than
once, so what an arm adds is never a second copy of the search, the
packer or the writer.
"""

from collections.abc import Callable, Sequence
import dataclasses
from typing import Protocol, Self

import pydantic

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import packing
from utility_driven_rag_agent.gathering.domain import retrieval
from utility_driven_rag_agent.gathering.domain import traces

SEARCH = "hybrid_search"
WRITER = "writer"
MEMORY = "memory_slice"
# Memory's share of the evidence tokens, when nothing else is set. The
# mail gets what the slice leaves of the ceiling. Measured once, on the
# development cases and without the model (`make memory-share`,
# DECISIONS.md 2026-12-18): of shares 0 to 2,000, this one showed the
# writer the most needed sentences and cost the mail text none of its own.
MEMORY_TOKENS = 500
# The size of one stored vector. A query vector of another size cannot
# be compared, and the vector path is then skipped.
VECTOR_DIMENSIONS = 768


class SearchError(Exception):
    """The mail store could not be searched."""


class MemoryReadError(Exception):
    """The compiled memory could not be read."""


class MemorySlices(Protocol):
    """Port: the compiled memory a run starts from. Read-only, no model.

    One snapshot of one compiler. The same trigger, cutoff and
    allowance give the same slice every time, and a smaller allowance
    gives the front of the same order.
    """

    @property
    def snapshot_id(self) -> str:
        """Which snapshot is read."""
        ...

    @property
    def compiler_version(self) -> str:
        """The compiler that wrote its claims."""
        ...

    def slice_for(
        self, trigger: mail.Message, *, cutoff: str, allowance_tokens: int
    ) -> memory.Slice:
        """Picks the slice of one trigger. Raises MemoryReadError."""
        ...


class MailSearch(Protocol):
    """Port: the shared retrieval. Read-only.

    Each method applies the eligibility itself, before ranking.
    """

    def by_text(
        self, query: str, eligible: retrieval.Eligibility, limit: int
    ) -> list[retrieval.Hit]:
        """Ranks eligible mail by its words. Raises SearchError."""
        ...

    def by_vector(
        self,
        vector: Sequence[float],
        eligible: retrieval.Eligibility,
        limit: int,
    ) -> list[retrieval.Hit]:
        """Ranks eligible mail by exact cosine. Raises SearchError."""
        ...

    def fetch(
        self, message_ids: Sequence[str], eligible: retrieval.Eligibility
    ) -> list[mail.Message]:
        """Returns the eligible mails among the ids, in the ids' order."""
        ...


class QueryEmbedder(Protocol):
    """Port: the embedding model, for the query."""

    async def embed_query(self, text: str) -> list[float]:
        """Embeds a text to search with."""
        ...


class Written(pydantic.BaseModel, frozen=True):
    """The writer's answer. `brief` is None when the call gave none."""

    brief: briefs.Brief | None
    step: traces.TraceStep
    # Attempts, retries included.
    requests: int = 1
    detail: str = ""


class EvidenceWriter(Protocol):
    """Port: the model call that writes the brief.

    Composing and sending are separate, so the run can measure and
    record the exact input before it is sent.
    """

    def compose(
        self,
        request: gathering_service.RunRequest,
        blocks: Sequence[str],
        memory: str = "",
    ) -> tuple[str, str]:
        """Returns the system text and the prompt for these blocks.

        `memory` is the memory slice as text, shown above the blocks.
        Empty: the prompt is the one of a run without memory.
        """
        ...

    async def write(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> Written:
        """Sends the input as it is. Must not raise for a failed call.

        Args:
            system: The system text, as composed.
            prompt: The prompt, as composed.
            seconds: The most the call may take.
            attempts: The most requests the call may make: the first
                and the retries after an answer that does not fit its
                form. The run has room for this many and no more.
        """
        ...


class Clock(Protocol):
    """Port: time, in seconds. Only differences are used."""

    def now(self) -> float:
        """Returns the current time."""
        ...


def query_text(request: gathering_service.RunRequest) -> str:
    """What the one search of arm A searches with: the trigger's text.

    For a message: its subject, its own text and what it quotes, the
    same parts a stored mail is embedded from. The goal is left out: it
    is the same sentence for every trigger.
    """
    message = request.trigger_message
    if message is None:
        return request.trigger.strip()[: retrieval.QUERY_CHARS]
    text = f"{message.subject}\n{message.body}\n{message.quoted}"
    return text.strip()[: retrieval.QUERY_CHARS]


def no_brief(why: str) -> briefs.Brief:
    """The brief of a run that wrote none: it says why."""
    return briefs.Brief(
        situation=f"No brief was written: {why}",
        evidence=[],
        conflicts=[],
        gaps=[f"No evidence was reported: {why}"],
        uncertain=[],
    )


class StoppedError(Exception):
    """A step ended the run. Carries the outcome to hand back."""

    def __init__(self, outcome: gathering_service.RunOutcome) -> None:
        """Initializes the exception with the finished run."""
        super().__init__(outcome.stop_detail)
        self.outcome = outcome


@dataclasses.dataclass(frozen=True)
class Parts:
    """What every run of one arm is built from."""

    arm: arms.Arm
    search: MailSearch
    embedder: QueryEmbedder
    writer: EvidenceWriter
    clock: Clock
    mailbox: str
    scopes: tuple[str, ...]
    model_name: str
    embedding_model: str
    write_output_tokens: int
    ceilings: budgets.Ceilings
    contexts: budgets.ContextLimits
    snapshot: tuple[str, ...] | None
    memory: MemorySlices | None
    memory_tokens: int


def parts(
    *,
    arm: arms.Arm,
    search: MailSearch,
    embedder: QueryEmbedder,
    writer: EvidenceWriter,
    clock: Clock,
    mailbox: str,
    access_scopes: Sequence[str],
    model_name: str,
    embedding_model: str,
    write_output_tokens: int,
    ceilings: budgets.Ceilings | None = None,
    contexts: budgets.ContextLimits | None = None,
    snapshot_ids: Sequence[str] | None = None,
    memory: MemorySlices | None = None,
    memory_tokens: int = MEMORY_TOKENS,
) -> Parts:
    """Checks and gathers what an arm is built from.

    Args:
        arm: Which arm the runs are of.
        search: The shared retrieval.
        embedder: The embedding model, for the query.
        writer: The model call that writes the brief.
        clock: Time.
        mailbox: The mailbox a run may search.
        access_scopes: The access scopes a run may read.
        model_name: The writing model, for the ledger and the trace.
        embedding_model: The embedding model, for the trace.
        write_output_tokens: The most the writer may answer.
        ceilings: The limits of one run. Default: ADR 1217-2008.
        contexts: How much each model reads at most.
        snapshot_ids: When set, the only mail that exists.
        memory: The compiled memory, for an arm that reads it.
        memory_tokens: The most evidence tokens the slice may take.

    Raises:
        ValueError: The arm reads memory and none was given, or the
            other way round.
    """
    if arms.reads_memory(arm) != (memory is not None):
        raise ValueError(
            f"Arm {arm.value} "
            + (
                "reads memory and none was given."
                if memory is None
                else "reads no memory and one was given."
            )
        )
    if memory_tokens < 0:
        raise ValueError("The memory share cannot be negative.")
    return Parts(
        arm=arm,
        search=search,
        embedder=embedder,
        writer=writer,
        clock=clock,
        mailbox=mailbox,
        scopes=tuple(access_scopes),
        model_name=model_name,
        embedding_model=embedding_model,
        write_output_tokens=write_output_tokens,
        ceilings=ceilings or budgets.Ceilings(),
        contexts=contexts or budgets.ContextLimits(),
        snapshot=tuple(snapshot_ids) if snapshot_ids is not None else None,
        memory=memory,
        memory_tokens=memory_tokens,
    )


def _read_memory(
    source: MemorySlices, trigger: mail.Message, cutoff: str, room: int
) -> arms.MemoryShown:
    """Reads the slice whose text for the writer fits the room.

    The slice is picked for the whole room first. Its text has a
    heading and line ends that the slice's own count leaves out, so
    it can come out a little above the room. Then the longest front
    of the slice whose text fits is asked for again by its own size:
    a smaller allowance gives the front of the same order.

    Raises:
        MemoryReadError: The memory could not be read.
    """
    found = source.slice_for(trigger, cutoff=cutoff, allowance_tokens=room)
    entries = list(found.entries)
    while entries and (
        budgets.estimate_tokens(arms.memory_block(entries)) > room
    ):
        entries.pop()
    if len(entries) != len(found.entries):
        found = source.slice_for(
            trigger,
            cutoff=cutoff,
            allowance_tokens=sum(entry.tokens for entry in entries),
        )
        if len(found.entries) != len(entries):
            raise MemoryReadError(
                "a smaller allowance did not give the front of the slice"
            )
    block = arms.memory_block(found.entries)
    return arms.MemoryShown(
        snapshot_id=source.snapshot_id,
        compiler_version=source.compiler_version,
        cutoff=cutoff,
        allowance_tokens=room,
        slice=found,
        block=block,
        tokens=budgets.estimate_tokens(block),
    )


class Run:
    """One run of one trigger: its ledger, its record and its steps.

    A step that ends the run raises `StoppedError` with the outcome. Every
    arm takes these steps and no others to reach the mail, the memory
    and the writer.
    """

    def __init__(
        self, built: Parts, request: gathering_service.RunRequest
    ) -> None:
        """Starts the run's clock and its empty ledger."""
        self.parts = built
        self.request = request
        self.started = built.clock.now()
        self.ledger = budgets.Ledger(
            ceilings=built.ceilings, contexts=built.contexts
        )
        self.steps: list[traces.TraceStep] = []
        self.searches: list[arms.Search] = []
        self.read: arms.MemoryShown | None = None
        # Set when the memory read is not to be shown to the writer.
        self.memory_withheld: str | None = None
        # Each packing of the run, in order. A later one only adds.
        self.packs: list[packing.Packed] = []
        self.sent_at: dict[str, str] = {}
        # Composed is not sent: a ceiling can still stop the writer.
        self.proposed_input: arms.WriterInput | None = None
        self.written_input: arms.WriterInput | None = None
        self.returned: list[str] = []
        # Mail a lookup found that was never offered for the brief, or
        # was offered and not kept. Only arms with a controller fill it.
        self.left: list[packing.Skipped] = []
        # What arms C to G add to the record, asked for when the run is
        # handed back. None for A and B.
        self.controller: Callable[[], control.Record] | None = None
        # Seconds of work done for this run before it started, such as
        # a decision-model request made in a batch. They count as time.
        self.earlier_seconds = 0.0
        message = request.trigger_message
        self.eligible = retrieval.Eligibility(
            mailbox=built.mailbox,
            access_scopes=built.scopes,
            cutoff=request.as_of,
            snapshot_ids=built.snapshot,
            excluded_ids=(message.id,) if message is not None else (),
        )

    @property
    def shown(self) -> tuple[packing.Shown, ...]:
        """Every mail packed so far, in the order it was taken."""
        return tuple(one for pack in self.packs for one in pack.mails)

    @property
    def packed(self) -> packing.Packed | None:
        """Everything the run packed, as one record. None before that."""
        if not self.packs:
            return None
        if len(self.packs) == 1 and not self.left:
            return self.packs[0]
        taken = {one.message_id for one in self.shown}
        # One line per mail left out: the last thing that happened to it.
        skipped = {
            one.message_id: one
            for one in [
                *self.left,
                *(one for pack in self.packs for one in pack.skipped),
            ]
            if one.message_id not in taken
        }
        return packing.Packed(
            mails=self.shown,
            skipped=tuple(skipped.values()),
            tokens=sum(pack.tokens for pack in self.packs),
            # The room for mail when the first of it was taken.
            budget=self.packs[0].budget,
        )

    def elapsed(self) -> float:
        """Seconds this run has taken, work done for it earlier included."""
        return self.parts.clock.now() - self.started + self.earlier_seconds

    def outcome(
        self,
        brief: briefs.Brief,
        stop: briefs.StopReason,
        detail: str,
        refusal: budgets.Refusal | None = None,
    ) -> gathering_service.RunOutcome:
        """The run as it is handed back, with its record."""
        built = self.parts
        return gathering_service.RunOutcome(
            brief=brief,
            stop_reason=stop,
            stop_detail=detail,
            model=built.model_name,
            steps=self.steps,
            returned_ids=self.returned,
            seconds=round(built.clock.now() - self.started, 3),
            agent=arms.agent_name(built.arm),
            pipeline=arms.PipelineRecord(
                arm=built.arm,
                searches=tuple(self.searches),
                packed=self.packed,
                proposed_input=self.proposed_input,
                writer_input=self.written_input,
                usage=self.ledger.usage(),
                charges=self.ledger.charges,
                ceilings=built.ceilings,
                refusal=refusal,
                memory=self.read,
                memory_withheld=self.memory_withheld,
                controller=(
                    self.controller() if self.controller is not None else None
                ),
            ),
        )

    def read_memory(self) -> None:
        """Step 0 of an arm that reads memory: the slice, picked by code.

        It is the run's initial context and no lookup: it is charged as
        evidence only. A trigger that is no stored message, or has no
        cutoff, has no slice: memory is filtered by the trigger's own
        fields.

        Raises:
            StoppedError: The memory could not be read.
        """
        built = self.parts
        source = built.memory
        message = self.request.trigger_message
        cutoff = self.request.as_of
        if source is None or message is None or cutoff is None:
            return
        memory_started = built.clock.now()
        room = min(built.memory_tokens, self.ledger.evidence_room())
        try:
            self.read = _read_memory(source, message, cutoff, room)
        except (MemoryReadError, ValueError) as problem:
            why = f"the memory could not be read ({problem})."
            self.ledger = self.ledger.charge(
                budgets.Charge(
                    step_id="memory-1",
                    kind=budgets.ChargeKind.MEMORY,
                    name=MEMORY,
                    seconds=built.clock.now() - memory_started,
                    degraded=True,
                    note=f"the memory read failed: {problem}",
                )
            )
            raise StoppedError(
                self.outcome(no_brief(why), briefs.StopReason.ERROR, why)
            ) from problem
        read = self.read
        self.ledger = self.ledger.charge(
            budgets.Charge(
                step_id="memory-1",
                kind=budgets.ChargeKind.MEMORY,
                name=MEMORY,
                evidence_tokens=read.tokens,
                seconds=built.clock.now() - memory_started,
                note=(
                    f"snapshot {read.snapshot_id}: "
                    f"{len(read.slice.entries)} of "
                    f"{len(read.slice.matched_ids)} matching claims"
                ),
            )
        )

    def withhold_memory(self, why: str) -> None:
        """Keeps the memory that was read from the writer.

        The read stays in the record and stays charged. The writer is
        then sent what arm A's writer is sent: the trigger and the mail
        taken.

        Args:
            why: The reason, for the record.
        """
        self.memory_withheld = why

    async def search(self, query: str) -> list[mail.Message]:
        """One hybrid search, on both paths. Charged as one lookup.

        The caller asks the ledger for leave first. The found mail comes
        back best first, held to the merged list and the eligibility.

        Raises:
            StoppedError: The search failed.
        """
        built = self.parts
        eligible = self.eligible
        number = len(self.searches) + 1
        # Two stretches of time, each charged once: embedding the query,
        # then the database. The step's own latency is both together.
        search_started = built.clock.now()
        embedded_at = search_started
        note = ""
        try:
            vector = await built.embedder.embed_query(query)
            embedded_at = built.clock.now()
            self.ledger = self.ledger.charge(
                budgets.Charge(
                    step_id=f"embed-{number}",
                    kind=budgets.ChargeKind.EMBEDDING,
                    name=built.embedding_model,
                    requests=1,
                    input_tokens=budgets.estimate_tokens(query),
                    seconds=embedded_at - search_started,
                )
            )
            text_hits = built.search.by_text(
                query, eligible, retrieval.PATH_LIMIT
            )
            if len(vector) == VECTOR_DIMENSIONS:
                vector_hits = built.search.by_vector(
                    vector, eligible, retrieval.PATH_LIMIT
                )
            else:
                vector_hits = []
                note = (
                    f"vector path skipped: the query vector has "
                    f"{len(vector)} numbers, stored vectors have "
                    f"{VECTOR_DIMENSIONS}"
                )
            fused = retrieval.fuse(text_hits, vector_hits)
            found = built.search.fetch(
                [hit.message_id for hit in fused], eligible
            )
        except SearchError as problem:
            why = f"the search failed ({problem})."
            failed_at = built.clock.now()
            # A search that failed was still tried: it is charged and
            # recorded, with no hits.
            self.ledger = self.ledger.charge(
                budgets.Charge(
                    step_id=f"search-{number}",
                    kind=budgets.ChargeKind.RETRIEVAL,
                    name=SEARCH,
                    requests=1,
                    seconds=failed_at - embedded_at,
                    degraded=True,
                    note=f"the search failed: {problem}",
                )
            )
            self.searches.append(
                arms.Search(
                    query=query,
                    eligibility=eligible,
                    embedding_model=built.embedding_model,
                    text_hits=(),
                    vector_hits=(),
                    fused=(),
                    error=str(problem),
                )
            )
            self.steps.append(
                traces.TraceStep(
                    kind=traces.StepKind.TOOL,
                    name=SEARCH,
                    latency_seconds=round(failed_at - search_started, 3),
                    arguments={"query": query},
                    result={"error": str(problem)},
                    note="the search failed",
                )
            )
            raise StoppedError(
                self.outcome(no_brief(why), briefs.StopReason.ERROR, why)
            ) from problem
        # The search is trusted for its ranking only: what it handed
        # back is held to the merged list and the eligibility again.
        found, unusable = retrieval.usable(fused, found, eligible)
        if unusable:
            note = "; ".join(
                [*([note] if note else []), "not used: " + "; ".join(unusable)]
            )
        searched_at = built.clock.now()
        search_seconds = searched_at - search_started
        self.ledger = self.ledger.charge(
            budgets.Charge(
                step_id=f"search-{number}",
                kind=budgets.ChargeKind.RETRIEVAL,
                name=SEARCH,
                requests=1,
                # The database only: the embedding has its own charge.
                seconds=searched_at - embedded_at,
                degraded=bool(note),
                note=note,
            )
        )
        self.searches.append(
            arms.Search(
                query=query,
                eligibility=eligible,
                embedding_model=built.embedding_model,
                text_hits=tuple(text_hits),
                vector_hits=tuple(vector_hits),
                fused=tuple(fused),
                unusable=tuple(unusable),
            )
        )
        self.steps.append(
            traces.TraceStep(
                kind=traces.StepKind.TOOL,
                name=SEARCH,
                latency_seconds=round(search_seconds, 3),
                arguments={"query": query, "as_of": self.request.as_of},
                result={
                    "by_text": [hit.message_id for hit in text_hits],
                    "by_vector": [hit.message_id for hit in vector_hits],
                    "fused": [hit.message_id for hit in fused],
                    "embedding_seconds": round(embedded_at - search_started, 3),
                    "database_seconds": round(searched_at - embedded_at, 3),
                },
                note=note,
            )
        )
        for one in found:
            self.sent_at[one.id] = one.sent_at
        return found

    def take(
        self, packed: packing.Packed, left: Sequence[packing.Skipped] = ()
    ) -> None:
        """Adds packed mail to what the writer will be shown, and charges it.

        The mail must come from a search of this run. A later packing
        only adds: it is made with `already=self.shown`.

        Args:
            packed: The mail taken, with what the packer left out.
            left: Found mail left out before this packing, with why.
        """
        self.left += left
        self.packs.append(packed)
        self.ledger = self.ledger.charge(
            budgets.Charge(
                step_id=f"evidence-{len(self.packs)}",
                kind=budgets.ChargeKind.EVIDENCE,
                name="packer",
                evidence_tokens=packed.tokens,
            )
        )

    async def write(self) -> gathering_service.RunOutcome:
        """The last step: the brief, from the trigger and what was taken.

        Returns the finished run, also when a ceiling kept the writer
        from starting or the writer gave no brief.
        """
        built = self.parts
        request = self.request
        shown = sorted(
            self.shown,
            key=lambda one: (self.sent_at[one.message_id], one.message_id),
        )
        shown_ids = tuple(one.message_id for one in shown)
        blocks = [one.block for one in shown]
        read = self.read
        if read is not None and read.block and self.memory_withheld is None:
            system, prompt = built.writer.compose(request, blocks, read.block)
            sources = read.source_ids
        else:
            # No memory text: the same call as arm A makes.
            system, prompt = built.writer.compose(request, blocks)
            sources = ()
        self.proposed_input = arms.writer_input(
            system, prompt, shown_ids, sources
        )
        elapsed = self.elapsed()
        refusal = self.ledger.refuse(
            budgets.Operation.WRITER,
            elapsed_seconds=elapsed,
            name=built.model_name,
            input_tokens=budgets.estimate_tokens(system + prompt),
            output_tokens=built.write_output_tokens,
        )
        if refusal is not None:
            why = f"the writer was not allowed to start ({refusal.detail})."
            return self.outcome(
                no_brief(why), briefs.StopReason.BUDGET, why, refusal
            )
        seconds = min(
            built.ceilings.elapsed_seconds - elapsed,
            request.time_limit_seconds - elapsed,
        )
        # Only now is the mail shown to anyone: the writer is called.
        self.written_input = self.proposed_input
        self.returned += self.proposed_input.citable_ids
        written = await built.writer.write(
            system,
            prompt,
            seconds=max(seconds, 1.0),
            # A retry is a request: the writer gets what is left.
            attempts=self.ledger.attempts(
                budgets.Operation.WRITER,
                input_tokens=budgets.estimate_tokens(system + prompt),
                output_tokens=built.write_output_tokens,
            ),
        )
        self.steps.append(written.step)
        self.ledger = self.ledger.charge(
            budgets.Charge(
                step_id="writer-1",
                kind=budgets.ChargeKind.MODEL,
                name=built.model_name,
                requests=written.requests,
                input_tokens=written.step.input_tokens,
                output_tokens=written.step.output_tokens,
                seconds=written.step.latency_seconds,
                writer=True,
                degraded=written.brief is None,
                note=written.detail,
            )
        )
        if written.brief is None:
            why = f"the writer gave no brief ({written.detail})."
            return self.outcome(no_brief(why), briefs.StopReason.ERROR, why)
        return self.outcome(written.brief, briefs.StopReason.FINISHED, "")


class PipelineAgent:
    """Runs arm A or B on the shared pipeline.

    Implements `gathering_service.GatheringAgent`.
    """

    def __init__(
        self,
        *,
        arm: arms.Arm,
        search: MailSearch,
        embedder: QueryEmbedder,
        writer: EvidenceWriter,
        clock: Clock,
        mailbox: str,
        access_scopes: Sequence[str],
        model_name: str,
        embedding_model: str,
        write_output_tokens: int,
        ceilings: budgets.Ceilings | None = None,
        contexts: budgets.ContextLimits | None = None,
        snapshot_ids: Sequence[str] | None = None,
        memory: MemorySlices | None = None,
        memory_tokens: int = MEMORY_TOKENS,
    ) -> None:
        """Initializes the agent. See `parts` for the arguments.

        Raises:
            ValueError: The arm reads memory and none was given, or the
                other way round, or the arm has a controller.
        """
        if arms.has_controller(arm):
            raise ValueError(
                f"Arm {arm.value} has a controller: build it as one."
            )
        self._parts = parts(
            arm=arm,
            search=search,
            embedder=embedder,
            writer=writer,
            clock=clock,
            mailbox=mailbox,
            access_scopes=access_scopes,
            model_name=model_name,
            embedding_model=embedding_model,
            write_output_tokens=write_output_tokens,
            ceilings=ceilings,
            contexts=contexts,
            snapshot_ids=snapshot_ids,
            memory=memory,
            memory_tokens=memory_tokens,
        )

    @classmethod
    def from_parts(cls, built: Parts) -> Self:
        """The agent of an arm whose parts are built already.

        Raises:
            ValueError: The arm has a controller.
        """
        if arms.has_controller(built.arm):
            raise ValueError(
                f"Arm {built.arm.value} has a controller: build it as one."
            )
        agent = cls.__new__(cls)
        agent._parts = built
        return agent

    async def gather(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        """Runs one trigger: read memory (arm B), search, pack, write.

        Never raises for a run that ends early: the brief then says why.
        """
        run = Run(self._parts, request)
        try:
            # 0. Arm B: the memory slice.
            run.read_memory()
            # 1. Search once, on both paths.
            refusal = run.ledger.refuse(
                budgets.Operation.RETRIEVAL, elapsed_seconds=0.0
            )
            if refusal is not None:
                why = f"no search was allowed ({refusal.detail})."
                return run.outcome(
                    no_brief(why), briefs.StopReason.BUDGET, why, refusal
                )
            found = await run.search(query_text(request))
        except StoppedError as stopped:
            return stopped.outcome
        # 2. Pack what was found into the evidence budget.
        run.take(packing.pack(found, budget=run.ledger.evidence_room()))
        # 3. Write the brief from the trigger and that evidence.
        return await run.write()
