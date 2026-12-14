"""Compiling many mails into memory, so that a stopped run can go on.

Two steps, each saved as it goes:

1. Reading. Each mail is read by the model on its own. A mail that was
   read before, with the same text and the same compiler version, is not
   read again. A mail whose reading failed is tried again.
2. Linking. Claims the model marked as a change are connected to the
   earlier claims they replace. This walks every saved claim in time
   order, so it also repairs links when older mail is compiled later. A
   claim that is offered the same earlier claims as last time keeps its
   saved answer.

The memory is then every saved claim with its links.
"""

from collections.abc import Callable, Sequence
from typing import Protocol

import pydantic

from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory


class CompileStore(Protocol):
    """Port: where compiled mail and links are kept, per compiler version.

    Saving appends. Reading gives every saved record, oldest first, so
    the last record of a mail or a claim is the one that counts.
    """

    def extracted(self, compiler_version: str) -> list[extraction.Compiled]:
        """Returns every saved reading of that compiler version."""
        ...

    def save_extracted(self, compiled: extraction.Compiled) -> None:
        """Saves one reading so that it survives a stop."""
        ...

    def links(self, compiler_version: str) -> list[extraction.Link]:
        """Returns every saved link answer of that compiler version."""
        ...

    def save_link(self, link: extraction.Link) -> None:
        """Saves one link answer so that it survives a stop."""
        ...


class Clock(Protocol):
    """Port: time, in seconds. Only differences are used."""

    def now(self) -> float:
        """Returns the current time."""
        ...


class Memory(pydantic.BaseModel, frozen=True):
    """Every compiled claim with its links, and every alias."""

    compiler_version: str
    claims: tuple[memory.Claim, ...]
    aliases: tuple[memory.Alias, ...]
    message_ids: tuple[str, ...]


class Report(pydantic.BaseModel, frozen=True):
    """What one run did. Counts are of this run unless they say stored."""

    compiler_version: str
    # Reading.
    asked: int
    reused: int
    completed: int
    failed: int
    failed_ids: tuple[str, ...]
    without_claims: int
    truncated: int
    claims: int
    rejected: int
    second_questions: int
    # Linking, over everything stored.
    marked: int
    links_asked: int
    links_reused: int
    links_made: int
    links_failed: int
    # Model use of this run: reading and linking.
    calls: int
    requests: int
    retries: int
    input_tokens: int
    output_tokens: int
    model_seconds: float
    read_seconds: float
    link_seconds: float
    wall_seconds: float

    @property
    def seconds_per_completed(self) -> float | None:
        """Wall seconds of reading per mail completed, retries included."""
        if not self.completed:
            return None
        return self.read_seconds / self.completed


def latest(
    saved: Sequence[extraction.Compiled],
) -> dict[str, extraction.Compiled]:
    """The record that counts for each mail: the last one saved."""
    return {one.message_id: one for one in saved}


def _usable(found: extraction.Compiled | None, message: mail.Message) -> bool:
    return (
        found is not None
        and not found.failed
        and found.source_hash == memory.source_hash(message)
    )


def assemble(
    compiler_version: str,
    saved: Sequence[extraction.Compiled],
    links: Sequence[extraction.Link],
) -> Memory:
    """Builds the memory from saved readings and link answers.

    Failed readings add nothing. A link answer is applied only to a
    claim that still exists, and only names claims that still exist.
    """
    good = [one for one in latest(saved).values() if not one.failed]
    claims = sorted(
        (claim for one in good for claim in one.claims),
        key=lambda claim: (claim.observed_at, claim.claim_id),
    )
    known = {claim.claim_id for claim in claims}
    answers = {link.claim_id: link for link in links}
    linked: list[memory.Claim] = []
    for claim in claims:
        answer = answers.get(claim.claim_id)
        if answer is not None:
            claim = claim.model_copy(
                update={
                    "supersedes": tuple(
                        one for one in answer.supersedes if one in known
                    ),
                    "cancels": tuple(
                        one for one in answer.cancels if one in known
                    ),
                }
            )
        linked.append(claim)
    return Memory(
        compiler_version=compiler_version,
        claims=tuple(linked),
        aliases=tuple(alias for one in good for alias in one.aliases),
        message_ids=tuple(sorted(one.message_id for one in good)),
    )


class LinkState(pydantic.BaseModel, frozen=True):
    """Whether the saved link answers are the ones the stored claims need.

    `open` are claims marked as a change that have earlier claims to
    choose from and no usable answer for exactly those: never asked,
    asked about other candidates, or the call failed. Running the
    compile again asks them. `stray` are claims with a saved link that
    the walk would not ask about any more.
    """

    marked: int
    with_candidates: int
    open: tuple[str, ...]
    failed: tuple[str, ...]
    stray: tuple[str, ...]

    @property
    def settled(self) -> bool:
        """True when no claim's link question is open."""
        return not self.open


