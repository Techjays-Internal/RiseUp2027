"""Source mail and vectors in PostgreSQL: the writing side.

Used by ingestion only. Retrieval reads through `search.py` and never
writes.
"""

from collections.abc import Sequence

from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)


def vector_text(vector: Sequence[float]) -> str:
    """A vector as pgvector reads it: "[0.1,0.2]"."""
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"


class PostgresMailSink:
    """Implements `ingestion.MailSink`. Every call commits what it wrote."""

    def __init__(self, database: connection.Connection) -> None:
        """Initializes the sink on an open connection."""
        self._database = database

    def stored_mail(self) -> dict[str, ingestion.StoredKey]:
        """Returns every stored mail, of every mailbox, by message id."""
        found = self._database.execute(
            "SELECT message_id, mailbox, access_scope, source_hash "
            "FROM source_mail"
        ).fetchall()
        self._database.commit()
        return {
            row["message_id"]: ingestion.StoredKey(
                mailbox=row["mailbox"],
                access_scope=row["access_scope"],
                source_hash=row["source_hash"],
            )
            for row in found
        }

    def add_mail(self, rows: Sequence[ingestion.StoredMail]) -> int:
        """Stores mail that is not stored yet. Returns how many were new."""
        added = 0
        with self._database.transaction(), self._database.cursor() as cursor:
            for row in rows:
                message = row.message
                cursor.execute(
                    """
                    INSERT INTO source_mail (
                        message_id, mailbox, access_scope, thread_id,
                        sent_at, sender, recipients, cc, subject, body,
                        quoted, source_hash
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    ON CONFLICT (message_id) DO NOTHING
                    """,
                    (
                        message.id,
                        row.mailbox,
                        row.access_scope,
                        message.thread_id,
                        message.sent_at,
                        message.sender,
                        list(message.to),
                        list(message.cc),
                        message.subject,
                        message.body,
                        message.quoted,
                        row.source_hash,
                    ),
                )
                added += cursor.rowcount
        self._database.commit()
        return added

    def text_hashes(self, model: str) -> dict[str, str]:
        """Returns the stored vectors of a model: mail id to text hash."""
        found = self._database.execute(
            "SELECT message_id, text_hash FROM mail_vector WHERE model = %s",
            (model,),
        ).fetchall()
        self._database.commit()
        return {row["message_id"]: row["text_hash"] for row in found}

    def put_vectors(
        self,
        model: str,
        rows: Sequence[ingestion.StoredVector],
        *,
        mailbox: str,
        access_scope: str,
    ) -> None:
        """Stores vectors, replacing a mail's older vector of that model.

        A vector is written only for mail stored under this mailbox and
        scope. If one of the rows is for other mail, the whole call is
        undone.

        Raises:
            ingestion.ConflictingMailError: A row is for mail that is not
                stored under this mailbox and scope.
        """
        with self._database.transaction(), self._database.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO mail_vector (
                    message_id, model, text_hash, embedding
                )
                SELECT m.message_id, %s, %s, %s::vector
                FROM source_mail m
                WHERE m.message_id = %s AND m.mailbox = %s
                  AND m.access_scope = %s
                ON CONFLICT (message_id, model) DO UPDATE
                SET text_hash = EXCLUDED.text_hash,
                    embedding = EXCLUDED.embedding
                """,
                [
                    (
                        model,
                        row.text_hash,
                        vector_text(row.vector),
                        row.message_id,
                        mailbox,
                        access_scope,
                    )
                    for row in rows
                ],
            )
            # Raising here leaves the block, which undoes every row.
            if cursor.rowcount != len(rows):
                raise ingestion.ConflictingMailError(
                    f"{len(rows) - cursor.rowcount} of {len(rows)} vectors "
                    f"are for mail that is not stored as "
                    f"{mailbox}/{access_scope}. None of them was written."
                )
        self._database.commit()
