"""Compiled memory in PostgreSQL. Implements `memory_store.MemoryStore`.

A snapshot is written in one transaction, so it is there whole or not at
all. Reading filters in SQL: only claims of the asked mailbox and access
scopes, observed strictly before the cutoff, leave the database.

Ids are ordered with COLLATE "C", which is the order Python gives text.
A database set up with another language's rules would otherwise put ids
with punctuation in another order than the code that checks them.
"""

from collections.abc import Sequence
from typing import Any

from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import snapshots
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)

_UTC = 'YYYY-MM-DD"T"HH24:MI:SS"Z"'

_INFO = """
    SELECT snapshot_id, digest, label, mailbox, compiler_version,
           mail_count, claim_count, alias_count
    FROM memory_snapshot
"""


def _info(row: dict[str, Any]) -> snapshots.Info:
    return snapshots.Info.model_validate(row)


class PostgresMemoryStore:
    """Snapshots in PostgreSQL."""

    def __init__(self, database: connection.Connection) -> None:
        """Initializes the store on an open connection.

        Saving needs a connection that may write. Reading works on a
        read-only one.
        """
        self._database = database

    def save(self, snapshot: snapshots.Snapshot) -> bool:
        """Stores a snapshot whole. False when it was stored already."""
        header = snapshots.info(snapshot)
        with self._database.transaction(), self._database.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO memory_snapshot (
                    snapshot_id, digest, label, mailbox, compiler_version,
                    mail_count, claim_count, alias_count
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (snapshot_id) DO NOTHING
                """,
                (
                    header.snapshot_id,
                    header.digest,
                    header.label,
                    header.mailbox,
                    header.compiler_version,
                    header.mail_count,
                    header.claim_count,
                    header.alias_count,
                ),
            )
            if cursor.rowcount == 0:
                return False
            key = snapshot.snapshot_id
            cursor.executemany(
                "INSERT INTO memory_mail (snapshot_id, message_id, "
                "source_hash) VALUES (%s, %s, %s)",
                [
                    (key, one.message_id, one.source_hash)
                    for one in snapshot.mails
                ],
            )
            cursor.executemany(
                """
                INSERT INTO claim (
                    snapshot_id, claim_id, mailbox, access_scope, kind,
                    label, claim_text, observed_at, valid_from, valid_to,
                    compiler_version, body
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        key,
                        claim.claim_id,
                        claim.mailbox,
                        claim.access_scope,
                        claim.kind.value,
                        claim.label.value,
                        claim.text,
                        claim.observed_at,
                        claim.valid_from,
                        claim.valid_to,
                        claim.compiler_version,
                        claim.model_dump_json(),
                    )
                    for claim in snapshot.claims
                ],
            )
            cursor.executemany(
                "INSERT INTO claim_source (snapshot_id, claim_id, position, "
                "message_id, field, start_at, end_at, quote) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        key,
                        claim.claim_id,
                        position,
                        span.message_id,
                        span.field,
                        span.start,
                        span.end,
                        span.quote,
                    )
                    for claim in snapshot.claims
                    for position, span in enumerate(claim.sources)
                ],
            )
            cursor.executemany(
                "INSERT INTO claim_link (snapshot_id, claim_id, relation, "
                "target_id, position) VALUES (%s, %s, %s, %s, %s)",
                [
                    (key, claim.claim_id, relation, target, position)
                    for claim in snapshot.claims
                    for relation, targets in (
                        ("supersedes", claim.supersedes),
                        ("cancels", claim.cancels),
                    )
                    for position, target in enumerate(dict.fromkeys(targets))
                ],
            )
            cursor.executemany(
                "INSERT INTO claim_alias (snapshot_id, position, route, "
                "alias, canonical, observed_at, message_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        key,
                        position,
                        alias.route.value,
                        alias.alias,
                        alias.canonical,
                        alias.observed_at,
                        alias.message_id,
                    )
                    for position, alias in enumerate(snapshot.aliases)
                ],
            )
        self._database.commit()
        return True

    def find(self, snapshot_id: str) -> snapshots.Info | None:
        """Returns the header of a snapshot, or None."""
        row = self._database.execute(
            (_INFO + " WHERE snapshot_id = %s").encode(), (snapshot_id,)
        ).fetchone()
        return _info(row) if row is not None else None

    def labelled(self, label: str) -> list[snapshots.Info]:
        """Returns the snapshots with this label, oldest first."""
        order = ' WHERE label = %s ORDER BY created_at, snapshot_id COLLATE "C"'
        rows = self._database.execute(
            (_INFO + order).encode(), (label,)
        ).fetchall()
        return [_info(row) for row in rows]

    def mail_ids(self, snapshot_id: str) -> tuple[str, ...]:
        """Returns the ids of the mail a snapshot was compiled from."""
        rows = self._database.execute(
            "SELECT message_id FROM memory_mail WHERE snapshot_id = %s "
            'ORDER BY message_id COLLATE "C"',
            (snapshot_id,),
        ).fetchall()
        return tuple(row["message_id"] for row in rows)

    def load(self, snapshot_id: str) -> snapshots.Snapshot | None:
        """Returns a whole snapshot as it is stored, or None.

        Nothing is filtered: every mailbox, scope and time. The id and
        digest are the stored ones, not worked out again from what was
        read, so `snapshots.problems` can tell whether the two still
        agree.
        """
        header = self.find(snapshot_id)
        if header is None:
            return None
        mails = self._database.execute(
            "SELECT message_id, source_hash FROM memory_mail "
            'WHERE snapshot_id = %s ORDER BY message_id COLLATE "C"',
            (snapshot_id,),
        ).fetchall()
        claims = self._database.execute(
            "SELECT body FROM claim WHERE snapshot_id = %s "
            'ORDER BY observed_at, claim_id COLLATE "C"',
            (snapshot_id,),
        ).fetchall()
        aliases = self._database.execute(
            f"""
            SELECT route, alias, canonical, message_id,
                   to_char(observed_at AT TIME ZONE 'UTC', '{_UTC}')
                       AS observed_at
            FROM claim_alias WHERE snapshot_id = %s ORDER BY position
            """.encode(),
            (snapshot_id,),
        ).fetchall()
        return snapshots.Snapshot(
            snapshot_id=header.snapshot_id,
            digest=header.digest,
            label=header.label,
            mailbox=header.mailbox,
            compiler_version=header.compiler_version,
            mails=tuple(
                snapshots.CompiledMail.model_validate(row) for row in mails
            ),
            claims=tuple(
                memory.Claim.model_validate_json(row["body"]) for row in claims
            ),
            aliases=tuple(memory.Alias.model_validate(row) for row in aliases),
        )

    def view(
        self,
        snapshot_id: str,
        *,
        mailbox: str,
        access_scopes: Sequence[str],
        cutoff: str,
    ) -> snapshots.View:
        """Returns what was observed strictly before the cutoff."""
        claims = self._database.execute(
            """
            SELECT body FROM claim
            WHERE snapshot_id = %s AND mailbox = %s
              AND access_scope = ANY(%s)
              AND observed_at < %s::timestamptz
            ORDER BY observed_at, claim_id COLLATE "C"
            """,
            (snapshot_id, mailbox, list(access_scopes), cutoff),
        ).fetchall()
        # An alias has no scope of its own: it takes that of its mail.
        aliases = self._database.execute(
            f"""
            SELECT a.route, a.alias, a.canonical, a.message_id,
                   to_char(a.observed_at AT TIME ZONE 'UTC', '{_UTC}')
                       AS observed_at
            FROM claim_alias a
            JOIN source_mail m USING (message_id)
            WHERE a.snapshot_id = %s AND m.mailbox = %s
              AND m.access_scope = ANY(%s)
              AND a.observed_at < %s::timestamptz
            ORDER BY a.position
            """.encode(),
            (snapshot_id, mailbox, list(access_scopes), cutoff),
        ).fetchall()
        return snapshots.View(
            claims=tuple(
                memory.Claim.model_validate_json(row["body"]) for row in claims
            ),
            aliases=tuple(memory.Alias.model_validate(row) for row in aliases),
        )
