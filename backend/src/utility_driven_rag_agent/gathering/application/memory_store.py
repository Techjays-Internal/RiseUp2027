"""Keeping compiled memory, and reading a run's slice from it.

Compiled memory is stored as snapshots (`domain/snapshots.py`). A run
names one snapshot and a cutoff. The store hands back only what was
observed before the cutoff, and `domain/memory.py` picks the slice from
that. No model takes part in either step.
"""

from collections.abc import Mapping, Sequence
from typing import Protocol

from utility_driven_rag_agent.gathering.application import compilation
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import snapshots


class InvalidSnapshotError(Exception):
    """A snapshot was refused. `problems` says why, one line each."""

    def __init__(self, problems: Sequence[str]) -> None:
        """Initializes the error with what was found."""
        self.problems = list(problems)
        shown = "; ".join(self.problems[:5])
        more = len(self.problems) - 5
        super().__init__(
            f"{len(self.problems)} problems: {shown}"
            + (f" and {more} more" if more > 0 else "")
        )


class UnknownSnapshotError(Exception):
    """No snapshot with this id is stored."""


class MemoryStore(Protocol):
    """Port: where snapshots are kept. A stored snapshot never changes."""

    def save(self, snapshot: snapshots.Snapshot) -> bool:
        """Stores a snapshot whole. False when it was stored already."""
        ...

    def find(self, snapshot_id: str) -> snapshots.Info | None:
        """Returns the header of a snapshot, or None."""
        ...

    def labelled(self, label: str) -> list[snapshots.Info]:
        """Returns the snapshots with this label, oldest first."""
        ...

    def mail_ids(self, snapshot_id: str) -> tuple[str, ...]:
        """Returns the ids of the mail a snapshot was compiled from."""
        ...

    def load(self, snapshot_id: str) -> snapshots.Snapshot | None:
        """Returns a whole snapshot as it is stored, or None."""
        ...

    def view(
        self,
        snapshot_id: str,
        *,
        mailbox: str,
        access_scopes: Sequence[str],
        cutoff: str,
    ) -> snapshots.View:
        """Returns what was observed strictly before the cutoff.

        Claims of another mailbox or another access scope are left out.
        Claims come oldest first, then by id.
        """
        ...


def from_compiled(
    compiled: compilation.Memory,
    messages: Mapping[str, mail.Message],
    *,
    label: str,
    mailbox: str,
) -> snapshots.Snapshot:
    """Makes a snapshot of everything a compile has stored so far.

    Args:
        compiled: The assembled claims, aliases and mail ids.
        messages: The source mail, by id.
        label: A name for people, such as "dev-500".
        mailbox: The mailbox the mail belongs to.

    Raises:
        InvalidSnapshotError: A compiled mail is not in the mailbox.
    """
    missing = [one for one in compiled.message_ids if one not in messages]
    if missing:
        raise InvalidSnapshotError(
            [f"mail {one} is not in the mailbox" for one in missing]
        )
    return snapshots.make(
        label=label,
        mailbox=mailbox,
        compiler_version=compiled.compiler_version,
        mails=[
            snapshots.CompiledMail(
                message_id=one, source_hash=memory.source_hash(messages[one])
            )
            for one in compiled.message_ids
        ],
        claims=compiled.claims,
        aliases=compiled.aliases,
    )


def store_snapshot(
    store: MemoryStore,
    snapshot: snapshots.Snapshot,
    messages: Mapping[str, mail.Message],
    *,
    derived_ids: bool = True,
) -> bool:
    """Checks a snapshot against its mail and stores it.

    Returns:
        True when it was stored now, False when it was there already.

    Raises:
        InvalidSnapshotError: The snapshot has a problem. Nothing is
            stored.
    """
    found = snapshots.problems(snapshot, messages, derived_ids=derived_ids)
    if found:
        raise InvalidSnapshotError(found)
    return store.save(snapshot)


def _known(store: MemoryStore, snapshot_id: str) -> snapshots.Info:
    found = store.find(snapshot_id)
    if found is None:
        raise UnknownSnapshotError(f"No snapshot {snapshot_id!r} is stored.")
    return found


def slice_for(
    store: MemoryStore, snapshot_id: str, request: memory.SliceRequest
) -> memory.Slice:
    """Picks the memory slice of one event from one snapshot.

    Raises:
        UnknownSnapshotError: The snapshot is not stored.
        ValueError: The request asks for another compiler's claims than
            the snapshot holds.
    """
    found = _known(store, snapshot_id)
    if found.compiler_version != request.compiler_version:
        raise ValueError(
            f"Snapshot {snapshot_id} is of compiler "
            f"{found.compiler_version}, the request asks for "
            f"{request.compiler_version}."
        )
    view = store.view(
        snapshot_id,
        mailbox=request.mailbox,
        access_scopes=request.access_scopes,
        cutoff=request.cutoff,
    )
    return memory.select_slice(request, view.claims, view.aliases)


def event_slice(
    store: MemoryStore,
    snapshot_id: str,
    *,
    trigger: mail.Message,
    mailbox: str,
    access_scopes: Sequence[str],
    cutoff: str,
    allowance_tokens: int,
    ignored: memory.Keys | None = None,
) -> memory.Slice:
    """Picks the memory slice a new message starts from, by code alone.

    The trigger's keys are read from its own fields and text. The names
    it may mention are only those known before the cutoff. Then the
    slice is picked as `slice_for` does.

    Args:
        store: Where the snapshot is kept.
        snapshot_id: Which compiled memory to read.
        trigger: The new message.
        mailbox: The mailbox the event belongs to.
        access_scopes: The access scopes the run may read.
        cutoff: Only what was observed strictly before this is used.
        allowance_tokens: The most the slice may take.
        ignored: Keys that link nothing, such as the owner's own address.

    Raises:
        UnknownSnapshotError: The snapshot is not stored.
        ValueError: The cutoff is not written as the mail's times are.
    """
    found = _known(store, snapshot_id)
    view = store.view(
        snapshot_id,
        mailbox=mailbox,
        access_scopes=access_scopes,
        cutoff=memory.utc_second(cutoff),
    )
    known = memory.vocabulary(view.claims, view.aliases, cutoff)
    request = memory.SliceRequest(
        mailbox=mailbox,
        access_scopes=tuple(access_scopes),
        cutoff=cutoff,
        keys=memory.trigger_keys(trigger, known),
        allowance_tokens=allowance_tokens,
        compiler_version=found.compiler_version,
        ignored=ignored or memory.Keys(),
    )
    return memory.select_slice(request, view.claims, view.aliases)


def states(
    store: MemoryStore,
    snapshot_id: str,
    *,
    mailbox: str,
    access_scopes: Sequence[str],
    cutoff: str,
) -> dict[str, memory.ClaimStatus]:
    """Whether each claim holds, as seen at the cutoff.

    A claim observed at the cutoff or later is not in the answer: at
    that time it does not exist yet.

    Raises:
        UnknownSnapshotError: The snapshot is not stored.
        ValueError: The cutoff is not written as the mail's times are.
    """
    _known(store, snapshot_id)
    view = store.view(
        snapshot_id,
        mailbox=mailbox,
        access_scopes=access_scopes,
        cutoff=memory.utc_second(cutoff),
    )
    return memory.statuses(
        view.claims, mailbox=mailbox, access_scopes=access_scopes, cutoff=cutoff
    )
