"""Importing the mailbox and its vectors into the database.

Safe to run again at any point. Mail that is already stored is skipped,
a vector that is already stored for the same text is skipped, and each
batch is saved before the next begins. So a run that was stopped goes on
where it stopped, and two full runs leave exactly one row per mail.

Vectors come from the saved embedding cache when the cache can be
trusted: it must be for the same embedding model, made from the same
mailbox file, of the right size, and hold the mail in question.
Anything it cannot vouch for is embedded again with the model.
"""

from collections.abc import Sequence
import hashlib
import math
from typing import Protocol

import pydantic

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory

# The size of one vector of the pinned embedding model, EmbeddingGemma.
DIMENSIONS = 768
MAIL_BATCH = 500
EMBED_BATCH = 64


class StoredMail(pydantic.BaseModel, frozen=True):
    """One mail as the database keeps it."""

    message: mail.Message
    mailbox: str
    access_scope: str
    source_hash: str


class StoredKey(pydantic.BaseModel, frozen=True):
    """Whose a stored mail is, and the fingerprint of its text."""

    mailbox: str
    access_scope: str
    source_hash: str


class StoredVector(pydantic.BaseModel, frozen=True):
    """One mail's vector, and the hash of the text it was made from."""

    message_id: str
    text_hash: str
    vector: tuple[float, ...]


class CachedVectors(pydantic.BaseModel, frozen=True):
    """What the embedding cache holds, with the facts that vouch for it."""

    model: str
    mailbox_checksum: str
    dimensions: int
    # False when the vector file is not the size its description says.
    whole: bool
    # Ids the cache lists more than once. Which of their vectors is the
    # right one cannot be told, so they have no entry in `vectors`.
    repeated_ids: tuple[str, ...] = ()
    vectors: dict[str, tuple[float, ...]]


class MailSink(Protocol):
    """Port: where mail and vectors are stored. Each call saves at once."""

    def stored_mail(self) -> dict[str, StoredKey]:
        """Returns every stored mail, of every mailbox, by message id.

        A message id is one row in the store whatever mailbox it is in,
        so a check for what is stored has to look at all of them.
        """
        ...

    def add_mail(self, rows: Sequence[StoredMail]) -> int:
        """Stores mail that is not stored yet. Returns how many were new."""
        ...

    def text_hashes(self, model: str) -> dict[str, str]:
        """Returns the stored vectors of a model: mail id to text hash."""
        ...

    def put_vectors(
        self,
        model: str,
        rows: Sequence[StoredVector],
        *,
        mailbox: str,
        access_scope: str,
    ) -> None:
        """Stores vectors, replacing a mail's older vector of that model.

        Raises:
            ConflictingMailError: A vector is for mail that is not stored
                under this mailbox and scope. Nothing of the call is kept.
        """
        ...


class VectorCache(Protocol):
    """Port: the embedding cache on disk."""

    def read(self, model: str) -> CachedVectors | None:
        """Returns the cache for a model, or None when there is none."""
        ...


