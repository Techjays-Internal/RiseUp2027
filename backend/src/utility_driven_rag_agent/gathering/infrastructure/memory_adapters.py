"""The compiled memory an arm starts from, read from one stored snapshot.

Implements `pipeline.MemorySlices` on a `memory_store.MemoryStore`. The
slice itself is picked by `memory_store.event_slice`: code only, from
the trigger's own fields and what the snapshot held before the cutoff.
"""

from collections.abc import Sequence

import psycopg

from utility_driven_rag_agent.gathering.application import memory_store
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import snapshots


class SnapshotSlices:
    """Slices of one snapshot, for one mailbox and its access scopes."""

    def __init__(
        self,
        store: memory_store.MemoryStore,
        info: snapshots.Info,
        *,
        mailbox: str,
        access_scopes: Sequence[str],
        ignored: memory.Keys | None = None,
    ) -> None:
        """Initializes the reader.

        Args:
            store: Where the snapshot is kept.
            info: The header of the snapshot to read.
            mailbox: The mailbox a run belongs to.
            access_scopes: The access scopes a run may read.
            ignored: Keys that link nothing, such as the owner's own
                address.
        """
        self._store = store
        self._info = info
        self._mailbox = mailbox
        self._scopes = tuple(access_scopes)
        self._ignored = ignored

    @property
    def snapshot_id(self) -> str:
        """Which snapshot is read."""
        return self._info.snapshot_id

    @property
    def compiler_version(self) -> str:
        """The compiler that wrote its claims."""
        return self._info.compiler_version

    def slice_for(
        self, trigger: mail.Message, *, cutoff: str, allowance_tokens: int
    ) -> memory.Slice:
        """Picks the slice of one trigger.

        Raises:
            pipeline.MemoryReadError: The store could not be read, or
                the cutoff is not written as the mail's times are.
        """
        try:
            return memory_store.event_slice(
                self._store,
                self._info.snapshot_id,
                trigger=trigger,
                mailbox=self._mailbox,
                access_scopes=self._scopes,
                cutoff=cutoff,
                allowance_tokens=allowance_tokens,
                ignored=self._ignored,
            )
        except (
            psycopg.Error,
            memory_store.UnknownSnapshotError,
            ValueError,
        ) as problem:
            raise pipeline.MemoryReadError(str(problem)) from problem
