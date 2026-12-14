from collections.abc import Sequence
import pathlib

import pytest

from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    mail_store,
)

_REPO = pathlib.Path(__file__).parents[3]
_MAILBOX = _REPO / "data" / "mailbox" / "messages.jsonl"
_INDEX = _REPO / "data" / "index"
MODEL = "ollama:embeddinggemma"


class Wide(embedding_index.HashingEmbedder):
    """The fake embedder, with vectors of the size the table holds."""

    DIMENSIONS = ingestion.DIMENSIONS


class NoCache:
    def read(self, model: str) -> ingestion.CachedVectors | None:
        return None


class Flaky:
    """A sink that passes calls on until told to fail."""

    def __init__(self, inner: mail_store.PostgresMailSink) -> None:
        self._inner = inner
        self.writes_left: int | None = None

    def _write(self) -> None:
        if self.writes_left is not None:
            if self.writes_left == 0:
                raise ConnectionError("stopped")
            self.writes_left -= 1

    def stored_mail(self) -> dict[str, ingestion.StoredKey]:
        return self._inner.stored_mail()

    def add_mail(self, rows: Sequence[ingestion.StoredMail]) -> int:
        self._write()
        return self._inner.add_mail(rows)

    def text_hashes(self, model: str) -> dict[str, str]:
        return self._inner.text_hashes(model)

    def put_vectors(
        self,
        model: str,
        rows: Sequence[ingestion.StoredVector],
        *,
        mailbox: str,
        access_scope: str,
    ) -> None:
        self._write()
        self._inner.put_vectors(
            model, rows, mailbox=mailbox, access_scope=access_scope
        )


def _mail(number: int) -> mail.Message:
    return mail.Message(
        id=f"m-{number:03d}",
        thread_id=f"t-{number % 7}",
        sent_at=f"2002-01-{1 + number % 28:02d}T10:00:{number % 60:02d}Z",
        sender="a@example.com",
        to=("b@example.com", "c@example.com"),
        cc=("d@example.com",) if number % 2 else (),
        subject=f"capacity release {number}",
        body=f"contract {1000 + number} volume {number * 10} dth",
        quoted="",
    )


MAILS = [_mail(number) for number in range(150)]


async def _ingest(
    sink: ingestion.MailSink,
    messages: Sequence[mail.Message] = MAILS,
    *,
    mailbox: str = "germany-c",
    access_scope: str = "owner",
    cache: ingestion.VectorCache | None = None,
    checksum: str = "none",
) -> ingestion.Report:
    return await ingestion.ingest(
        messages,
        mailbox=mailbox,
        access_scope=access_scope,
        model=MODEL,
        mailbox_checksum=checksum,
        text_chars=embedding_index.TEXT_CHARS,
        sink=sink,
        cache=cache or NoCache(),
        embedder=Wide(),
    )


def _everything(database: connection.Connection) -> list[dict[str, object]]:
    """Every stored mail with its owner, text hash and vector, as text."""
    rows = database.execute(
        """
        SELECT m.message_id, m.mailbox, m.access_scope, m.source_hash,
               m.subject, m.body, v.model, v.text_hash,
               v.embedding::text AS embedding
        FROM source_mail m LEFT JOIN mail_vector v USING (message_id)
        ORDER BY m.message_id
        """
    ).fetchall()
    database.commit()
    return rows


def _counts(database: connection.Connection) -> tuple[int, int, int, int]:
    row = database.execute(
        """
        SELECT (SELECT count(*) FROM source_mail) AS mail,
               (SELECT count(DISTINCT message_id) FROM source_mail) AS ids,
               (SELECT count(*) FROM mail_vector) AS vectors,
               (SELECT count(DISTINCT message_id) FROM mail_vector) AS owners
        """
    ).fetchone()
    assert row is not None
    return row["mail"], row["ids"], row["vectors"], row["owners"]


async def test_two_imports_leave_one_row_and_one_vector_per_mail(
    database: connection.Connection,
):
    sink = mail_store.PostgresMailSink(database)

    first = await _ingest(sink)
    second = await _ingest(sink)

    assert (first.mail_added, first.vectors_embedded) == (150, 150)
    assert (second.mail_added, second.vectors_embedded) == (0, 0)
    assert second.vectors_already_stored == 150
    assert _counts(database) == (150, 150, 150, 150)


async def test_a_mail_comes_back_as_it_went_in(
    database: connection.Connection,
):
    await _ingest(mail_store.PostgresMailSink(database))

    row = database.execute(
        """
        SELECT message_id, mailbox, access_scope, thread_id, sender,
               recipients, cc, subject, body, quoted, source_hash,
               to_char(sent_at AT TIME ZONE 'UTC',
                       'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS sent_at
        FROM source_mail WHERE message_id = 'm-003'
        """
    ).fetchone()

    assert row is not None
    wanted = MAILS[3]
    assert row["sent_at"] == wanted.sent_at
    assert tuple(row["recipients"]) == wanted.to
    assert tuple(row["cc"]) == wanted.cc
    assert (row["subject"], row["body"]) == (wanted.subject, wanted.body)
    assert (row["mailbox"], row["access_scope"]) == ("germany-c", "owner")