class Embedder(Protocol):
    """Port: the embedding model."""

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeds texts that will be searched."""
        ...


class ConflictingMailError(Exception):
    """A mail to import is stored already as something else.

    Under another mailbox, under another access scope, or with other
    text. Nothing is written when this is raised.
    """


class ChangedSourceError(ConflictingMailError):
    """Stored mail differs from the mailbox file. Source mail never changes."""


class WrongDimensionsError(Exception):
    """The embedding model gives vectors of another size than the table."""


class Report(pydantic.BaseModel, frozen=True):
    """What one import did."""

    mailbox: str
    model: str
    messages: int
    mail_added: int
    mail_already_stored: int
    cache: str
    vectors_already_stored: int
    vectors_from_cache: int
    vectors_embedded: int
    # Vectors that were stored for other text and were replaced.
    vectors_stale: int
    mail_stored: int
    vectors_stored: int


def text_of(message: mail.Message, chars: int) -> str:
    """The text of a mail that is embedded: its start, up to `chars`."""
    text = f"{message.subject}\n{message.body}\n{message.quoted}"
    return text.strip()[:chars]


def text_hash(text: str) -> str:
    """The hash that ties a vector to the text it was made from."""
    return hashlib.sha256(text.encode()).hexdigest()


def _usable(vector: Sequence[float]) -> bool:
    return (
        len(vector) == DIMENSIONS
        and all(math.isfinite(value) for value in vector)
        and any(vector)
    )


def cache_verdict(
    cache: CachedVectors | None, *, model: str, mailbox_checksum: str
) -> str:
    """Says whether the cache may be used, and if not, why not.

    Returns:
        "accepted", or "rejected: " and the reason.
    """
    if cache is None:
        return "rejected: no cache for this model"
    if cache.model != model:
        return f"rejected: made with {cache.model}, not {model}"
    if cache.mailbox_checksum != mailbox_checksum:
        return "rejected: made from another mailbox file"
    if cache.dimensions != DIMENSIONS:
        return f"rejected: {cache.dimensions} dimensions, not {DIMENSIONS}"
    if not cache.whole:
        return "rejected: the vector file is not the size it should be"
    if cache.repeated_ids:
        return (
            f"rejected: {len(cache.repeated_ids)} message ids are listed "
            f"more than once, first {cache.repeated_ids[0]}"
        )
    return "accepted"


async def ingest(
    messages: Sequence[mail.Message],
    *,
    mailbox: str,
    access_scope: str,
    model: str,
    mailbox_checksum: str,
    text_chars: int,
    sink: MailSink,
    cache: VectorCache,
    embedder: Embedder,
) -> Report:
    """Imports the mailbox and its vectors. Safe to run again.

    Args:
        messages: Every mail of the mailbox file.
        mailbox: The mailbox the mail belongs to.
        access_scope: The access scope the mail is stored under.
        model: The embedding model the vectors must come from.
        mailbox_checksum: SHA-256 of the mailbox file.
        text_chars: How much of a mail's text is embedded.
        sink: The database.
        cache: The embedding cache.
        embedder: The embedding model, for what the cache cannot give.

    Raises:
        ConflictingMailError: A mail is stored already under another
            mailbox or access scope. Checked before anything is written.
        ChangedSourceError: Stored mail differs from the file. Checked
            before anything is written.
        WrongDimensionsError: The model's vectors do not fit the table.
    """
    rows = [
        StoredMail(
            message=message,
            mailbox=mailbox,
            access_scope=access_scope,
            source_hash=memory.source_hash(message),
        )
        for message in messages
    ]
    # One message id is one stored row, whatever mailbox it is in. So
    # the check looks at every stored mail, not only this mailbox's.
    stored = sink.stored_mail()
    foreign = sorted(
        row.message.id
        for row in rows
        if (found_key := stored.get(row.message.id)) is not None
        and (found_key.mailbox, found_key.access_scope)
        != (mailbox, access_scope)
    )
    if foreign:
        owner = stored[foreign[0]]
        raise ConflictingMailError(
            f"{len(foreign)} mails are stored already under another "
            f"mailbox or access scope, first {foreign[0]} (stored as "
            f"{owner.mailbox}/{owner.access_scope}, asked as "
            f"{mailbox}/{access_scope}). Nothing was written. Stored mail "
            "never changes owner: import into a new database."
        )
    changed = sorted(
        row.message.id
        for row in rows
        if (found_key := stored.get(row.message.id)) is not None
        and found_key.source_hash != row.source_hash
    )
    if changed:
        raise ChangedSourceError(
            f"{len(changed)} stored mails differ from the mailbox file, "
            f"first {changed[0]}. Source mail is never changed: import a "
            "changed mailbox into a new database."
        )
    new = [row for row in rows if row.message.id not in stored]
    added = 0
    for start in range(0, len(new), MAIL_BATCH):
        added += sink.add_mail(new[start : start + MAIL_BATCH])

    texts = {message.id: text_of(message, text_chars) for message in messages}
    wanted = {message_id: text_hash(text) for message_id, text in texts.items()}
    have = sink.text_hashes(model)
    missing = [
        message.id
        for message in messages
        if have.get(message.id) != wanted[message.id]
    ]
    stale = sum(1 for message_id in missing if message_id in have)
    found = cache.read(model)
    verdict = cache_verdict(
        found, model=model, mailbox_checksum=mailbox_checksum
    )
    from_cache: list[StoredVector] = []
    to_embed: list[str] = []
    for message_id in missing:
        vector = (
            found.vectors.get(message_id)
            if found is not None and verdict == "accepted"
            else None
        )
        if vector is not None and _usable(vector):
            from_cache.append(
                StoredVector(
                    message_id=message_id,
                    text_hash=wanted[message_id],
                    vector=vector,
                )
            )
        else:
            to_embed.append(message_id)
    for start in range(0, len(from_cache), MAIL_BATCH):
        sink.put_vectors(
            model,
            from_cache[start : start + MAIL_BATCH],
            mailbox=mailbox,
            access_scope=access_scope,
        )
    for start in range(0, len(to_embed), EMBED_BATCH):
        batch = to_embed[start : start + EMBED_BATCH]
        vectors = await embedder.embed_documents(
            [texts[message_id] for message_id in batch]
        )
        sizes = {len(vector) for vector in vectors}
        if sizes != {DIMENSIONS}:
            raise WrongDimensionsError(
                f"{model} gives vectors of size {sorted(sizes)}. The table "
                f"holds {DIMENSIONS}. Set EMBED_MODEL to the pinned model."
            )
        sink.put_vectors(
            model,
            [
                StoredVector(
                    message_id=message_id,
                    text_hash=wanted[message_id],
                    vector=tuple(vector),
                )
                for message_id, vector in zip(batch, vectors, strict=True)
            ],
            mailbox=mailbox,
            access_scope=access_scope,
        )
    ids = {message.id for message in messages}
    return Report(
        mailbox=mailbox,
        model=model,
        messages=len(messages),
        mail_added=added,
        mail_already_stored=len(rows) - len(new),
        cache=verdict,
        vectors_already_stored=len(messages) - len(missing),
        vectors_from_cache=len(from_cache),
        vectors_embedded=len(to_embed),
        vectors_stale=stale,
        mail_stored=sum(
            1
            for message_id, found_key in sink.stored_mail().items()
            if message_id in ids
            and (found_key.mailbox, found_key.access_scope)
            == (mailbox, access_scope)
        ),
        vectors_stored=sum(
            1
            for message_id, found_hash in sink.text_hashes(model).items()
            if wanted.get(message_id) == found_hash
        ),
    )