def link_state(
    compiler_version: str,
    saved: Sequence[extraction.Compiled],
    links: Sequence[extraction.Link],
    compiler: extraction.Compiler,
) -> LinkState:
    """Walks the stored claims as linking does, asking the model nothing.

    The rule that picks a claim's candidates is code. If that code, or
    the stored mail, changed after the last run, a saved answer may be
    for another question than the one asked now. This finds those.

    Args:
        compiler_version: The version whose work is looked at.
        saved: Every saved reading.
        links: Every saved link answer.
        compiler: Used for its candidate rule only.
    """
    good = [
        one
        for one in latest(saved).values()
        if not one.failed and one.compiler_version == compiler_version
    ]
    marked = {
        claim_id: change
        for one in good
        for claim_id, change in one.marked.items()
    }
    aliases = [alias for one in good for alias in one.aliases]
    answers = {link.claim_id: link for link in links}
    claims = sorted(
        (claim for one in good for claim in one.claims),
        key=lambda claim: (claim.observed_at, claim.claim_id),
    )
    walked: list[memory.Claim] = []
    still_open: list[str] = []
    failed: list[str] = []
    stray: list[str] = []
    with_candidates = 0
    for claim in claims:
        answer = answers.get(claim.claim_id)
        change = marked.get(claim.claim_id)
        offered: list[memory.Claim] = []
        if change is not None:
            draft = extraction.Draft(claim=claim, change=change)
            offered = compiler.candidates(draft, walked, aliases)
        if offered:
            with_candidates += 1
            ids = tuple(one.claim_id for one in offered)
            if answer is None or answer.offered != ids:
                still_open.append(claim.claim_id)
            elif answer.failed:
                still_open.append(claim.claim_id)
                failed.append(claim.claim_id)
            else:
                claim = extraction.apply_link(claim, answer)
        elif answer is not None and (answer.supersedes or answer.cancels):
            stray.append(claim.claim_id)
        walked.append(claim)
    return LinkState(
        marked=len(marked),
        with_candidates=with_candidates,
        open=tuple(still_open),
        failed=tuple(failed),
        stray=tuple(stray),
    )


class _Use:
    """Adds up what model calls used."""

    def __init__(self) -> None:
        self.calls = 0
        self.requests = 0
        self.retries = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.seconds = 0.0

    def add(self, calls: Sequence[extraction.ModelCall]) -> None:
        for call in calls:
            self.calls += 1
            self.requests += call.requests
            self.retries += max(0, call.requests - 1)
            self.input_tokens += call.input_tokens
            self.output_tokens += call.output_tokens
            self.seconds += call.seconds


async def compile_batch(
    messages: Sequence[mail.Message],
    compiler: extraction.Compiler,
    store: CompileStore,
    *,
    clock: Clock,
    compiler_version: str = extraction.COMPILER_VERSION,
    progress: Callable[[int, int, extraction.Compiled, bool], None]
    | None = None,
) -> Report:
    """Compiles the given mails, reusing what the store already holds.

    Args:
        messages: The mails to compile, in any order.
        compiler: The compiler. Its version must be `compiler_version`.
        store: Where readings and link answers are kept.
        clock: Time, for the report.
        compiler_version: The version whose saved work may be reused.
        progress: Called after each mail with its number, the total, the
            reading and whether it was reused.

    Returns:
        What the run did.
    """
    started = clock.now()
    use = _Use()
    saved = latest(store.extracted(compiler_version))
    ordered = sorted(
        {message.id: message for message in messages}.values(),
        key=lambda message: (message.sent_at, message.id),
    )
    reused = 0
    done: list[extraction.Compiled] = []
    for number, message in enumerate(ordered, start=1):
        found = saved.get(message.id)
        if found is not None and _usable(found, message):
            reused += 1
            if progress is not None:
                progress(number, len(ordered), found, True)
            continue
        found = await compiler.extract(message)
        store.save_extracted(found)
        saved[message.id] = found
        use.add(found.calls)
        done.append(found)
        if progress is not None:
            progress(number, len(ordered), found, False)
    read_at = clock.now()

    # Linking walks everything stored, oldest first, links applied as it
    # goes: a claim that was replaced is not offered again.
    good = [one for one in saved.values() if not one.failed]
    marked = {
        claim_id: change
        for one in good
        for claim_id, change in one.marked.items()
    }
    aliases = [alias for one in good for alias in one.aliases]
    answers = {link.claim_id: link for link in store.links(compiler_version)}
    claims = sorted(
        (claim for one in good for claim in one.claims),
        key=lambda claim: (claim.observed_at, claim.claim_id),
    )
    walked: list[memory.Claim] = []
    asked = kept = made = link_failures = 0
    for claim in claims:
        change = marked.get(claim.claim_id)
        if change is not None:
            draft = extraction.Draft(claim=claim, change=change)
            offered = compiler.candidates(draft, walked, aliases)
            if offered:
                ids = tuple(one.claim_id for one in offered)
                answer = answers.get(claim.claim_id)
                if answer is None or answer.failed or answer.offered != ids:
                    answer = await compiler.link(draft, offered)
                    store.save_link(answer)
                    use.add([answer.call])
                    asked += 1
                    link_failures += answer.failed
                else:
                    kept += 1
                made += bool(answer.supersedes or answer.cancels)
                claim = extraction.apply_link(claim, answer)
        walked.append(claim)
    ended = clock.now()

    failed = [one for one in done if one.failed]
    completed = [one for one in done if not one.failed]
    return Report(
        compiler_version=compiler_version,
        asked=len(ordered),
        reused=reused,
        completed=len(completed),
        failed=len(failed),
        failed_ids=tuple(one.message_id for one in failed),
        without_claims=sum(1 for one in completed if not one.claims),
        truncated=sum(1 for one in completed if one.truncated),
        claims=sum(len(one.claims) for one in completed),
        rejected=sum(len(one.rejected) for one in completed),
        second_questions=sum(max(0, len(one.calls) - 1) for one in completed),
        marked=len(marked),
        links_asked=asked,
        links_reused=kept,
        links_made=made,
        links_failed=link_failures,
        calls=use.calls,
        requests=use.requests,
        retries=use.retries,
        input_tokens=use.input_tokens,
        output_tokens=use.output_tokens,
        model_seconds=round(use.seconds, 3),
        read_seconds=round(read_at - started, 3),
        link_seconds=round(ended - read_at, 3),
        wall_seconds=round(ended - started, 3),
    )