async def test_an_import_stopped_between_batches_goes_on(
    database: connection.Connection, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(ingestion, "MAIL_BATCH", 40)
    monkeypatch.setattr(ingestion, "EMBED_BATCH", 40)
    sink = Flaky(mail_store.PostgresMailSink(database))

    # Stops while storing mail: two batches of 40 are in.
    sink.writes_left = 2
    with pytest.raises(ConnectionError):
        await _ingest(sink)
    assert _counts(database) == (80, 80, 0, 0)

    # Stops while storing vectors: all mail and one batch of vectors.
    sink.writes_left = 3
    with pytest.raises(ConnectionError):
        await _ingest(sink)
    assert _counts(database) == (150, 150, 40, 40)

    sink.writes_left = None
    report = await _ingest(sink)

    assert (report.mail_added, report.vectors_embedded) == (0, 110)
    assert _counts(database) == (150, 150, 150, 150)


async def test_stored_vectors_answer_a_cosine_query(
    database: connection.Connection,
):
    await _ingest(mail_store.PostgresMailSink(database))
    query = (
        await Wide().embed_documents([ingestion.text_of(MAILS[42], 4000)])
    )[0]

    nearest = database.execute(
        "SELECT message_id, embedding <=> %s::vector AS distance "
        "FROM mail_vector ORDER BY distance, message_id LIMIT 1",
        (mail_store.vector_text(query),),
    ).fetchone()

    assert nearest is not None
    assert nearest["message_id"] == "m-042"
    assert nearest["distance"] == pytest.approx(0.0, abs=1e-6)


async def test_changed_source_mail_is_refused_and_the_row_is_untouched(
    database: connection.Connection,
):
    sink = mail_store.PostgresMailSink(database)
    await _ingest(sink)
    edited = [
        MAILS[0].model_copy(update={"body": "something else"}),
        *MAILS[1:],
    ]

    with pytest.raises(ingestion.ChangedSourceError):
        await _ingest(sink, edited)

    row = database.execute(
        "SELECT body FROM source_mail WHERE message_id = 'm-000'"
    ).fetchone()
    assert row == {"body": MAILS[0].body}


# --- One id, one owner (CP1 finding, T02.1) -------------------------------


async def test_the_same_id_under_another_mailbox_changes_nothing(
    database: connection.Connection,
):
    sink = mail_store.PostgresMailSink(database)
    await _ingest(sink)
    before = _everything(database)
    # The reviewer's case: one stored id, other text, a second mailbox.
    theirs = [MAILS[0].model_copy(update={"body": "their own words"})]

    with pytest.raises(ingestion.ConflictingMailError, match="m-000"):
        await _ingest(sink, theirs, mailbox="someone-else")

    assert _everything(database) == before
    assert len(before) == len(MAILS)
    assert all(row["embedding"] for row in before)


async def test_the_same_mailbox_under_another_scope_keeps_its_scope(
    database: connection.Connection,
):
    sink = mail_store.PostgresMailSink(database)
    await _ingest(sink)
    before = _everything(database)

    with pytest.raises(ingestion.ConflictingMailError, match="germany-c/owner"):
        await _ingest(sink, access_scope="legal-hold")

    assert _everything(database) == before
    assert {row["access_scope"] for row in before} == {"owner"}


async def test_a_vector_is_not_written_for_mail_of_another_owner(
    database: connection.Connection,
):
    # Past the import's own check, straight at the table.
    sink = mail_store.PostgresMailSink(database)
    await _ingest(sink)
    before = _everything(database)
    other = tuple([1.0] + [0.0] * (ingestion.DIMENSIONS - 1))

    def rows(*ids: str) -> list[ingestion.StoredVector]:
        return [
            ingestion.StoredVector(
                message_id=message_id, text_hash="other", vector=other
            )
            for message_id in ids
        ]

    for mailbox, scope, ids in (
        ("someone-else", "owner", ("m-000",)),
        ("germany-c", "legal-hold", ("m-000",)),
        ("germany-c", "owner", ("m-not-stored",)),
        # One good row beside a bad one: neither is kept.
        ("germany-c", "owner", ("m-001", "m-not-stored")),
    ):
        with pytest.raises(ingestion.ConflictingMailError, match="None of"):
            sink.put_vectors(
                MODEL, rows(*ids), mailbox=mailbox, access_scope=scope
            )
        assert _everything(database) == before

    sink.put_vectors(
        MODEL, rows("m-001"), mailbox="germany-c", access_scope="owner"
    )
    changed = [
        row["message_id"]
        for row, old in zip(_everything(database), before, strict=True)
        if row != old
    ]
    assert changed == ["m-001"]


async def test_two_mailboxes_with_their_own_ids_live_side_by_side(
    database: connection.Connection,
):
    sink = mail_store.PostgresMailSink(database)
    await _ingest(sink)
    theirs = [
        message.model_copy(update={"id": f"x-{message.id}"})
        for message in MAILS[:5]
    ]

    report = await _ingest(sink, theirs, mailbox="someone-else")

    assert (report.mail_added, report.mail_stored) == (5, 5)
    assert (report.vectors_embedded, report.vectors_stored) == (5, 5)
    again = await _ingest(sink)
    assert (again.mail_added, again.mail_stored) == (0, len(MAILS))
    assert _counts(database) == (155, 155, 155, 155)


# --- One id, one vector (CP1 finding, T02.1) -------------------------------


async def test_a_cache_file_that_repeats_an_id_is_rebuilt_with_the_model(
    database: connection.Connection, tmp_path: pathlib.Path
):
    # The reviewer's case: two different vectors saved under one id.
    mails = MAILS[:2]
    first = [1.0] + [0.0] * (ingestion.DIMENSIONS - 1)
    second = [0.0, 1.0] + [0.0] * (ingestion.DIMENSIONS - 2)
    embedding_index.save(
        tmp_path,
        model=MODEL,
        checksum="sum",
        ids=[mails[0].id, mails[0].id],
        vectors=[first, second],
    )
    sink = mail_store.PostgresMailSink(database)

    report = await _ingest(
        sink,
        mails,
        cache=embedding_index.FileVectorCache(tmp_path),
        checksum="sum",
    )

    assert report.cache.startswith("rejected: 1 message ids are listed more")
    assert (report.vectors_from_cache, report.vectors_embedded) == (0, 2)
    # Each stored vector is the model's vector for that mail's own text.
    made = await Wide().embed_documents(
        [ingestion.text_of(one, embedding_index.TEXT_CHARS) for one in mails]
    )
    for message, vector in zip(mails, made, strict=True):
        row = database.execute(
            "SELECT embedding <=> %s::vector AS distance, "
            "embedding <=> %s::vector AS from_first, "
            "embedding <=> %s::vector AS from_second "
            "FROM mail_vector WHERE message_id = %s",
            (
                mail_store.vector_text(vector),
                mail_store.vector_text(first),
                mail_store.vector_text(second),
                message.id,
            ),
        ).fetchone()
        assert row is not None
        assert row["distance"] < 1e-6
        assert row["from_first"] > 0.01
        assert row["from_second"] > 0.01


async def test_a_sound_cache_file_gives_each_mail_its_own_vector(
    database: connection.Connection, tmp_path: pathlib.Path
):
    mails = MAILS[:6]
    saved = [
        [0.0] * at + [1.0] + [0.0] * (ingestion.DIMENSIONS - at - 1)
        for at in range(len(mails))
    ]
    # Saved in another order than the mail is imported in.
    order = [3, 0, 5, 1, 4, 2]
    embedding_index.save(
        tmp_path,
        model=MODEL,
        checksum="sum",
        ids=[mails[at].id for at in order],
        vectors=[saved[at] for at in order],
    )
    sink = mail_store.PostgresMailSink(database)

    report = await _ingest(
        sink,
        mails,
        cache=embedding_index.FileVectorCache(tmp_path),
        checksum="sum",
    )

    assert (report.cache, report.vectors_from_cache) == ("accepted", 6)
    for at, message in enumerate(mails):
        row = database.execute(
            "SELECT embedding <=> %s::vector AS distance FROM mail_vector "
            "WHERE message_id = %s",
            (mail_store.vector_text(saved[at]), message.id),
        ).fetchone()
        assert row is not None
        assert row["distance"] < 1e-6


@pytest.mark.skipif(
    not (_INDEX / "ollama-embeddinggemma.f32").is_file(),
    reason="NO EMBEDDING CACHE in data/index: run `make index` first",
)
async def test_the_real_mailbox_imports_twice_to_5532_mails_and_vectors(
    database: connection.Connection,
):
    messages = jsonl_mailbox.JsonlMailbox(_MAILBOX).all_messages()
    sink = mail_store.PostgresMailSink(database)

    async def run() -> ingestion.Report:
        return await ingestion.ingest(
            messages,
            mailbox="germany-c",
            access_scope="owner",
            model=MODEL,
            mailbox_checksum=embedding_index.checksum_of(_MAILBOX),
            text_chars=embedding_index.TEXT_CHARS,
            sink=sink,
            cache=embedding_index.FileVectorCache(_INDEX),
            # Never asked: the cache covers every mail.
            embedder=Wide(),
        )

    first = await run()
    second = await run()

    assert first.cache == "accepted"
    assert (first.mail_added, first.vectors_from_cache) == (5532, 5532)
    assert first.vectors_embedded == 0
    assert (second.mail_added, second.vectors_from_cache) == (0, 0)
    assert second.vectors_already_stored == 5532
    assert _counts(database) == (5532, 5532, 5532, 5532)
